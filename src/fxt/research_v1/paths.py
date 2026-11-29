#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.research_v1.paths`: moved to `fxt.research.scopes`. Re-exported here so
existing projects keep working; import from `fxt.research.scopes` in new code.
"""

from fxt.research.scopes import *
from fxt.research.scopes import (
    ARTIFACTS_DIR,
    COMMON,
    DATA_DIR,
    EXPERIMENTS_DB,
    LAKE_DIR,
    LOCKBOX_DB,
    RESEARCH_DIR,
    RESERVED_DATA_DIRS,
    RESERVED_GROUPS,
    RESERVED_PROJECTS,
    __all__,
)
