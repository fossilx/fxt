"""Samplers: decide *when* something is worth looking at.

    sampler = CUSUMSampler(h=3)
    events  = sampler.sample(bars)      # -> Events
    events.plot(bars)

To add a sampler, subclass `Sampler` and implement `detect()`. Everything
else (event ids, validation, plotting, labeling) is shared.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import ClassVar

import numpy as np
import plotly.graph_objects as go
import polars as pl
from pydantic import BaseModel, ConfigDict

from .plotting import HOUR, add_event_markers, price_figure, with_close_time
from .vol import ewma_vol


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #
class Sampler(BaseModel, ABC):
    """Base class. A sampler is just its settings plus a `detect()` rule."""

    model_config = ConfigDict(frozen=True)

    name: ClassVar[str]
    price: str = "mid_close"
    interval: timedelta = HOUR

    @property
    def label(self) -> str:
        """Short id used in plot titles and strategy names, e.g. 'cusum_h3'."""
        return self.name

    @abstractmethod
    def detect(self, bars: pl.DataFrame) -> pl.DataFrame:
        """Return one row per fire: `t` (bar close), `direction` (+1/-1), plus any extras.

        `bars` already has a `t` column (close time), sorted. Only use data
        from bars that closed at or before each fire.
        """

    def sample(self, bars: pl.DataFrame, symbol: str | None = None) -> "Events":
        """Run the sampler over bars and return validated Events."""
        df = with_close_time(bars, self.interval)
        fired = self.detect(df)
        events = (
            fired.join(df.select("t", pl.col(self.price).alias("price_t0")), on="t", how="left")
            .rename({"t": "t0"})
            .sort("t0")
        )
        key = self.model_dump_json()
        events = events.with_columns(
            pl.col("t0").map_elements(
                lambda t: hashlib.sha256(f"{key}|{t.isoformat()}".encode()).hexdigest()[:16],
                return_dtype=pl.String,
            ).alias("event_id"),
            pl.col("direction").cast(pl.Int8),
        )
        core = ["event_id", "t0", "direction", "price_t0"]
        return Events(events.select(*core, pl.exclude(core)), sampler=self, symbol=symbol)


# --------------------------------------------------------------------------- #
# Result
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Events:
    """Sampler output: one row per event. Core columns: event_id, t0, direction, price_t0."""

    frame: pl.DataFrame
    sampler: Sampler | None = None
    symbol: str | None = None

    CORE: ClassVar[tuple[str, ...]] = ("event_id", "t0", "direction", "price_t0")

    def __post_init__(self) -> None:
        f = self.frame
        missing = [c for c in self.CORE if c not in f.columns]
        if missing:
            raise ValueError(f"events missing core columns: {missing}")
        if f.height:
            if not f["t0"].is_sorted() or f["t0"].n_unique() != f.height:
                raise ValueError("t0 must be unique and sorted")
            if not f["direction"].is_in([1, -1]).all():
                raise ValueError("direction must be +1 or -1")

    def __len__(self) -> int:
        return self.frame.height

    @property
    def extras(self) -> list[str]:
        return [c for c in self.frame.columns if c not in self.CORE]

    def between(self, start: datetime | None = None, end: datetime | None = None) -> "Events":
        f = self.frame
        if start is not None:
            f = f.filter(pl.col("t0") >= start)
        if end is not None:
            f = f.filter(pl.col("t0") <= end)
        return Events(f, self.sampler, self.symbol)

    def plot(self, bars: pl.DataFrame, *, start=None, end=None, kind="line") -> go.Figure:
        """Price with a marker at each event; hover shows the sampler's extras."""
        ev = self.between(start, end)
        b = bars
        if start is not None:
            b = b.filter(pl.col("time") >= start - HOUR)
        if end is not None:
            b = b.filter(pl.col("time") <= end)
        label = self.sampler.label if self.sampler else None
        title = " · ".join(x for x in (self.symbol, label, f"{len(ev)} events") if x)
        price = self.sampler.price if self.sampler else "mid_close"
        fig = price_figure(b, price=price, kind=kind, title=title)
        return add_event_markers(fig, ev.frame, hover_cols=["event_id", "direction", *self.extras])


# --------------------------------------------------------------------------- #
# Implementations
# --------------------------------------------------------------------------- #
class CUSUMSampler(Sampler):
    """Two-sided CUSUM on volatility-normalised returns.

    z_t = r_t / vol_{t-1}. Accumulate S_up = max(0, S_up + z), S_dn = min(0, S_dn + z);
    fire when either passes ±h, then reset both to zero.
    """

    name: ClassVar[str] = "cusum"
    h: float = 3.0
    vol_span: int = 24
    vol_warmup: int = 24

    @property
    def label(self) -> str:
        return f"cusum_h{self.h:g}"

    def trace(self, bars: pl.DataFrame, *, closed: bool = False) -> pl.DataFrame:
        """Per-bar CUSUM state: t, ret, vol, z, s_up, s_dn, direction.

        `s_up` / `s_dn` are the sums *before* any reset, so a fire shows as the
        bar where one of them crosses ±h (both restart from 0 on the next bar).
        `direction` is +1 / -1 on bars that fired, else 0. Pass lake bars as-is;
        `closed=True` means they already have the close-time column `t`.
        """
        df = bars if closed else with_close_time(bars, self.interval)
        vol = ewma_vol(df, price=self.price, span=self.vol_span, warmup=self.vol_warmup)
        df = df.select("t", pl.col(self.price).log().diff().alias("ret")).with_columns(
            vol.shift(1).alias("vol")  # vol through the previous bar
        ).with_columns((pl.col("ret") / pl.col("vol")).alias("z"))

        z = df["z"].fill_null(0.0).to_numpy()
        up, dn = np.zeros(len(z)), np.zeros(len(z))
        fired = np.zeros(len(z), dtype=np.int8)
        s_up = s_dn = 0.0
        for i, zi in enumerate(z):
            s_up, s_dn = max(0.0, s_up + zi), min(0.0, s_dn + zi)
            up[i], dn[i] = s_up, s_dn
            if s_up > self.h:
                fired[i], s_up, s_dn = 1, 0.0, 0.0
            elif s_dn < -self.h:
                fired[i], s_up, s_dn = -1, 0.0, 0.0

        return df.with_columns(
            pl.Series("s_up", up), pl.Series("s_dn", dn), pl.Series("direction", fired)
        )

    def detect(self, bars: pl.DataFrame) -> pl.DataFrame:
        return self.trace(bars, closed=True).filter(pl.col("direction") != 0).select(
            "t", "direction", "ret", "z", "vol"
        )
