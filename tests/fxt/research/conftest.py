#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
Shared fixtures for fxt.research: a ParquetStore with a test namespace, a
research root, and a tiny synthetic lake whose bar files carry real BarsMeta
footers (so LakeSource reads them exactly as it reads the real lake).
"""

from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest

from fxt.core.io.hash_cache import sha256_uncached
from fxt.core.io.parquet_store import ParquetStore, ParquetStoreSettings
from fxt.core.versioned import VersionedModelIO
from fxt.data.models import DATA_MODELS, BarsMeta, CheckRecord, DatasetKey, InputRef, Transform
from fxt.data.paths import Lake, LakeKey
from fxt.research.core import Research, SymbolKey
from fxt.research.sources import LakeSource

TEST_STORE = ParquetStore(settings=ParquetStoreSettings(namespace="fxt-test"))
EURJPY = SymbolKey(source="dukascopy", market="forex", symbol="EURJPY")


def make_hourly_bars(start: datetime, hours: int, seed: int = 7, vol: float = 0.0008) -> pl.DataFrame:
    """ Random-walk hourly bars (open-time stamps), weekends left out like real FX. """
    rng = random.Random(seed)
    times, closes, p = [], [], 120.0
    t = start
    while len(times) < hours:
        if t.weekday() < 5:
            p *= math.exp(rng.gauss(0.0, vol) + (0.004 if rng.random() < 0.01 else 0.0))
            times.append(t)
            closes.append(p)
        t += timedelta(hours=1)
    return pl.DataFrame({
        "time": pl.Series(times, dtype=pl.Datetime("us", "UTC")),
        "mid_close": closes,
        "bid_close": [c - 0.004 for c in closes],
    })


def write_bars(lake: Lake, symbol: str, bars: pl.DataFrame, *, interval: str = "1HOUR",
               failed: bool = False) -> list[Path]:
    """ One yearly derived file per year in `bars`, each stamped with BarsMeta. """
    io = VersionedModelIO(DATA_MODELS, TEST_STORE)
    paths = []
    for (year,), part in bars.group_by(pl.col("time").dt.year(), maintain_order=True):
        key = LakeKey(source="dukascopy", market="forex", symbol=symbol, interval=interval, year=year)
        path = lake.derived.file(key)
        checks = (CheckRecord(name="bars: time unique", status="fail" if failed else "pass"),)
        meta = BarsMeta(
            dataset=DatasetKey(source="dukascopy", market="forex", symbol=symbol, interval=interval),
            start=datetime(year, 1, 1, tzinfo=UTC), end=datetime(year + 1, 1, 1, tzinfo=UTC),
            inputs=(InputRef(path=f"raw/{symbol}-{year}.parquet", typeid="RawMeta@1", sha256="0" * 64),),
            transform=Transform(name="resample_bars", version=1),
            checks=checks, rows=part.height,
        )
        io.write(part, path, meta)
        paths.append(path)
    return paths


@pytest.fixture
def research(tmp_path) -> Research:
    return Research(tmp_path / "research", store=TEST_STORE, hasher=sha256_uncached)


@pytest.fixture
def lake(tmp_path) -> Lake:
    return Lake(root=tmp_path / "lake")


@pytest.fixture
def lake_source(lake) -> LakeSource:
    return LakeSource(lake, store=TEST_STORE, hasher=sha256_uncached)


@pytest.fixture
def eurjpy_bars() -> pl.DataFrame:
    # mid-Nov 2019 → Feb 2020: crosses a year boundary, ~1,500 bars
    return make_hourly_bars(datetime(2019, 11, 18, tzinfo=UTC), 1500)


@pytest.fixture
def bar_maker():
    """ `make_hourly_bars` as a fixture (tests run with --import-mode=importlib). """
    return make_hourly_bars


@pytest.fixture
def bar_writer(lake):
    """ `write_bars` bound to the test lake. """
    def write(symbol: str, bars: pl.DataFrame, **kw) -> list[Path]:
        return write_bars(lake, symbol, bars, **kw)
    return write
