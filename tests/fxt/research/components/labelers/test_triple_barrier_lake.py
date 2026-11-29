""" Parity with v1 on the real lake: EURJPY CUSUM events labeled on 1MIN bars.
    Run with `pixi run test-slow`. Skipped without EURJPY 1HOUR and 1MIN bars. """

from __future__ import annotations

import polars as pl
import pytest

from fxt.research.components.labelers import TripleBarrierLabeler
from fxt.research.components.samplers import CusumSampler
from fxt.research.core import Kind, Research, SymbolKey, build, read_artifact
from fxt.research.sources import LakeSource
from fxt.research_v1.labelers import TripleBarrierLabeler as LabelerV1
from fxt.research_v1.samplers import CUSUMSampler as CusumV1

pytestmark = pytest.mark.slow

EURJPY = SymbolKey(source="dukascopy", market="forex", symbol="EURJPY")
COMPARE = ["t0", "touch", "t1", "exit_price", "vol", "upper", "lower", "vertical_time", "side",
           "outcome", "meta_label", "touch_ret", "hours_to_exit"]


@pytest.fixture(scope="module")
def real_lake():
    try:
        from fxt.services import get_lake
        lake = get_lake()
    except Exception as exc:
        pytest.skip(f"no project settings: {exc}")
    for interval in ("1HOUR", "1MIN"):
        if not lake.derived.scan(source="dukascopy", market="forex", symbol="EURJPY", interval=interval):
            pytest.skip(f"no EURJPY {interval} bars in the lake")
    return lake


def _bars(lake, interval: str, cols) -> pl.DataFrame:
    return lake.scan_df("derived", keys=False, source="dukascopy", market="forex", symbol="EURJPY",
                        interval=interval).select(cols).sort("time")


def test_triple_barrier_matches_v1_on_real_bars(real_lake, tmp_path):
    research = Research(tmp_path / "research")
    source = LakeSource(real_lake)
    ev = build(CusumSampler(), EURJPY, research=research, source=source)
    lab = build(TripleBarrierLabeler(), EURJPY, research=research, source=source,
                upstream={"events": ev.artifact_key})
    v2, _ = read_artifact(research, Kind.LABELER, lab.artifact_key, EURJPY)

    ohlc = ["time", "mid_open", "mid_high", "mid_low", "mid_close"]
    hourly, minute = _bars(real_lake, "1HOUR", ohlc), _bars(real_lake, "1MIN", ohlc)
    events = CusumV1().sample(hourly, symbol="EURJPY")
    v1 = LabelerV1().label(events, hourly, fine_bars=minute).with_side("follow").frame
    v1 = v1.rename({"ret": "touch_ret"})

    assert v2.height == v1.height > 0
    assert v2.select(COMPARE).equals(v1.select(COMPARE))
