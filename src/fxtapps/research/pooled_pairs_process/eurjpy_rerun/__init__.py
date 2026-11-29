#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
research project: pooled_pairs_process/eurjpy_rerun

Goal: rerun the earlier EURJPY baseline (ML pipeline spec v3 §9.5) on
fxt.research: CUSUM h=3 follow + triple barrier k=1 N=48, test years
2016–2023, lockbox 2024. Two specs: the take-all baseline (a control) and
the GBM meta-model with the above-prior sizer.

See README.md for the commands, in order, and what each one creates.
"""

from __future__ import annotations

from pathlib import Path

from fxt.research.scopes import project_from_module

from ..common import GROUP

__all__ = ["EXPERIMENTS", "PROJECT"]

PROJECT = project_from_module(__name__, group=GROUP)

#: the project's experiment specs
EXPERIMENTS = Path(__file__).parent / "experiments"
