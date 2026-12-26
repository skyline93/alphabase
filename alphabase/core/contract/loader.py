"""
core/contract/loader.py -- loads and validates the contract from disk.

Layout of the contract directory::

    contracts/
      fields/<category>.toml   global field registry, one file per category
      <dataset>.toml           dataset contracts
      missing.toml             missing-value reason codes
      _review.toml             open caliber questions (not loaded into the registry)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:  # Python 3.11+ ships TOML support in the standard library
    import tomllib
except ModuleNotFoundError as exc:  # pragma: no cover
    raise RuntimeError("Python 3.11+ is required (stdlib tomllib)") from exc

from .models import ContractError, DatasetSpec, ReasonCode
from .parser import parse_datasets, parse_fields
from .registry import ContractRegistry
from .validation import validate

RESERVED_FILES = {"missing.toml"}


def _read(path: Path) -> dict[str, Any]:
    with path.open("rb") as fp:
        return tomllib.load(fp)


def _field_files(root: Path) -> list[Path]:
    """The global field registry lives in contracts/fields/, one file per category."""
    fields_dir = root / "fields"
    if fields_dir.is_dir():
        return sorted(fields_dir.glob("*.toml"))
    legacy = root / "fields.toml"
    return [legacy] if legacy.exists() else []


def load_contracts(contract_dir: str | Path = "contracts") -> ContractRegistry:
    """Load and validate the contract. Raises ContractError on any problem."""
    root = Path(contract_dir)
    if not root.exists():
        raise ContractError(f"contract directory not found: {root}")

    global_fields: dict[str, Any] = {}
    for path in _field_files(root):
        global_fields.update(parse_fields(_read(path)))

    datasets: dict[str, DatasetSpec] = {}
    for path in sorted(root.glob("*.toml")):
        if path.name in RESERVED_FILES or path.name.startswith("_"):
            continue
        for spec in parse_datasets(_read(path), global_fields, path.name):
            if spec.id in datasets:
                raise ContractError(f"duplicate dataset definition: {spec.id}")
            datasets[spec.id] = spec

    reasons_raw = _read(root / "missing.toml") if (root / "missing.toml").exists() else {}
    reasons = {
        item["code"]: ReasonCode(
            code=item["code"],
            label=item.get("label", item["code"]),
            description=item.get("description", ""),
            counts_as_gap=bool(item.get("counts_as_gap", True)),
            alert=bool(item.get("alert", False)),
            expected_ratio=float(item.get("expected_ratio", 0.0)),
        )
        for item in reasons_raw.get("reason", [])
    }

    registry = ContractRegistry(global_fields, datasets, reasons)
    validate(registry)
    return registry
