"""Volatility shared by the sampler (CUSUM normalisation) and the labeler (barrier width)."""

from __future__ import annotations

import polars as pl


def ewma_vol(
    bars: pl.DataFrame,
    *,
    price: str = "mid_close",
    span: int = 24,
    warmup: int = 24,
    floor: float = 1e-6,
) -> pl.Series:
    """EWMA volatility of log returns, one value per bar (null during warmup).

    vol_t uses returns up to and including bar t, so it is known at that bar's close.
    """
    r2 = pl.col(price).log().diff().pow(2)
    vol = pl.max_horizontal(r2.ewm_mean(span=span, adjust=False, ignore_nulls=True).sqrt(), pl.lit(floor))
    vol = pl.when(pl.int_range(pl.len()) >= warmup).then(vol)
    return bars.select(vol.alias("vol")).to_series()