#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
trade_manager/p02_policy_bandit: config

    cfg = BanditConfig(baseline="86135489dd3e")           # a p01 result folder (its config hash)
    cfg = BanditConfig(baseline="86135489dd3e", model="ridge", margin_r=0.05)
    cfg.hash                                              -> results folder name

Fixed before looking at any result, so the variants below are one pre-registered
set rather than a search:

    variant          decision per test proposal
    best_fixed       the policy with the best mean net R in the training years (the bar to beat)
    select           the policy with the highest predicted net R
    select_decline   as select, but decline (0 R) when the best prediction is below margin_r
    gate             best_fixed, but decline when its predicted net R is below margin_r

The model is one regressor per policy: entry features -> that policy's net R.
Folds: test each year from `first_test_year` (default: the first year with
`min_train_years` before it); train on earlier years, dropping any trade that
was still open when the test year began.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from fxt.core.hashing import content_hash

__all__ = ["BanditConfig", "GBMParams", "VARIANTS", "CONFIG_TYPE"]

CONFIG_TYPE = "trade_manager/p02_policy_bandit@1"
VARIANTS: tuple[str, ...] = ("best_fixed", "select", "select_decline", "gate")


class GBMParams(BaseModel):
    """ Fixed, not tuned: tuning would be more trials on a few thousand trades. """
    model_config = ConfigDict(frozen=True, extra="forbid")
    num_boost_round: int = 150
    learning_rate: float = 0.03
    num_leaves: int = 7
    max_depth: int = 3
    min_data_in_leaf: int = 50
    lambda_l2: float = 5.0
    feature_fraction: float = 0.8
    bagging_fraction: float = 0.8
    seed: int = 42


class BanditConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    #: p01 result to learn from (folder name under p01's results/)
    baseline: str
    #: proposal kinds evaluated, each with its own models ("random" is the control)
    kinds: tuple[Literal["real", "random"], ...] = ("real", "random")
    model: Literal["gbm", "ridge"] = "gbm"
    gbm: GBMParams = GBMParams()
    ridge_alpha: float = Field(10.0, gt=0)
    #: decline when the predicted net R is below this
    margin_r: float = 0.0
    first_test_year: int | None = None
    min_train_years: int = Field(3, ge=1)

    @property
    def hash(self) -> str:
        return content_hash(CONFIG_TYPE, self.model_dump(mode="json"))

    def label(self) -> str:
        return f"{self.model} bandit on p01 {self.baseline} (margin {self.margin_r:+g} R)"
