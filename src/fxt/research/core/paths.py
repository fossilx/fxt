"""Research path builder (component contract spec §4.2, §6.3).

```
<root>/<kind>/key=<artifact_key>/source=…/market=…/symbol=…/year=…/SYMBOL-YYYY.parquet
<root>/<kind>/key=<artifact_key>/source=…/market=…/symbol=…/SYMBOL.parquet       (not by year)
<root>/<kind>/_cache/<name>/key=<cache_key>/source=…/market=…/symbol=…/…
```

Hive-style folder names, so DuckDB reads ``key``, ``symbol``, ``year`` … from the path.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .hashing import is_hash
from .kinds import Kind
from .meta import DatasetKey

__all__ = ["Research"]


@dataclass(frozen=True)
class Research:
    root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root))

    def kind_dir(self, kind: Kind) -> Path:
        if not kind.is_stage:
            raise ValueError(f"{kind} isn't a stage kind; it has no research folder")
        return self.root / kind.value

    def key_dir(self, kind: Kind, key: str) -> Path:
        _check_key(key)
        return self.kind_dir(kind) / f"key={key}"

    def dataset_dir(self, kind: Kind, key: str, ds: DatasetKey) -> Path:
        return (self.key_dir(kind, key) / f"source={ds.source}" / f"market={ds.market}"
                / f"symbol={ds.symbol}")

    def file_path(self, kind: Kind, key: str, ds: DatasetKey, year: int | None) -> Path:
        base = self.dataset_dir(kind, key, ds)
        if year is None:
            return base / f"{ds.symbol}.parquet"
        return base / f"year={year}" / f"{ds.symbol}-{year}.parquet"

    def cache_dir(self, kind: Kind, name: str, key: str, ds: DatasetKey) -> Path:
        _check_key(key)
        return (self.kind_dir(kind) / "_cache" / name / f"key={key}" / f"source={ds.source}"
                / f"market={ds.market}" / f"symbol={ds.symbol}")

    def files(self, kind: Kind, key: str, ds: DatasetKey | None = None) -> list[Path]:
        """Every parquet file under a key (optionally one dataset), sorted."""
        base = self.dataset_dir(kind, key, ds) if ds else self.key_dir(kind, key)
        return sorted(base.rglob("*.parquet")) if base.exists() else []

    def keys(self, kind: Kind) -> list[str]:
        d = self.kind_dir(kind)
        if not d.exists():
            return []
        return sorted(p.name.removeprefix("key=") for p in d.iterdir()
                      if p.is_dir() and p.name.startswith("key="))

    def relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


def _check_key(key: str) -> None:
    if not is_hash(key):
        raise ValueError(f"not an artifact key: {key!r}")
