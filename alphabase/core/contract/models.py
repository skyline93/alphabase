"""
core/contract/models.py -- the data model of the contract layer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")

VALID_TYPES = {"float", "int", "str", "bool", "date", "percent"}
VALID_UNITS = {
    "CNY",
    "CNY_PER_SHARE",
    "percent",
    "ratio",
    "count",
    "days",
    "score",
    "none",
}


class ContractError(ValueError):
    """The contract itself is invalid. Raised at load time, never at run time."""


@dataclass(frozen=True)
class ProviderRef:
    """One candidate source for a field."""

    adapter: str
    source_field: str
    tier: int

    @property
    def key(self) -> str:
        return f"{self.adapter}::{self.source_field}"


@dataclass(frozen=True)
class FieldSpec:
    """Full definition of a contract field."""

    name: str
    cn: str
    type: str
    unit: str
    caliber: str
    category: str
    applicable_markets: tuple[str, ...]
    providers: dict[str, tuple[ProviderRef, ...]] = field(default_factory=dict)

    def provider_chain(self, market: str) -> tuple[ProviderRef, ...]:
        """Return the fallback chain for a market, ordered by tier."""
        return tuple(sorted(self.providers.get(market, ()), key=lambda p: p.tier))

    def all_adapters(self) -> set[str]:
        out: set[str] = set()
        for chain in self.providers.values():
            out.update(p.adapter for p in chain)
        return out


@dataclass(frozen=True)
class DatasetSpec:
    """A dataset contract."""

    id: str
    version: str
    description: str
    grain: tuple[str, ...]
    primary_key: tuple[str, ...]
    market_scope: tuple[str, ...]
    refresh: str
    restatable: bool
    requires_as_of: bool
    notes: str
    fields: tuple[FieldSpec, ...]
    source_file: str = ""
    planned_markets: tuple[str, ...] = ()

    def field(self, name: str) -> FieldSpec | None:
        for f in self.fields:
            if f.name == name:
                return f
        return None

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)

    @property
    def known_markets(self) -> tuple[str, ...]:
        """Supported markets plus markets declared as planned."""
        return tuple(dict.fromkeys(self.market_scope + self.planned_markets))


@dataclass(frozen=True)
class ReasonCode:
    code: str
    label: str
    description: str
    counts_as_gap: bool
    alert: bool
    expected_ratio: float
