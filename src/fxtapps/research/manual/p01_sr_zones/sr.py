#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
manual/p01_sr_zones: support/resistance zones from clustered pivots

    piv   = zigzag(bars, atr_mult=3)
    zones = zones_at(piv, as_of=i, width=0.5 * atr(bars)[i])      # what a trader sees at bar i
    tests = zone_tests(bars, zones, start=i + 1, end=i + 500, scale=atr(bars), react=1.0)

Zones: confirmed pivots (only those known at `as_of`), sorted by price and
merged greedily while the gap to the cluster's running mean is < `width`.
Each zone keeps

    low, high, center       price band (the pivots' range, padded to at least `width`)
    touches                 pivots in the cluster (n_highs + n_lows)
    last_idx                most recent pivot bar in the zone
    score                   sum of exp(-(as_of - pivot_idx) / half_life): recent, repeated touches rank higher

Zone tests: after `start`, the first time price enters each zone from one
side. Then whichever comes first: a close `react` x scale beyond the side it
came from (`held`), or a close `react` x scale through the other side
(`broke`), or neither by `end` (`open`). Both use closes, so the two outcomes
are judged the same way.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

import numpy as np
import polars as pl

from fxtapps.research.manual.common.bars import as_arrays
from fxtapps.research.manual.common.pivots import known_at

__all__ = ["zones_at", "zone_tests", "random_zones"]


#!================================================================================(80)
#! zones
#!--------------------------------------------------------------------------------(80)
def zones_at(
    pivots: pl.DataFrame,
    as_of: int,
    width: float,
    *,
    lookback: int | None = None,
    half_life: float = 500.0,
    min_touches: int = 2,
) -> pl.DataFrame:
    """ Zones from the pivots confirmed by bar `as_of` (optionally only the last `lookback` bars). """
    p = known_at(pivots, as_of)
    if lookback is not None:
        p = p.filter(pl.col("idx") >= as_of - lookback)
    p = p.sort("price")
    price = p["price"].to_numpy()
    idx = p["idx"].to_numpy()
    kind = p["kind"].to_numpy()

    clusters: list[list[int]] = []
    for k in range(len(price)):
        if clusters and price[k] - price[clusters[-1]].mean() < width:
            clusters[-1].append(k)
        else:
            clusters.append([k])

    rows = []
    for c in clusters:
        if len(c) < min_touches:
            continue
        pr = price[c]
        lo, hi = pr.min(), pr.max()
        pad = max(0.0, (width - (hi - lo)) / 2)
        rows.append({
            "low": lo - pad, "high": hi + pad, "center": float(pr.mean()),
            "touches": len(c), "n_highs": int((kind[c] > 0).sum()), "n_lows": int((kind[c] < 0).sum()),
            "last_idx": int(idx[c].max()),
            "score": float(np.exp(-(as_of - idx[c]) / half_life).sum()),
        })
    schema = {"low": pl.Float64, "high": pl.Float64, "center": pl.Float64, "touches": pl.Int64,
              "n_highs": pl.Int64, "n_lows": pl.Int64, "last_idx": pl.Int64, "score": pl.Float64}
    return pl.DataFrame(rows, schema=schema).sort("score", descending=True)


#!================================================================================(80)
#! do zones hold?
#!--------------------------------------------------------------------------------(80)
def zone_tests(
    bars: pl.DataFrame,
    zones: pl.DataFrame,
    start: int,
    end: int,
    scale: np.ndarray,
    react: float = 1.0,
) -> pl.DataFrame:
    """ First test of each zone in bars [start, end): held / broke / open (see module doc). """
    high, low, close = as_arrays(bars)
    end = min(end, len(close))
    out = []
    for z in zones.iter_rows(named=True):
        zl, zh = z["low"], z["high"]
        res = {"center": z["center"], "touches": z["touches"], "score": z["score"],
               "from": None, "test_idx": None, "outcome": "untested", "bars_to_outcome": None}
        if start < 1 or start >= end:
            out.append(res)
            continue
        side = 1 if close[start - 1] > zh else (-1 if close[start - 1] < zl else 0)
        if side == 0:                                     # already inside: not a clean test
            res["outcome"] = "inside"
            out.append(res)
            continue
        for i in range(start, end):
            entered = low[i] <= zh if side > 0 else high[i] >= zl
            if not entered:
                continue
            res.update({"from": "above" if side > 0 else "below", "test_idx": i, "outcome": "open"})
            d = react * scale[i]
            for j in range(i, end):
                if side > 0:                              # support test
                    if close[j] < zl - d:
                        res.update(outcome="broke", bars_to_outcome=j - i)
                        break
                    if close[j] > zh + d:
                        res.update(outcome="held", bars_to_outcome=j - i)
                        break
                else:                                     # resistance test
                    if close[j] > zh + d:
                        res.update(outcome="broke", bars_to_outcome=j - i)
                        break
                    if close[j] < zl - d:
                        res.update(outcome="held", bars_to_outcome=j - i)
                        break
            break
        out.append(res)
    schema = {"center": pl.Float64, "touches": pl.Int64, "score": pl.Float64, "from": pl.Utf8,
              "test_idx": pl.Int64, "outcome": pl.Utf8, "bars_to_outcome": pl.Int64}
    return pl.DataFrame(out, schema=schema)


def random_zones(zones: pl.DataFrame, lo: float, hi: float, seed: int = 0) -> pl.DataFrame:
    """ Control: the same number of zones, same widths, at uniform random prices in [lo, hi]. """
    rng = np.random.default_rng(seed)
    w = (zones["high"] - zones["low"]).to_numpy()
    c = rng.uniform(lo, hi, size=len(w))
    return zones.with_columns(
        pl.Series("center", c), pl.Series("low", c - w / 2), pl.Series("high", c + w / 2),
    )
