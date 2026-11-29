"""Canonical hashing for component configs and artifact keys (component contract spec §4).

Two identifiers:

- ``config_hash``: the component's type id + its own parameters. Stable whatever feeds it.
- ``artifact_key``: a config hash + the keys (or data ids) of every input. Identifies one
  stored output.

Hash rules (checked when a config class is defined, see ``check_hash_rules``):

- no ``int | float`` unions (``k=1`` and ``k=1.0`` must hash the same; type numeric fields as
  ``float``),
- no ``set`` / ``frozenset`` fields (dump order isn't stable; use tuples),
- NaN and inf are rejected when hashing.
"""

from __future__ import annotations

import hashlib
import json
import types
import typing
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

HASH_LEN = 12

__all__ = [
    "HASH_LEN",
    "HashRuleError",
    "artifact_key",
    "canonical_json",
    "check_hash_rules",
    "config_hash",
    "content_hash",
    "is_hash",
]


class HashRuleError(TypeError):
    """A config class breaks a hash rule. Raised when the class is defined."""


def canonical_json(obj: Any) -> str:
    """Deterministic JSON: sorted keys, no whitespace, ASCII only, NaN/inf rejected."""
    try:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    except ValueError as exc:  # allow_nan=False raises ValueError
        raise ValueError(f"cannot hash a non-finite float: {exc}") from exc


def content_hash(obj: Any, length: int = HASH_LEN) -> str:
    """First ``length`` hex chars of sha256 over the canonical JSON of ``obj``."""
    return hashlib.sha256(canonical_json(obj).encode("ascii")).hexdigest()[:length]


def config_hash(typeid: str, payload: Mapping[str, Any]) -> str:
    """Hash of a component's settings: type id (``kind/name@version``) + parameter payload."""
    return content_hash({"type": typeid, "payload": dict(payload)})


def artifact_key(config_hash_: str, inputs: Mapping[str, str]) -> str:
    """Hash of one stored output: its config hash + ``{role: input artifact key or data id}``."""
    if not is_hash(config_hash_):
        raise ValueError(f"not a config hash: {config_hash_!r}")
    return content_hash({"config": config_hash_, "inputs": dict(inputs)})


def is_hash(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == HASH_LEN
        and all(c in "0123456789abcdef" for c in value)
    )


# --- hash rules -----------------------------------------------------------------------------


def check_hash_rules(model: type[BaseModel]) -> None:
    """Raise ``HashRuleError`` if any field of ``model`` (or of nested models) breaks a rule."""
    _check_model(model, seen=set())


def _check_model(model: type[BaseModel], seen: set[type]) -> None:
    if model in seen:
        return
    seen.add(model)
    for name, field in model.model_fields.items():
        _check_type(field.annotation, f"{model.__name__}.{name}", seen)


def _check_type(tp: Any, where: str, seen: set[type]) -> None:
    if tp is None:
        return
    origin = typing.get_origin(tp)
    args = typing.get_args(tp)

    if origin is typing.Annotated:
        _check_type(args[0], where, seen)
        return

    if tp in (set, frozenset) or origin in (set, frozenset):
        raise HashRuleError(f"{where}: sets don't dump in a stable order; use a tuple")

    if origin in (typing.Union, types.UnionType):
        members = {a for a in args if a is not type(None)}
        if int in members and float in members:
            raise HashRuleError(f"{where}: int | float union; type the field as float")
        for a in args:
            _check_type(a, where, seen)
        return

    if origin is typing.Literal:
        return

    for a in args:
        if a is not Ellipsis:
            _check_type(a, where, seen)

    if isinstance(tp, type) and issubclass(tp, BaseModel):
        _check_model(tp, seen)
