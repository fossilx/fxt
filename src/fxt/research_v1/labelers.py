"""Labelers: decide *what happened* after each event.

    labeler = TripleBarrierLabeler(k=1.0, vertical_bars=48)
    labels  = labeler.label(events, bars, fine_bars=m1)   # -> Labels
    labels.plot(bars)
    labels.plot_event(event_id, bars, fine_bars=m1)
    labels.with_side("follow")                            # adds side / outcome / meta_label

To add a labeler, subclass `Labeler` and implement `label()`.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import ClassVar, Literal

import numpy as np
import plotly.graph_objects as go
import polars as pl
from pydantic import BaseModel, ConfigDict

from .plotting import HOUR, add_barrier_bands, add_barrier_boxes, add_event_markers, price_figure, with_close_time
from .samplers import Events
from .vol import ewma_vol


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #
class Labeler(BaseModel, ABC):
    model_config = ConfigDict(frozen=True)

    name: ClassVar[str]
    price: str = "mid_close"

    @abstractmethod
    def label(self, events: Events, bars: pl.DataFrame, fine_bars: pl.DataFrame | None = None) -> "Labels":
        """One row per event describing the outcome."""


# --------------------------------------------------------------------------- #
# Triple barrier
# --------------------------------------------------------------------------- #
class TripleBarrierLabeler(Labeler):
    """Upper/lower barriers at ±k·√N·vol around price_t0, vertical barrier N hourly bars later.

    Whichever is touched first decides the outcome: touch = upper / lower / vertical.
    Side-agnostic; apply a side rule afterwards with `Labels.with_side()`.
    """

    name: ClassVar[str] = "triple_barrier"
    k: float = 1.0
    k_lower: float | None = None      # None = symmetric
    vertical_bars: int = 48           # hourly bars of data (weekends don't count)
    vol_span: int = 24
    vol_warmup: int = 24

    # -- the three barriers ------------------------------------------------- #
    def bands(self, bars: pl.DataFrame) -> pl.DataFrame:
        """Upper/lower barrier for an entry at *every* bar close: t, vol, upper, lower."""
        df = with_close_time(bars)
        df = df.with_columns(ewma_vol(df, price=self.price, span=self.vol_span, warmup=self.vol_warmup))
        half_up = self.k * math.sqrt(self.vertical_bars) * pl.col("vol")
        half_lo = (self.k if self.k_lower is None else self.k_lower) * math.sqrt(self.vertical_bars) * pl.col("vol")
        return df.select(
            "t",
            "vol",
            (pl.col(self.price) * half_up.exp()).alias("upper"),
            (pl.col(self.price) * (-half_lo).exp()).alias("lower"),
        )

    def barriers(self, events: Events, bars: pl.DataFrame) -> pl.DataFrame:
        """Barriers for each event: event_id, vol, upper, lower, vertical_time (null if not placeable)."""
        bands = self.bands(bars)
        closes = bands["t"]
        idx = closes.search_sorted(events.frame["t0"])           # event bar position
        vert_idx = idx + self.vertical_bars
        vertical = [closes[i] if i < len(closes) else None for i in vert_idx.to_list()]
        return (
            events.frame.select("event_id", "t0")
            .join(bands.rename({"t": "t0"}), on="t0", how="left")
            .with_columns(pl.Series("vertical_time", vertical, dtype=closes.dtype))
            .drop("t0")
        )

    # -- first touch -------------------------------------------------------- #
    def label(self, events: Events, bars: pl.DataFrame, fine_bars: pl.DataFrame | None = None) -> "Labels":
        """Scan `fine_bars` (1MIN; falls back to hourly `bars`) for the first barrier touch."""
        scan = fine_bars if fine_bars is not None else bars
        t = scan["time"].to_numpy()
        o, h, l, c = (scan[col].to_numpy() for col in ("mid_open", "mid_high", "mid_low", "mid_close"))

        df = events.frame.select("event_id", "t0", "direction", "price_t0").join(
            self.barriers(events, bars), on="event_id"
        )
        rows = []
        for ev in df.iter_rows(named=True):
            rows.append(self._first_touch(ev, t, o, h, l, c))
        out = df.with_columns(pl.DataFrame(rows, orient="row", schema={
            "touch": pl.String, "t1": df.schema["t0"], "exit_price": pl.Float64,
        }))
        out = out.with_columns(
            (pl.col("exit_price") / pl.col("price_t0")).log().alias("ret"),
            ((pl.col("t1") - pl.col("t0")).dt.total_minutes() / 60).alias("hours_to_exit"),
        )
        return Labels(out, labeler=self, events=events)

    @staticmethod
    def _first_touch(ev, t, o, h, l, c):
        up, lo, t0, vt = ev["upper"], ev["lower"], ev["t0"], ev["vertical_time"]
        if up is None or vt is None:
            return ("insufficient_data", None, None)
        i0 = np.searchsorted(t, np.datetime64(t0.replace(tzinfo=None)), "left")
        i1 = np.searchsorted(t, np.datetime64(vt.replace(tzinfo=None)), "left")
        if i1 <= i0:
            return ("insufficient_data", None, None)
        hit_up, hit_lo = h[i0:i1] >= up, l[i0:i1] <= lo
        hit = hit_up | hit_lo
        if not hit.any():
            return ("vertical", vt, float(c[i1 - 1]))
        j = int(np.argmax(hit))
        k = i0 + j
        if hit_up[j] and hit_lo[j]:                     # both in one bar: open->close direction
            touch = "upper" if c[k] >= o[k] else "lower"
        else:
            touch = "upper" if hit_up[j] else "lower"
        level = up if touch == "upper" else lo
        gapped = o[k] >= up if touch == "upper" else o[k] <= lo
        t1 = t[k].astype("datetime64[us]").item().replace(tzinfo=t0.tzinfo)
        return (touch, t1, float(o[k]) if gapped else level)


# --------------------------------------------------------------------------- #
# Result
# --------------------------------------------------------------------------- #
SIDE_RULES = {"follow": 1, "fade": -1}


@dataclass(frozen=True)
class Labels:
    """Labeler output: events + barriers + touch/t1/exit_price/ret (+ side/outcome after `with_side`)."""

    frame: pl.DataFrame
    labeler: TripleBarrierLabeler
    events: Events | None = None

    def __len__(self) -> int:
        return self.frame.height

    @property
    def title(self) -> str:
        ev = self.events
        parts = [ev.symbol if ev else None, ev.sampler.label if ev and ev.sampler else None]
        if "side_rule" in self.frame.columns:
            parts.append(self.frame["side_rule"][0])
        parts.append(f"k={self.labeler.k:g}, N={self.labeler.vertical_bars}")
        return " · ".join(p for p in parts if p)

    def with_side(self, rule: Literal["follow", "fade"] = "follow", timeout_positive_is_win: bool = False) -> "Labels":
        """Map direction to a trade side and score it: outcome pt / sl / timeout, meta_label 1/0."""
        f = self.frame.with_columns(
            pl.lit(rule).alias("side_rule"),
            (pl.col("direction") * SIDE_RULES[rule]).cast(pl.Int8).alias("side"),
        )
        favorable = pl.when(pl.col("side") == 1).then(pl.lit("upper")).otherwise(pl.lit("lower"))
        f = f.with_columns(
            pl.when(pl.col("touch") == "vertical").then(pl.lit("timeout"))
            .when(pl.col("touch") == favorable).then(pl.lit("pt"))
            .when(pl.col("touch").is_in(["upper", "lower"])).then(pl.lit("sl"))
            .otherwise(pl.col("touch")).alias("outcome")
        )
        win_timeout = timeout_positive_is_win & (pl.col("ret") * pl.col("side") > 0)
        f = f.with_columns(
            pl.when(pl.col("outcome") == "pt").then(1)
            .when(pl.col("outcome") == "sl").then(0)
            .when(pl.col("outcome") == "timeout").then(pl.when(win_timeout).then(1).otherwise(0))
            .cast(pl.Int8).alias("meta_label")
        )
        return replace(self, frame=f)

    # -- plots -------------------------------------------------------------- #
    def plot(self, bars: pl.DataFrame, *, start: datetime | None = None, end: datetime | None = None,
             bands: bool = True, clip_at_exit: bool = False, kind: str = "line") -> go.Figure:
        """Price + one box per event (AFML style) + exits, with the barrier bands over time."""
        f = self.frame
        if start is not None:
            f = f.filter(pl.col("t0") >= start)
        if end is not None:
            f = f.filter(pl.col("t0") <= end)
        right = f["vertical_time"].max() if f.height else end
        right = max(x for x in (end, right) if x is not None) if (end or right) else None
        b = bars
        if start is not None:
            b = b.filter(pl.col("time") >= start - HOUR)
        if right is not None:
            b = b.filter(pl.col("time") <= right)

        fig = price_figure(b, price=self.labeler.price, kind=kind, title=f"{self.title} · {f.height} events")
        if bands:
            bd = self.labeler.bands(bars)
            if start is not None:
                bd = bd.filter(pl.col("t") >= start)
            if right is not None:
                bd = bd.filter(pl.col("t") <= right)
            add_barrier_bands(fig, bd)
        add_barrier_boxes(fig, f, clip_at_exit=clip_at_exit)
        return add_event_markers(fig, f, hover_cols=[c for c in ("event_id", "direction", "side", "vol") if c in f.columns])

    def plot_event(self, event_id: str, bars: pl.DataFrame, *, fine_bars: pl.DataFrame | None = None,
                   pad: timedelta = timedelta(hours=6), bands: bool = True, kind: str = "line") -> go.Figure:
        """Zoom on one event: the path inside its box."""
        row = self.frame.filter(pl.col("event_id") == event_id)
        if row.is_empty():
            raise KeyError(event_id)
        r = row.row(0, named=True)
        if r["vertical_time"] is None:
            raise ValueError(f"event {event_id} has no barriers ({r['touch']})")
        lo, hi = r["t0"] - pad, r["vertical_time"] + pad
        src, interval = (fine_bars, timedelta(minutes=1)) if fine_bars is not None else (bars, HOUR)
        src = src.filter((pl.col("time") >= lo - interval) & (pl.col("time") <= hi))

        title = f"{event_id} · touch={r['touch']}" + (f" · outcome={r['outcome']}" if "outcome" in r else "")
        fig = price_figure(src, price=self.labeler.price, kind=kind, interval=interval, title=title)
        if bands:
            add_barrier_bands(fig, self.labeler.bands(bars).filter(pl.col("t").is_between(lo, hi)))
        add_barrier_boxes(fig, row)
        return add_event_markers(fig, row, hover_cols=["event_id", "direction", "vol"], size=13)