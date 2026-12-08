""" research group `trade_manager`: layout, config, the p01 study on synthetic bars, notebooks parse. """
from __future__ import annotations

import ast
from pathlib import Path

import polars as pl
import pytest
from click.testing import CliRunner

from fxt.manager.market import MarketData
from fxt.manager.testing import random_walk_minutes
from fxtapps.research.cli import cli, discover
from fxtapps.research.trade_manager.common import results_dir
from fxtapps.research.trade_manager.p01_rule_baselines import PROJECT
from fxtapps.research.trade_manager.p01_rule_baselines.config import BaselineConfig
from fxtapps.research.trade_manager.p01_rule_baselines.study import BaselineResults, run_study, study_from_market

NOTEBOOKS = sorted((Path(__file__).parents[3] / "src" / "fxtapps" / "research" / "trade_manager").glob(
    "*/notebooks/*.ju.py"))


def test_group_is_discovered():
    assert discover()["trade_manager"] == ["p01_rule_baselines", "p02_policy_bandit", "p03_entry_context"]
    assert PROJECT.key == "trade_manager/p01_rule_baselines"
    assert "results" not in PROJECT.data_dirs


def test_results_live_outside_data(tmp_path):
    d = results_dir(PROJECT, tmp_path)
    assert d == tmp_path / "trade_manager" / "p01_rule_baselines" / "results" and d.is_dir()
    assert "data" not in d.relative_to(tmp_path).parts


def test_cli_help():
    r = CliRunner().invoke(cli, ["trade_manager", "p01_rule_baselines", "--help"])
    assert r.exit_code == 0, r.output
    assert "run" in r.output and "brief" in r.output


def test_config():
    cfg = BaselineConfig()
    assert cfg.hash == BaselineConfig().hash
    assert cfg.hash != BaselineConfig(symbols=("USDJPY",)).hash
    assert not cfg.keep_year(2024) and cfg.keep_year(2023)
    assert len(cfg.policy_objects()) == 7
    two = BaselineConfig(policies=({"kind": "trail_only", "trail": "wide"}, {"kind": "fixed", "tp_r": 3.0}))
    assert [p.name for p in two.policy_objects()] == ["trail_only[wide]", "fixed[3R]"]
    with pytest.raises(ValueError):
        BaselineConfig(policies=({"kind": "nope"},))
    # a synthetic run never shares a folder with a real one
    assert BaselineConfig(data="synthetic").hash != cfg.hash
    assert BaselineConfig(sides="long").hash != cfg.hash and BaselineConfig(sides="long").side_value == 1


def test_one_sided_study_has_a_one_sided_control():
    cfg = BaselineConfig(data="synthetic", synthetic_years=(2021, 2021), sides="short",
                         policies=({"kind": "fixed", "tp_r": 2.0},), random_seeds=1)
    res = run_study(None, cfg)
    assert set(res.proposals["side"].unique()) == {-1}
    assert set(res.proposals["kind"].unique()) == {"real", "random"}


@pytest.fixture(scope="module")
def results() -> BaselineResults:
    md = MarketData.from_frames("EURJPY", random_walk_minutes(2021, 2021, seed=11))
    cfg = BaselineConfig(policies=({"kind": "fixed", "tp_r": 2.0}, {"kind": "trail_only", "trail": "mid"}),
                         random_seeds=2)
    return study_from_market({"EURJPY": md}, cfg)


def test_study_on_a_random_walk(results):
    s = results.summary()
    assert set(s["kind"]) == {"real", "random"} and s.height == 4
    # no information anywhere: nothing should look clearly profitable
    assert (s["net_r"] < 0.05).all()
    vr = results.vs_random()
    assert vr.height == 2 and (vr["seeds"] == 2).all()
    assert results.by("year").height == 2
    assert any("management spread" in c for c in results.conclusions())


def test_save_and_load(results, tmp_path):
    d = results.save(tmp_path)
    assert (d / "brief.md").exists() and (d / "summary.json").exists()
    back = BaselineResults.load(d)
    assert back.cfg == results.cfg and back.episodes.equals(results.episodes)


@pytest.mark.parametrize("nb", NOTEBOOKS, ids=lambda p: p.name)
def test_notebooks_parse(nb):
    text = nb.read_text()
    assert "# %%" in text and "formats: ipynb,.ju.py:percent" in text
    ast.parse(text)
