#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.research.components.cv.walk_forward`

cv/walk_forward@1: expanding window, one test block per calendar year of t0.

    test year y   usable rows with t0 in year y
    train         usable rows with t0 before year y whose life ends by the test
                  block's first life_start (purge, on the business clock)
    lockbox       rows with t0 in lockbox_year or later are never used

The first test year is `first_test_year`, or the first year with at least
`min_train_years` of data before it.
"""

from __future__ import annotations

import numpy as np
import polars as pl
from pydantic import Field

from fxt.research.core import component

from .base import CVConfig, Fold

__all__ = ["WalkForward"]


@component(kind="cv", name="walk_forward", version=1)
class WalkForward(CVConfig):
    """ Expanding-window walk-forward with yearly test blocks, purged on the business clock. """

    first_test_year: int | None = Field(None, description="first test year; None = after min_train_years")
    min_train_years: int = Field(1, ge=1, description="years of data before the first test year")
    lockbox_year: int | None = Field(None, description="this year and later are never used")


@WalkForward.implementation
def split(dataset, cfg: WalkForward) -> list[Fold]:
    f = dataset.frame.with_row_index("_pos").with_columns(dataset.usable.alias("_ok"),
                                                         pl.col("t0").dt.year().alias("_year"))
    f = f.filter(pl.col("_ok"))
    if cfg.lockbox_year is not None:
        f = f.filter(pl.col("_year") < cfg.lockbox_year)
    years = sorted(f["_year"].unique().to_list())
    if not years:
        return []
    first = cfg.first_test_year if cfg.first_test_year is not None else years[0] + cfg.min_train_years
    pos, year = f["_pos"].to_numpy(), f["_year"].to_numpy()
    start, end = f["life_start"].to_numpy(), f["life_end"].to_numpy()
    folds = []
    for y in (y for y in years if y >= first):
        test = year == y
        boundary = start[test].min()
        before = year < y
        keep = before & (end <= boundary)
        folds.append(Fold(len(folds), str(y), pos[keep], pos[test], int((before & ~keep).sum())))
    return folds
