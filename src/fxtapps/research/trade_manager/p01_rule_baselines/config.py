#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
trade_manager/p01_rule_baselines: config

    cfg = BaselineConfig(symbols=("EURJPY", "USDJPY"))
    cfg = cfg.model_copy(update={"source": DonchianConfig(channel=55)})
    cfg.policy_objects()   -> [Fixed(...), TrailOnly(...), ...]   (default_policies() when `policies` is empty)
    cfg.hash               -> results folder name

Policies are given as dicts ({"kind": "trail_only", "trail": "wide"}) so the
config stays one plain hashable document; `kind` is a key of fxt.manager.policies.POLICIES.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from fxt.core.hashing import content_hash
from fxt.manager.broker import BrokerConfig
from fxt.manager.policies import POLICIES, RulePolicy, default_policies
from fxt.manager.sources import DonchianConfig

from ..common import LOCKBOX_YEAR

__all__ = ["BaselineConfig", "CONFIG_TYPE"]

CONFIG_TYPE = "trade_manager/p01_rule_baselines@1"


class BaselineConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    #!-- data
    symbols: tuple[str, ...] = ("EURJPY",)
    #: () = every year with 1MIN bars, minus exclude_years
    years: tuple[int, ...] = ()
    exclude_years: tuple[int, ...] = (LOCKBOX_YEAR,)
    source_name: str = "dukascopy"
    market: str = "forex"

    #!-- what runs
    source: DonchianConfig = DonchianConfig()
    broker: BrokerConfig = BrokerConfig()
    #: () = default_policies()
    policies: tuple[dict[str, Any], ...] = ()
    #: random-proposal controls per symbol, each at the source's rate
    random_seeds: int = Field(3, ge=0)
    #: keep every decision step (large); episode replays re-simulate instead
    keep_steps: bool = False

    @field_validator("symbols")
    @classmethod
    def _upper(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v:
            raise ValueError("need at least one symbol")
        return tuple(dict.fromkeys(s.upper() for s in v))

    @field_validator("policies")
    @classmethod
    def _policies(cls, v: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], ...]:
        for d in v:
            if d.get("kind") not in POLICIES:
                raise ValueError(f"unknown policy kind {d.get('kind')!r} (known: {sorted(POLICIES)})")
        return v

    def policy_objects(self) -> list[RulePolicy]:
        if not self.policies:
            return default_policies()
        out = []
        for d in self.policies:
            args = {k: v for k, v in d.items() if k != "kind"}
            out.append(POLICIES[d["kind"]](**args))
        return out

    def keep_year(self, year: int) -> bool:
        return (not self.years or year in self.years) and year not in self.exclude_years

    @property
    def hash(self) -> str:
        return content_hash(CONFIG_TYPE, self.model_dump(mode="json"))

    def label(self) -> str:
        yrs = "all years" if not self.years else f"{min(self.years)}-{max(self.years)}"
        return f"{self.source.label} on {','.join(self.symbols)} ({yrs})"
