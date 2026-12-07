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

from ..market import atr_table
from .base import SourceConfig, finish_proposals

__all__ = ["DonchianConfig", "donchian_proposals"]


class DonchianConfig(SourceConfig):
    channel: int = Field(20, ge=2)
    atr_bars: int = Field(20, ge=1)
    stop_atr: float = Field(2.0, gt=0)
    side_rule: Literal["follow", "fade"] = "follow"
    first_only: bool = True

    @property
    def label(self) -> str:
        return f"donchian_{self.channel}_{self.side_rule}"


def donchian_proposals(hours: pl.DataFrame, cfg: DonchianConfig, symbol: str) -> pl.DataFrame:
    """ Proposals from hourly bars (needs time, mid_high, mid_low, mid_close, mid_open). """
    n = cfg.channel
    sign = 1 if cfg.side_rule == "follow" else -1
    atr = atr_table(hours, cfg.atr_bars)
    df = (
        hours.sort("time")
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
    return finish_proposals(
        df.filter(pl.col("direction") != 0)
        .with_columns((pl.col("time") + pl.duration(hours=1)).alias("time"))
        .join(atr, left_on="time", right_on="close_time", how="inner")
        .select(
            "time",
            (pl.col("direction") * sign).cast(pl.Int8).alias("side"),
            (pl.col("mid_close") - pl.col("direction") * sign * cfg.stop_atr * pl.col("atr")).alias("stop_loss"),
        ),
        cfg, symbol,
    )
