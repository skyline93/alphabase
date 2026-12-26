"""
core/contract/validation.py -- self-consistency checks for the contract.
"""

from __future__ import annotations

from .models import SEMVER_RE, VALID_TYPES, VALID_UNITS, ContractError
from .registry import ContractRegistry


def validate(registry: ContractRegistry) -> None:
    """Self-consistency check. Any problem is raised at load time."""
    problems: list[str] = []

    for name, f in registry.fields.items():
        if f.type not in VALID_TYPES:
            problems.append(
                f"field {name}: invalid type '{f.type}' (allowed: {sorted(VALID_TYPES)})"
            )
        if f.unit not in VALID_UNITS:
            problems.append(
                f"field {name}: invalid unit '{f.unit}' (allowed: {sorted(VALID_UNITS)})"
            )
        if not f.caliber.strip():
            problems.append(f"field {name}: missing caliber definition")
        if not f.applicable_markets:
            problems.append(f"field {name}: applicable_markets is empty")

    for ds in registry.datasets.values():
        if not SEMVER_RE.match(ds.version):
            problems.append(f"dataset {ds.id}: version '{ds.version}' is not semver")
        if not ds.primary_key:
            problems.append(f"dataset {ds.id}: primary_key is empty")
        for key in ds.primary_key:
            if key not in ds.grain:
                problems.append(f"dataset {ds.id}: primary key '{key}' is not part of grain")
        if not ds.market_scope:
            problems.append(f"dataset {ds.id}: market_scope is empty")
        if not ds.fields:
            problems.append(f"dataset {ds.id}: has no fields")

        seen_fields: set[str] = set()
        for f in ds.fields:
            if f.name in seen_fields:
                problems.append(f"dataset {ds.id}: field '{f.name}' defined twice")
            seen_fields.add(f.name)

            if not f.caliber.strip():
                problems.append(f"dataset {ds.id}/{f.name}: missing caliber definition")
                continue

            covered = set(ds.market_scope) | set(ds.planned_markets)
            effective = set(f.applicable_markets) & covered

            for mkt in f.applicable_markets:
                if mkt not in covered:
                    problems.append(
                        f"dataset {ds.id}/{f.name}: market {mkt} is outside "
                        f"market_scope + planned_markets"
                    )

            for mkt in sorted(effective):
                chain = f.provider_chain(mkt)
                if not chain:
                    if mkt in ds.planned_markets:
                        continue  # market not implemented yet
                    problems.append(f"dataset {ds.id}/{f.name}: no provider for market {mkt}")
                    continue
                tiers = [p.tier for p in chain]
                if tiers != sorted(tiers):
                    problems.append(
                        f"dataset {ds.id}/{f.name}: provider tiers are not ascending ({mkt})"
                    )
                if len(set(tiers)) != len(tiers):
                    problems.append(f"dataset {ds.id}/{f.name}: duplicate provider tier ({mkt})")
                for p in chain:
                    if not p.adapter:
                        problems.append(f"dataset {ds.id}/{f.name}: provider without adapter")
                    if not p.source_field:
                        problems.append(
                            f"dataset {ds.id}/{f.name}: provider {p.adapter} without source_field"
                        )

            for mkt in f.providers:
                if mkt not in effective:
                    problems.append(
                        f"dataset {ds.id}/{f.name}: provider declared for market {mkt}, "
                        f"which is not an applicable market {sorted(effective)}"
                    )

    for code, r in registry.reasons.items():
        if not r.description.strip():
            problems.append(f"missing reason code {code}: description is empty")

    if problems:
        raise ContractError("contract validation failed:\n  - " + "\n  - ".join(problems))
