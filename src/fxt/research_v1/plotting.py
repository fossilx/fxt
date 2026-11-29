"""Shared plotting interface and Plotly building blocks for research results.

Every result type (events, touches, ...) implements `Plottable.plot()` and
returns a `go.Figure`, so you can keep tweaking it (`fig.update_layout(...)`,
`fig.add_trace(...)`). The `add_*` helpers are public and composable: you can
call them on any figure, including one returned by another `plot()`.

Time convention (matches BarsMeta `timestamp = "open"`): a bar's `time` is its
open, so everything here is drawn at the bar's **close** (`time + interval`).
That is where `t0`, `price_t0` and the barrier levels live.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Literal, Protocol, runtime_checkable

import plotly.graph_objects as go
import polars as pl


@runtime_checkable
class Plottable(Protocol):
    def plot(self, *args, **kwargs) -> go.Figure: ...


COLORS = {
    "price": "#5b6472",
    "up": "#2e7d32",
    "down": "#c62828",
    "vertical": "#8a8a8a",
    "box_fill": "rgba(120, 120, 120, 0.07)",
    "band_up": "rgba(46, 125, 50, 0.55)",
    "band_down": "rgba(198, 40, 40, 0.55)",
}

HOUR = timedelta(hours=1)


# --------------------------------------------------------------------------- #
# price
# --------------------------------------------------------------------------- #
def with_close_time(bars: pl.DataFrame, interval: timedelta = HOUR, time_col: str = "time") -> pl.DataFrame:
    """Add `t` = bar close time; sort by it."""
    return bars.with_columns((pl.col(time_col) + interval).alias("t")).sort("t")


def price_figure(
    bars: pl.DataFrame,
    *,
    price: str = "mid_close",
    kind: Literal["line", "candles"] = "line",
    interval: timedelta = HOUR,
    hide_gaps: bool = True,
    gap_over: timedelta = timedelta(hours=3),
    title: str | None = None,
    name: str = "price",
) -> go.Figure:
    """Base figure: price at bar close, weekend/holiday gaps collapsed.

    `kind="candles"` needs mid_open/mid_high/mid_low/mid_close and is best for
    short windows (a few days of hourly bars, a few hours of 1MIN bars).
    """
    df = with_close_time(bars, interval)
    fig = go.Figure()
    add_price(fig, df, price=price, kind=kind, name=name)
    fig.update_layout(
        template="plotly_white",
        title=title,
        hovermode="closest",
        legend=dict(orientation="v", yanchor="top", y=1, x=1.01, groupclick="togglegroup"),
        margin=dict(l=60, r=20, t=50 if title else 20, b=40),
        yaxis_title=price,
    )
    if hide_gaps:
        fig.update_xaxes(rangebreaks=gap_breaks(df["t"], gap_over=gap_over))
    return fig


def add_price(
    fig: go.Figure,
    bars_with_t: pl.DataFrame,
    *,
    price: str = "mid_close",
    kind: Literal["line", "candles"] = "line",
    name: str = "price",
    color: str = COLORS["price"],
    width: float = 1.2,
) -> go.Figure:
    """Add a price trace. Expects the `t` column from `with_close_time`."""
    df = bars_with_t
    if kind == "candles":
        fig.add_trace(
            go.Candlestick(
                x=df["t"].to_list(),
                open=df["mid_open"].to_list(),
                high=df["mid_high"].to_list(),
                low=df["mid_low"].to_list(),
                close=df["mid_close"].to_list(),
                name=name,
                increasing_line_color="#7a8a99",
                decreasing_line_color="#3d4650",
                showlegend=True,
            )
        )
        fig.update_xaxes(rangeslider_visible=False)
    else:
        fig.add_trace(
            go.Scatter(
                x=df["t"].to_list(),
                y=df[price].to_list(),
                mode="lines",
                name=name,
                line=dict(color=color, width=width),
                hovertemplate="%{x|%Y-%m-%d %H:%M}<br>%{y:.5f}<extra></extra>",
            )
        )
    return fig


def gap_breaks(t: pl.Series, gap_over: timedelta = timedelta(hours=3)) -> list[dict]:
    """Plotly rangebreaks for every gap in `t` longer than `gap_over`.

    One break per gap (weekends, holidays, outages) rather than one per missing
    bar, so it stays fast over years of data. Uses the data itself, so FX's
    Fri 22:00 -> Sun 22:00 close is handled without calendar rules.
    """
    t = t.sort()
    df = pl.DataFrame({"a": t, "b": t.shift(-1)}).filter((pl.col("b") - pl.col("a")) > gap_over)
    if df.is_empty():
        return []
    # small inset so the bars on either side of the gap stay visible
    inset = timedelta(minutes=1)
    return [
        dict(bounds=[(a + inset).isoformat(), (b - inset).isoformat()])
        for a, b in df.iter_rows()
    ]


# --------------------------------------------------------------------------- #
# overlays
# --------------------------------------------------------------------------- #
def _hover(cols: list[str], start: int = 0) -> str:
    return "".join(f"<br>{c}: %{{customdata[{i + start}]}}" for i, c in enumerate(cols))


def _fmt(df: pl.DataFrame, cols: list[str]) -> list[list]:
    """customdata rows, floats rounded so hover stays readable."""
    exprs = [
        pl.col(c).round(6).cast(pl.String) if df.schema[c].is_float() else pl.col(c).cast(pl.String)
        for c in cols
    ]
    return df.select(exprs).fill_null("—").rows()


def add_event_markers(
    fig: go.Figure,
    events: pl.DataFrame,
    *,
    hover_cols: list[str] | None = None,
    size: int = 10,
    name_prefix: str = "event",
) -> go.Figure:
    """Triangle at (t0, price_t0): up = direction +1, down = -1."""
    hover_cols = hover_cols if hover_cols is not None else [
        c for c in events.columns if c not in ("t0", "price_t0", "symbol")
    ]
    for d, sym, color, label in ((1, "triangle-up", COLORS["up"], "↑"), (-1, "triangle-down", COLORS["down"], "↓")):
        sub = events.filter(pl.col("direction") == d)
        if sub.is_empty():
            continue
        fig.add_trace(
            go.Scatter(
                x=sub["t0"].to_list(),
                y=sub["price_t0"].to_list(),
                mode="markers",
                name=f"{name_prefix} {label}",
                marker=dict(symbol=sym, size=size, color=color, line=dict(width=0.5, color="white")),
                customdata=_fmt(sub, hover_cols),
                hovertemplate="t0: %{x|%Y-%m-%d %H:%M}<br>price_t0: %{y:.5f}" + _hover(hover_cols) + "<extra></extra>",
            )
        )
    return fig


def add_barrier_boxes(
    fig: go.Figure,
    touches: pl.DataFrame,
    *,
    clip_at_exit: bool = False,
    fill: bool = True,
    exits: bool = True,
    legendgroup: str = "barriers",
) -> go.Figure:
    """López de Prado-style boxes: [t0, vertical_time] x [lower, upper] per event.

    Drawn as a handful of traces (None-separated segments) rather than layout
    shapes, so thousands of events stay responsive and each part can be toggled
    from the legend. `clip_at_exit=True` ends each box at `t1` instead.
    Exit markers are colored by `outcome` (pt/sl/timeout) if the frame has it
    (i.e. touches joined with labels), else by `touch` (upper/lower/vertical).
    """
    df = touches.filter(pl.col("upper").is_not_null() & pl.col("vertical_time").is_not_null())
    if df.is_empty():
        return fig
    x1_col = "t1" if clip_at_exit else "vertical_time"
    t0, x1 = df["t0"].to_list(), df[x1_col].to_list()
    up, lo = df["upper"].to_list(), df["lower"].to_list()

    def segs(xs_ys):
        x, y = [], []
        for (xa, ya), (xb, yb) in xs_ys:
            x += [xa, xb, None]
            y += [ya, yb, None]
        return x, y

    if fill:
        x, y = [], []
        for a, b, u, l in zip(t0, x1, up, lo):
            x += [a, b, b, a, a, None]
            y += [l, l, u, u, l, None]
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines", fill="toself", fillcolor=COLORS["box_fill"],
            line=dict(width=0), hoverinfo="skip", name="box", legendgroup=legendgroup, showlegend=False,
        ))

    for label, pairs, color, dash in (
        ("upper barrier", [((a, u), (b, u)) for a, b, u in zip(t0, x1, up)], COLORS["up"], "solid"),
        ("lower barrier", [((a, l), (b, l)) for a, b, l in zip(t0, x1, lo)], COLORS["down"], "solid"),
        ("vertical barrier", [((b, l), (b, u)) for b, u, l in zip(x1, up, lo)], COLORS["vertical"], "dash"),
        ("entry", [((a, l), (a, u)) for a, u, l in zip(t0, up, lo)], COLORS["vertical"], "dot"),
    ):
        x, y = segs(pairs)
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines", name=label, legendgroup=legendgroup,
            line=dict(color=color, width=1.3, dash=dash), hoverinfo="skip",
            showlegend=label != "entry",
        ))

    if exits:
        add_exit_markers(fig, df)
    return fig


_EXIT_STYLE = {
    # touch (side-agnostic)
    "upper": ("circle", COLORS["up"]),
    "lower": ("circle", COLORS["down"]),
    "vertical": ("x", COLORS["vertical"]),
    # outcome (after a side rule)
    "pt": ("circle", COLORS["up"]),
    "sl": ("circle", COLORS["down"]),
    "timeout": ("x", COLORS["vertical"]),
}


def add_exit_markers(fig: go.Figure, touches: pl.DataFrame) -> go.Figure:
    by = "outcome" if "outcome" in touches.columns else "touch"
    hover_cols = [c for c in (
        "event_id", "touch", "side", "outcome", "ret", "hours_to_exit", "exit_gap", "resolution", "max_up", "max_down",
    ) if c in touches.columns]
    df = touches.filter(pl.col("t1").is_not_null())
    for key in df[by].unique(maintain_order=True).to_list():
        sub = df.filter(pl.col(by) == key)
        sym, color = _EXIT_STYLE.get(key, ("diamond", "#555"))
        fig.add_trace(go.Scatter(
            x=sub["t1"].to_list(),
            y=sub["exit_price"].to_list(),
            mode="markers",
            name=f"exit: {key}",
            marker=dict(symbol=sym, size=8, color=color, line=dict(width=1, color="white")),
            customdata=_fmt(sub, hover_cols),
            hovertemplate="t1: %{x|%Y-%m-%d %H:%M}<br>exit_price: %{y:.5f}" + _hover(hover_cols) + "<extra></extra>",
        ))
    return fig


def add_barrier_bands(fig: go.Figure, bands: pl.DataFrame, *, shade: bool = True) -> go.Figure:
    """Where the upper/lower barriers would sit for an entry at each bar close.

    `bands` comes from `labelers.barrier_bands`: columns t, upper, lower.
    """
    b = bands.drop_nulls(["upper", "lower"])
    x = b["t"].to_list()
    fig.add_trace(go.Scatter(
        x=x, y=b["upper"].to_list(), mode="lines", name="upper band", legendgroup="bands",
        line=dict(color=COLORS["band_up"], width=1, dash="dot"),
        hovertemplate="%{x|%Y-%m-%d %H:%M}<br>upper: %{y:.5f}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=x, y=b["lower"].to_list(), mode="lines", name="lower band", legendgroup="bands",
        line=dict(color=COLORS["band_down"], width=1, dash="dot"),
        fill="tonexty" if shade else None, fillcolor="rgba(120,120,160,0.05)",
        hovertemplate="%{x|%Y-%m-%d %H:%M}<br>lower: %{y:.5f}<extra></extra>",
    ))
    return fig