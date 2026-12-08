#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.manager.sources.donchian`: Donchian channel breakout (Turtle-style)

    cfg   = DonchianConfig(channel=20, stop_atr=2.0)
    props = donchian_proposals(md.hours, cfg, "EURJPY")

Rule, on hourly mid bars (all values known at the bar's close, which is the proposal time):

    upper = highest mid_high of the previous `channel` bars (not including this one)
    lower = lowest  mid_low  of the previous `channel` bars
    long  when mid_close > upper     short when mid_close < lower     (side_rule="follow")
    stop  = mid_close -/+ stop_atr x ATR(atr_bars)                     no take-profit

With `first_only`, a signal fires only when the previous bar closed inside its own
channel, so a run of closes beyond the channel is one proposal, not one per bar.
`side_rule="fade"` trades the other way (mean reversion), same stop distance.

`interval="4HOUR"` runs the same rule on 4-hour bars (resampled from hourly, FX day
from 22:00 UTC); the stop is then in 4-hour ATRs, so R is about twice as wide and
costs are a smaller share of it. Set the broker's `atr_hours=4` to match.

`trend_filter` keeps only breakouts **with** (or only **against**) the trend state
on `trend_tf` (fxt.manager.indicators.trend_table: close vs SMA slow, SMA fast vs
slow, slope of SMA slow), as known at the proposal time. "none" keeps everything.

Bars are bars of data: weekends and holidays don't count toward `channel`.
The original Turtle rules (20-day channel, 2N stop) are on daily bars; this is
the hourly version so trades last hours to days.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from typing import Literal

import polars as pl
from pydantic import Field

from ..indicators import TF_HOURS, resample, trend_table
from ..market import atr_table
from .base import SourceConfig, finish_proposals

__all__ = ["DonchianConfig", "donchian_proposals", "trend_states", "apply_trend_filter"]


class DonchianConfig(SourceConfig):
    channel: int = Field(20, ge=2)
    atr_bars: int = Field(20, ge=1)
    stop_atr: float = Field(2.0, gt=0)
    side_rule: Literal["follow", "fade"] = "follow"
    first_only: bool = True
    interval: Literal["1HOUR", "4HOUR"] = "1HOUR"
    trend_filter: Literal["none", "with", "against"] = "none"
    trend_tf: Literal["1HOUR", "4HOUR", "1DAY"] = "1DAY"
    trend_fast: int = Field(20, ge=2)
    trend_slow: int = Field(50, ge=3)

    @property
    def bar_hours(self) -> int:
        return TF_HOURS[self.interval]

    @property
    def label(self) -> str:
        iv = "" if self.interval == "1HOUR" else "_4h"
        tf = "" if self.trend_filter == "none" else f"_{self.trend_filter}{self.trend_tf.lower().replace('hour', 'h')}"
        return f"donchian_{self.channel}{iv}_{self.side_rule}{tf}"


def trend_states(hours: pl.DataFrame, times: pl.DataFrame, cfg: DonchianConfig) -> pl.DataFrame:
    """ `times` (any frame with a sorted-able `time` column) + `trend`: the trend state on cfg.trend_tf
        known at each time (null in the warmup). """
    tt = trend_table(resample(hours, TF_HOURS[cfg.trend_tf]), cfg.trend_fast, cfg.trend_slow)
    return times.sort("time").join_asof(tt.select("close_time", "trend").sort("close_time"), left_on="time",
                                        right_on="close_time", strategy="backward").drop("close_time")


def apply_trend_filter(hours: pl.DataFrame, props: pl.DataFrame, cfg: DonchianConfig) -> pl.DataFrame:
    """ Keep rows (time, side, ...) whose side agrees (`with`) / disagrees (`against`) with the trend state.
        Used for the real proposals and, in a study, for the random control too. """
    if cfg.trend_filter == "none":
        return props
    want = 1 if cfg.trend_filter == "with" else -1
    return trend_states(hours, props, cfg).filter((pl.col("trend") * pl.col("side")) == want).drop("trend")


def donchian_proposals(hours: pl.DataFrame, cfg: DonchianConfig, symbol: str) -> pl.DataFrame:
    """ Proposals from hourly bars (needs time, mid_high, mid_low, mid_close, mid_open). """
    n = cfg.channel
    sign = 1 if cfg.side_rule == "follow" else -1
    atr = atr_table(hours, cfg.atr_bars, cfg.bar_hours)
    bars = resample(hours, cfg.bar_hours)
    df = (
        bars.sort("time")
        .with_columns(
            pl.col("mid_high").rolling_max(n, min_samples=n).shift(1).alias("upper"),
            pl.col("mid_low").rolling_min(n, min_samples=n).shift(1).alias("lower"),
        )
        .with_columns(
            pl.when(pl.col("mid_close") > pl.col("upper")).then(1)
            .when(pl.col("mid_close") < pl.col("lower")).then(-1)
            .otherwise(0).alias("direction")
        )
    )
    if cfg.first_only:
        df = df.filter(pl.col("direction") != pl.col("direction").shift(1).fill_null(0))
    out = (
        df.filter(pl.col("direction") != 0)
        .select(pl.col("close_time").alias("time"), "direction", "mid_close")
        .join(atr, left_on="time", right_on="close_time", how="inner")
        .with_columns((pl.col("direction") * sign).cast(pl.Int8).alias("side"))
    )
    out = apply_trend_filter(hours, out, cfg)
    return finish_proposals(
        out.select(
            "time", "side",
            (pl.col("mid_close") - pl.col("side") * cfg.stop_atr * pl.col("atr")).alias("stop_loss"),
        ),
        cfg, symbol,
    )
