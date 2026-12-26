"""
core/contract/registry.py -- the registry object: query interface over the contract.
"""

from __future__ import annotations

import math
from typing import Any

from .models import DatasetSpec, FieldSpec, ProviderRef, ReasonCode


class ContractRegistry:
    """Registry of field definitions, dataset contracts and missing reason codes."""

    def __init__(
        self,
        fields: dict[str, FieldSpec],
        datasets: dict[str, DatasetSpec],
        reasons: dict[str, ReasonCode],
    ) -> None:
        self.fields = fields
        self.datasets = datasets
        self.reasons = reasons

    def dataset(self, dataset_id: str) -> DatasetSpec:
        if dataset_id not in self.datasets:
            raise KeyError(f"unknown dataset: {dataset_id}")
        return self.datasets[dataset_id]

    def provider_chain(
        self, dataset_id: str, field_name: str, market: str
    ) -> tuple[ProviderRef, ...]:
        spec = self.dataset(dataset_id).field(field_name)
        if spec is None:
            raise KeyError(f"unknown field: {dataset_id}.{field_name}")
        return spec.provider_chain(market)

    def adapters_for(self, dataset_id: str, market: str) -> set[str]:
        ds = self.dataset(dataset_id)
        out: set[str] = set()
        for f in ds.fields:
            out.update(p.adapter for p in f.provider_chain(market))
        return out

    def all_adapters(self) -> set[str]:
        out: set[str] = set()
        for ds in self.datasets.values():
            for f in ds.fields:
                out |= f.all_adapters()
        return out

    def validate_row(self, dataset_id: str, row: dict[str, Any]) -> list[str]:
        """
        Validate one canonical record. Returns a list of problems (empty = valid).

        Rules:
          1. primary key columns are present
          2. numeric columns convert and stay within a sane range
          3. NaN is rejected -- a missing value must be NULL plus a reason row
        """
        ds = self.dataset(dataset_id)
        problems: list[str] = []

        for key in ds.primary_key:
            if key not in row or row[key] in (None, ""):
                problems.append(f"missing primary key column: {key}")

        for f in ds.fields:
            if f.name not in row:
                continue
            value = row[f.name]
            if value is None:
                continue
            if f.type not in ("float", "int", "percent"):
                continue
            try:
                num = float(value)
            except (TypeError, ValueError):
                problems.append(f"{f.name}: not a number: {value!r}")
                continue
            if math.isnan(num):
                problems.append(f"{f.name}: NaN must be stored as NULL plus a missing_reason row")
            if f.name in (
                "roe_weighted",
                "roe_deducted_weighted",
                "roe_ttm",
                "roa_weighted",
            ) and not (-1000 <= num <= 1000):
                problems.append(f"{f.name}: value out of range: {num}")
            if f.name in ("gross_margin", "net_margin", "debt_asset_ratio") and not (
                -50 <= num <= 200
            ):
                problems.append(f"{f.name}: value out of range: {num}")

        return problems
