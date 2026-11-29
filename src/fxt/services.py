#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
A service is defined as any singletons/etc that need to use SETTINGS when
initialized!
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from functools import lru_cache
from fxt.settings import get_settings, get_secrets


#!================================================================================(80)
#! for: parquet store
#!--------------------------------------------------------------------------------(80)
from fxt.core.io.parquet_store import ParquetStore

@lru_cache
def get_parquet_store() -> ParquetStore:
    """ Returns the ParquetStore singleton.
    """
    return ParquetStore(settings=get_settings().parquet_store)
#


#!================================================================================(80)
#! for: datalake
#!--------------------------------------------------------------------------------(80)
from fxt.data.paths import Lake

@lru_cache
def get_lake() -> Lake:
    """ Returns the Lake utility singleton.
    """
    return Lake(root=get_settings().paths.lake)
#

#!================================================================================(80)
#! for: research
#!--------------------------------------------------------------------------------(80)
#! Research has no global singleton: artifacts live in each research group's
#! scope and runs in each project's experiments.db. See fxt.research.scopes
#! (`Project(...).paths().research`, `.experiments_db`) and fxt.research.pipeline.



#!================================================================================(80)
#! gogogogog
#!--------------------------------------------------------------------------------(80)
if(__name__ == "__main__"):
    from rich import print
    from rich.pretty import pprint

    print()
    print()
    print("# [green bold]Settings Objects Summary[/]")
    pprint(get_settings())
    pprint(get_secrets())
    print()
    print("# [green bold]Settings Objects Summary[/]")
    pprint(get_lake())
    


