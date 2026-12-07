#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.manager.sources`: proposal sources

A source turns hourly bars into a proposals table (fxt.manager.contract). Each
is a hashed config plus a pure function `(hours, cfg, symbol) -> proposals`:

    donchian.py       DonchianConfig, donchian_proposals: channel breakout, ATR stop, no take-profit
    random_entry.py   RandomEntryConfig, random_proposals: same rate, random side, no information

    SOURCES[cfg_type](hours, cfg, symbol)   -> proposals (any registered source)
    build_proposals(hours, cfg, symbol)      -> the same, looked up by the config's type
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from collections.abc import Callable

import polars as pl

from .base import SourceConfig
from .donchian import DonchianConfig, donchian_proposals
from .random_entry import RandomEntryConfig, random_proposals

__all__ = [
    "SourceConfig", "DonchianConfig", "donchian_proposals", "RandomEntryConfig", "random_proposals",
    "SOURCES", "build_proposals",
]

SOURCES: dict[type[SourceConfig], Callable[..., pl.DataFrame]] = {
    DonchianConfig: donchian_proposals,
    RandomEntryConfig: random_proposals,
}


def build_proposals(hours: pl.DataFrame, cfg: SourceConfig, symbol: str) -> pl.DataFrame:
    try:
        fn = SOURCES[type(cfg)]
    except KeyError:
        raise TypeError(f"no source registered for {type(cfg).__name__}") from None
    return fn(hours, cfg, symbol)
