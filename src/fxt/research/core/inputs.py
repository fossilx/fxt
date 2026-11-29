"""Input declarations and the ``Inputs`` handle given to implementations (spec §5).

A component declares what it reads in ``requires()``. The builder turns each declaration into
a lazy loader; the implementation can reach only declared inputs, and only files it actually
opens end up in the artifact's ``inputs``. Lineage is complete by construction.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import NamedTuple

import polars as pl

from .kinds import Kind
from .meta import FileRef

__all__ = [
    "Bars",
    "External",
    "InputDecl",
    "InputNotDeclared",
    "Inputs",
    "Loaded",
    "Ticks",
    "Upstream",
]


class InputNotDeclared(KeyError):
    """An implementation asked for an input its config didn't declare in ``requires()``."""


@dataclass(frozen=True)
class InputDecl:
    """Base class. ``role`` names the input in ``input_keys`` and in ``Inputs``."""

    @property
    def role(self) -> str:  # pragma: no cover - abstract
        raise NotImplementedError

    @property
    def is_data(self) -> bool:
        """Data inputs (lake, external) contribute a data id to the artifact key, not a key."""
        return True


@dataclass(frozen=True)
class Bars(InputDecl):
    interval: str
    columns: tuple[str, ...]
    symbol: str | None = None  # None = the artifact's own symbol

    @property
    def role(self) -> str:
        return f"bars_{self.interval}" + (f"_{self.symbol}" if self.symbol else "")


@dataclass(frozen=True)
class Ticks(InputDecl):
    only_when: str | None = None  # documentation: when ticks are actually read

    @property
    def role(self) -> str:
        return "ticks"


@dataclass(frozen=True)
class External(InputDecl):
    source: str

    @property
    def role(self) -> str:
        return f"external_{self.source}"


@dataclass(frozen=True)
class Upstream(InputDecl):
    name: str  # role, e.g. "events"
    kind: Kind

    def __post_init__(self) -> None:
        if not self.kind.is_stage:
            raise ValueError(f"upstream inputs must be stage kinds, not {self.kind}")

    @property
    def role(self) -> str:
        return self.name

    @property
    def is_data(self) -> bool:
        return False


class Loaded(NamedTuple):
    frame: pl.DataFrame
    files: tuple[FileRef, ...]


@dataclass
class Inputs:
    """Lazy, declared-only access to an implementation's inputs."""

    loaders: dict[str, Callable[[], Loaded]]
    _cache: dict[str, pl.DataFrame] = field(default_factory=dict, init=False)
    _files: dict[tuple[str, str], FileRef] = field(default_factory=dict, init=False)

    def get(self, role: str) -> pl.DataFrame:
        if role not in self.loaders:
            raise InputNotDeclared(f"input {role!r} not declared; declared: {sorted(self.loaders)}")
        if role not in self._cache:
            loaded = self.loaders[role]()
            self._cache[role] = loaded.frame
            for ref in loaded.files:
                self._files[(ref.root, ref.path)] = ref
        return self._cache[role]

    def bars(self, interval: str, symbol: str | None = None) -> pl.DataFrame:
        return self.get(Bars(interval, (), symbol).role)

    def upstream(self, role: str) -> pl.DataFrame:
        return self.get(role)

    def __contains__(self, role: object) -> bool:
        return role in self.loaders

    @property
    def declared(self) -> tuple[str, ...]:
        return tuple(sorted(self.loaders))

    def files_read(self) -> tuple[FileRef, ...]:
        return tuple(self._files[k] for k in sorted(self._files))

    def add_files(self, refs: Iterable[FileRef]) -> None:
        """For components that open extra files through a declared input (lazy ticks)."""
        for ref in refs:
            self._files[(ref.root, ref.path)] = ref
