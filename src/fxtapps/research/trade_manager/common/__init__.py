#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
research group `trade_manager`: shared code + the group declaration

Nothing shared yet beyond `fxt.manager`; code used by two projects moves here.
"""

#!================================================================================(80)
#! imports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from fxt.research.scopes import group_from_module

__all__ = ["GROUP", "LOCKBOX_YEAR"]

#: never read unless the user asks (same convention as the v3 pipeline)
LOCKBOX_YEAR = 2024


#!================================================================================(80)
#! expected to be defined
#!--------------------------------------------------------------------------------(80)
GROUP = group_from_module(__name__)
