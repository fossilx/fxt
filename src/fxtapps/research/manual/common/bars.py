#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
research group `manual`: bars

    lake = get_lake()                                   # fxt.services
    bars = load_bars(lake, "EURJPY", "1HOUR", (2023, 2024))
    bars.columns -> time, open, high, low, close        (mid prices, sorted by time)
    a = atr(bars, span=14)                              # np.ndarray, causal: a[i] uses bars <= i

Short column names on purpose: everything in this group works on mid OHLC.
The lake selection itself reuses `examples.common.lake.LakeSelection`; if a
third group needs it, that is the time to promote it to `fxt.research`.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import polars as pl

from fxt.data.paths import Lake

__all__ = ["OHLC", "load_bars", "atr", "as_arrays"]

#: mid column -> short name used throughout the group
OHLC: dict[str, str] = {
    "mid_open": "open", "mid_high": "high", "mid_low": "low", "mid_close": "close",
}


#!================================================================================(80)
#! loading
#!--------------------------------------------------------------------------------(80)
def load_bars(
    lake: Lake,
    symbol: str,
    interval: str = "1HOUR",
    years: Sequence[int] = (),
    *,
    source: str = "dukascopy",
    market: str = "forex",
) -> pl.DataFrame:
    """ Mid OHLC bars for one symbol: time, open, high, low, close (sorted). """
    from fxtapps.research.examples.common.lake import LakeSelection

    sel = LakeSelection(layer="derived", source=source, market=market, symbols=(symbol,),
                        interval=interval, years=tuple(sorted(int(y) for y in years)))
    return (
        sel.scan(lake, keys=False)
        .select("time", *OHLC)
        .rename(OHLC)
        .sort("time")
        .collect()
    )


def as_arrays(bars: pl.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ (high, low, close) as float arrays. """
    return (bars["high"].to_numpy().astype(float), bars["low"].to_numpy().astype(float),
            bars["close"].to_numpy().astype(float))


#!================================================================================(80)
#! volatility
#!--------------------------------------------------------------------------------(80)
def atr(bars: pl.DataFrame, span: int = 14) -> np.ndarray:
    """ Wilder-style ATR as an EWMA of true range (alpha = 1/span).

        Causal: value i uses bars 0..i only. The first value is bar 0's range.
    """
    high, low, close = as_arrays(bars)
    prev = np.concatenate([[close[0]], close[:-1]])
    tr = np.maximum.reduce([high - low, np.abs(high - prev), np.abs(low - prev)])
    out = np.empty_like(tr)
    alpha = 1.0 / span
    acc = tr[0]
    for i, x in enumerate(tr):
        acc = x if i == 0 else acc + alpha * (x - acc)
        out[i] = acc
    return out
