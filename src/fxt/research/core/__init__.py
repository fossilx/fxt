"""Core of the component system (component contract spec, 2026-11-28).

Everything a component needs to be declared, identified, wired, validated and stored.
Components themselves live in ``fxt.research.components.<kind>``.
"""

from .builder import BuildError, BuildResult, DataSource, build, input_keys, plan_key
from .component import (
    BuildContext,
    ComponentConfig,
    ComponentError,
    ComponentRegistry,
    component,
    components,
)
from .contracts import Column, ContractError, TableContract
from .hashing import (
    HASH_LEN,
    HashRuleError,
    artifact_key,
    canonical_json,
    check_hash_rules,
    config_hash,
    content_hash,
    is_hash,
)
from .inputs import Bars, External, InputDecl, InputNotDeclared, Inputs, Loaded, Ticks, Upstream
from .kinds import HARNESS_KINDS, STAGE_KINDS, Kind
from .meta import ArtifactMeta, CheckRecord, DatasetKey, FileRef, MetaIntegrityError
from .paths import Research
from .store import (
    ArtifactCollisionError,
    file_sha256,
    read_artifact,
    read_meta,
    read_metas,
    stale_inputs,
    write_artifact_set,
)

__all__ = [
    "HARNESS_KINDS", "HASH_LEN", "STAGE_KINDS",
    "ArtifactCollisionError", "ArtifactMeta", "Bars", "BuildContext", "BuildError", "BuildResult",
    "CheckRecord", "Column", "ComponentConfig", "ComponentError", "ComponentRegistry",
    "ContractError", "DataSource", "DatasetKey", "External", "FileRef", "HashRuleError",
    "InputDecl", "InputNotDeclared", "Inputs", "Kind", "Loaded", "MetaIntegrityError",
    "Research", "TableContract", "Ticks", "Upstream",
    "artifact_key", "build", "canonical_json", "check_hash_rules", "component", "components",
    "config_hash", "content_hash", "file_sha256", "input_keys", "is_hash", "plan_key",
    "read_artifact", "read_meta", "read_metas", "stale_inputs", "write_artifact_set",
]
