""" Parity with v1 on the real lake: EURJPY 1HOUR bars, every year present.
    Run with `pixi run test-slow`. Skipped when the lake has no EURJPY 1HOUR bars. """

from __future__ import annotations

import polars as pl
import pytest

from fxt.research.components.samplers import CusumSampler
from fxt.research.core import Kind, Research, SymbolKey, build, read_artifact
from fxt.research.sources import LakeSource
from fxt.research_v1.samplers import CUSUMSampler as CusumV1

pytestmark = pytest.mark.slow

EURJPY = SymbolKey(source="dukascopy", market="forex", symbol="EURJPY")
COMPARE = ["t0", "direction", "price_t0", "ret", "z", "vol"]


@pytest.fixture(scope="module")
def real_lake():
    try:
        from fxt.services import get_lake
        lake = get_lake()
    except Exception as exc:  # settings not loadable here
        pytest.skip(f"no project settings: {exc}")
    if not lake.derived.scan(source="dukascopy", market="forex", symbol="EURJPY", interval="1HOUR"):
        pytest.skip("no EURJPY 1HOUR bars in the lake")
    return lake


def test_cusum_matches_v1_on_real_bars(real_lake, tmp_path):
    research = Research(tmp_path / "research")            # project ParquetStore, real metadata
    res = build(CusumSampler(), EURJPY, research=research, source=LakeSource(real_lake))
    v2, _ = read_artifact(research, Kind.SAMPLER, res.artifact_key, EURJPY)

    bars = real_lake.scan_df("derived", keys=False, source="dukascopy", market="forex",
                             symbol="EURJPY", interval="1HOUR").select("time", "mid_close").sort("time")
    v1 = CusumV1().sample(bars, symbol="EURJPY").frame

    assert v2.height == v1.height > 0
    assert v2.select(COMPARE).equals(v1.select(COMPARE))
    years = bars["time"].dt.year().unique().sort().to_list()
    assert {int(p.parent.name.removeprefix("year=")) for p in res.paths} >= set(years)
    assert v2.filter(pl.col("t0").dt.year() == years[0]).height > 0
