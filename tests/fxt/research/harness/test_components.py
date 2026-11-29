""" cv, models, sizers, backtests: each kind on its own. """
from __future__ import annotations

import numpy as np
import polars as pl
import pytest

from fxt.research.components.backtests import SimpleBacktest
from fxt.research.components.cv import WalkForward
from fxt.research.components.models import FitData, GBMModel, LogisticModel, TakeAllModel, model_inputs
from fxt.research.components.sizers import AbovePriorSizer, TakeAllSizer, ThresholdSizer
from fxt.research.core import components
from fxt.research.harness.metrics import weighted_auc


def test_registered():
    names = {e["typeid"] for e in components.catalog()}
    assert {"cv/walk_forward@1", "model/take_all@1", "model/logistic@1", "model/gbm@1", "sizer/take_all@1",
            "sizer/threshold@1", "sizer/above_prior@1", "backtest/simple@1"} <= names


# --- cv ---------------------------------------------------------------------------------------


def test_walk_forward_is_purged_and_forward(ds):
    folds = WalkForward().folds(ds)
    assert [f.label for f in folds] == ["2019", "2020", "2021"]
    f = ds.frame
    for fold in folds:
        test_start = f[fold.test]["life_start"].min()
        assert f[fold.train]["life_end"].max() <= test_start            # nothing reaches into the test block
        assert f[fold.train]["t0"].max() < f[fold.test]["t0"].min()
        assert fold.purged > 0
        assert set(f[fold.test]["t0"].dt.year()) == {int(fold.label)}
    assert len(folds[2].train) > len(folds[0].train)                    # expanding window


def test_walk_forward_options(ds):
    assert [f.label for f in WalkForward(lockbox_year=2021).folds(ds)] == ["2019", "2020"]
    assert [f.label for f in WalkForward(first_test_year=2021).folds(ds)] == ["2021"]
    assert [f.label for f in WalkForward(min_train_years=2).folds(ds)] == ["2020", "2021"]
    assert [f.label for f in WalkForward(first_test_year=2016).folds(ds)] == ["2019", "2020", "2021"]


# --- models -----------------------------------------------------------------------------------


def _signal(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 3))
    X[rng.random(n) < 0.05, 2] = np.nan
    p = 1 / (1 + np.exp(-(1.5 * X[:, 0] - 1.0 * X[:, 1])))
    y = (rng.random(n) < p).astype(float)
    return FitData(X, y, rng.uniform(0.5, 1.5, n), ("a", "b", "c"))


def test_take_all_is_the_weighted_base_rate():
    d = _signal()
    p = TakeAllModel().fit(d)(d.X)["prob"]
    assert np.allclose(p, np.average(d.y, weights=d.w))


@pytest.mark.parametrize("model", [LogisticModel(), GBMModel(min_data_in_leaf=20)])
def test_models_learn_a_signal_and_are_deterministic(model):
    train, test = _signal(seed=1), _signal(seed=2)
    p1 = model.fit(train)(test.X)["prob"]
    p2 = model.fit(train)(test.X)["prob"]
    assert np.array_equal(p1, p2)
    assert weighted_auc(test.y, p1, test.w) > 0.75
    assert ((p1 > 0) & (p1 < 1)).all()


def test_logistic_coefficients_point_the_right_way():
    pred = LogisticModel().fit(_signal())
    assert pred.coef["a"] > 0 > pred.coef["b"]


def test_signed_features_are_side_aligned(ds):
    rows = np.arange(50)
    X, names = model_inputs(ds, rows, LogisticModel())
    X0, _ = model_inputs(ds, rows, LogisticModel(side_inputs="none"))
    side = ds.frame[rows]["side"].to_numpy()
    i, j = names.index("ret_24b"), names.index("vol_24b")
    assert np.allclose(np.nan_to_num(X[:, i]), np.nan_to_num(X0[:, i] * side))
    assert np.allclose(np.nan_to_num(X[:, j]), np.nan_to_num(X0[:, j]))   # unsigned: unchanged
    assert names[-1] == "side"


# --- sizers -----------------------------------------------------------------------------------


def test_sizers():
    preds = pl.DataFrame({"prob": [0.2, 0.4, 0.6]})
    assert TakeAllSizer(cap=2).size(preds, 0.5).tolist() == [2, 2, 2]
    assert ThresholdSizer(threshold=0.5).size(preds, 0.1).tolist() == [0, 0, 1]
    assert AbovePriorSizer().size(preds, 0.3).tolist() == [0, 1, 1]
    assert TakeAllSizer.needs == () and ThresholdSizer.needs == ("prob",)


# --- backtest ---------------------------------------------------------------------------------


def test_simple_backtest_costs():
    rows = pl.DataFrame({"symbol": ["EURJPY", "EURUSD", "EURUSD"], "size": [1.0, 0.5, 0.0],
                         "ret": [0.002, -0.001, 0.003], "entry_cost": [1e-5, 2e-5, None],
                         "exit_cost": [3e-5, 4e-5, None], "mid_t0": [120.0, 1.1, 1.1]})
    t = SimpleBacktest(slippage_pips=0.2, commission_bp=0.5).run_trades(rows)
    jpy = 1e-5 + 3e-5 + 2 * 0.2 * 0.01 / 120.0 + 0.5e-4
    usd = 2e-5 + 4e-5 + 2 * 0.2 * 0.0001 / 1.1 + 0.5e-4
    assert t["cost"].to_list() == pytest.approx([jpy, usd, 0.0])
    assert t["net"].to_list() == pytest.approx([0.002 - jpy, 0.5 * (-0.001 - usd), 0.0])
    assert t["gross"].to_list() == pytest.approx([0.002, -0.0005, 0.0])
    with pytest.raises(ValueError, match="no quote"):
        SimpleBacktest().run_trades(rows.with_columns(pl.lit(1.0).alias("size")))
