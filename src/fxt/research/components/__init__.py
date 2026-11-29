#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.research.components`

Every registered component, one subpackage per kind. Importing this package
registers all of them, in a fixed order (component contract spec §8, §9).

To add a component: a new module in its kind's folder, plus one import line in
that folder's `__init__.py`.
"""

from . import side_rules  # before labelers: labelers validate side-rule names
from . import samplers, labelers, features, weightings

__all__ = ["features", "labelers", "samplers", "side_rules", "weightings"]
