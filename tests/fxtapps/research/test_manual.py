""" research group `manual`: pivots, S/R zones, change points, ABC patterns on synthetic bars. """
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import polars as pl

from fxtapps.research.cli import discover
from fxtapps.research.manual.common.bars import atr
from fxtapps.research.manual.common.outcomes import forward_moves
from fxtapps.research.manual.common.pivots import known_at, zigzag
from fxtapps.research.manual.p01_sr_zones import PROJECT as P01
from fxtapps.research.manual.p01_sr_zones.sr import random_zones, zone_tests, zones_at
from fxtapps.research.manual.p02_change_points.changepoints import binseg, bocpd, online_changes
from fxtapps.research.manual.p03_abc_patterns.abc import find_abc


def _bars_from_path(close: np.ndarray, spread: float = 0.0) -> pl.DataFrame:
    n = len(close)
    t0 = datetime(2024, 1, 8, tzinfo=UTC)
    return pl.DataFrame({
        "time": pl.datetime_range(t0, t0 + timedelta(hours=n - 1), "1h", time_unit="ms", time_zone="UTC", eager=True),
        "open": close, "high": close + spread, "low": close - spread, "close": close,
    })


def _path(points: list[float], steps: int = 10) -> np.ndarray:
    """ Straight lines between turning points, `steps` bars per leg. """
    out = [points[0]]
    for a, b in zip(points[:-1], points[1:]):
        out += list(np.linspace(a, b, steps + 1)[1:])
    return np.asarray(out, dtype=float)


#!-- layout
def test_group_is_discovered():
    found = discover()
    assert found["manual"] == ["p01_sr_zones", "p02_change_points", "p03_abc_patterns"]
    assert P01.key == "manual/p01_sr_zones"
    assert "pivots" in P01.group.data_dirs


#!-- pivots
def test_zigzag_finds_turns_and_confirms_later():
    bars = _bars_from_path(_path([100, 110, 104, 112, 103]))
    piv = zigzag(bars, pct=0.03)
    assert piv["price"].to_list() == [100.0, 110.0, 104.0, 112.0]  # the 103 low is still forming
    assert piv["kind"].to_list() == [-1, 1, -1, 1]
    assert (piv["confirm_idx"] > piv["idx"]).all()
    assert piv["idx"].to_list() == [0, 10, 20, 30]
    assert known_at(piv, 23).height == 2                            # the 104 low isn't confirmed yet


def test_zigzag_atr_threshold_runs():
    rng = np.random.default_rng(1)
    bars = _bars_from_path(100 + np.cumsum(rng.normal(0, 0.1, 500)), spread=0.05)
    piv = zigzag(bars, atr_mult=3)
    assert piv.height > 5
    assert (piv["kind"].diff().drop_nulls().abs() == 2).all()      # strictly alternating


#!-- S/R zones
def test_zones_cluster_repeated_levels_and_tests_resolve():
    # a range between ~100 and ~110, touched three times each, then a drop back into support
    pts = [105, 110, 100, 110.2, 100.1, 109.9, 99.9, 108, 100.05, 106]
    bars = _bars_from_path(_path(pts))
    piv = zigzag(bars, pct=0.02)
    as_of = int(piv["confirm_idx"].max())
    zones = zones_at(piv, as_of, width=1.0)
    assert zones.height == 2
    assert sorted(round(c) for c in zones["center"].to_list()) == [100, 110]
    assert zones["touches"].min() >= 3

    # extend: come down to 100 and bounce to 104 -> support held
    tail = _bars_from_path(np.concatenate([bars["close"].to_numpy(), _path([106, 100.2, 104])[1:]]))
    t = zone_tests(tail, zones, start=bars.height, end=tail.height, scale=np.ones(tail.height), react=1.0)
    sup = t.filter(pl.col("center") < 105).row(0, named=True)
    assert sup["outcome"] == "held" and sup["from"] == "above"

    rz = random_zones(zones, 95, 115, seed=3)
    assert rz.height == zones.height
    assert np.allclose((rz["high"] - rz["low"]).to_numpy(), (zones["high"] - zones["low"]).to_numpy())


#!-- change points
def test_bocpd_detects_volatility_jump_after_it_happens():
    rng = np.random.default_rng(0)
    r = np.concatenate([rng.normal(0, 1e-4, 400), rng.normal(0, 8e-4, 300)])
    run = bocpd(r, hazard=1 / 200)
    cps = online_changes(run, min_drop=50)
    assert cps.height >= 1
    first = cps.filter(pl.col("detect_t") >= 400).row(0, named=True)
    assert 400 <= first["detect_t"] < 440                       # seen soon after, never before
    assert abs(first["cp_t"] - 400) <= 10
    assert run["map_rl"][399] > 300                              # one long run before the jump


def test_binseg_meanvar_and_linear():
    rng = np.random.default_rng(0)
    r = np.concatenate([rng.normal(0, 1, 300), rng.normal(0, 4, 300)])
    assert any(abs(c - 300) <= 5 for c in binseg(r, "meanvar"))
    y = _path([0, 10, 4], steps=100) + rng.normal(0, 0.1, 201)
    cps = binseg(y, "linear", min_size=20)
    assert any(abs(c - 100) <= 5 for c in cps)


#!-- ABC
def test_find_abc_textbook_down_correction():
    # uptrend 100 -> 120 (p0), A down to 110, B up to 116 (60%), C down to 104 (C = 1.2A), then up
    bars = _bars_from_path(_path([100, 120, 110, 116, 104, 118]))
    piv = zigzag(bars, pct=0.02)
    abc = find_abc(piv)
    row = abc.filter(pl.col("p0") == 120).row(0, named=True)
    assert row["direction"] == -1
    assert np.isclose(row["b_ratio"], 0.6) and np.isclose(row["c_ratio"], 1.2)
    assert row["confirm_idx"] > row["p3_idx"]
    assert 0 < row["score"] <= 1


def test_find_abc_rejects_full_retrace():
    bars = _bars_from_path(_path([100, 120, 110, 121, 108, 118]))   # B retraces >100% of A
    abc = find_abc(zigzag(bars, pct=0.02))
    assert abc.filter(pl.col("p0") == 120).is_empty()


#!-- outcomes
def test_forward_moves_signs_and_edges():
    bars = _bars_from_path(_path([100, 110, 100], steps=10), spread=0.1)
    out = forward_moves(bars, idx=[0, 10, 19], side=[1, -1, 1], horizon=5, scale=atr(bars))
    assert out["ret"][0] > 0 and out["ret"][1] > 0                   # long into the rise, short into the fall
    assert out["ret"][2] is None                                     # too close to the end
