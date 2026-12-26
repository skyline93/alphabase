"""
core/contract/parser.py -- parses the TOML contract files into the model.
"""

from __future__ import annotations

from typing import Any

from .models import ContractError, DatasetSpec, FieldSpec, ProviderRef


def parse_fields(raw: dict[str, Any]) -> dict[str, FieldSpec]:
    specs: dict[str, FieldSpec] = {}
    for item in raw.get("field", []):
        name = item["name"]
        if name in specs:
            raise ContractError(f"duplicate field definition: {name}")
        specs[name] = FieldSpec(
            name=name,
            cn=item.get("cn", name),
            type=item.get("type", "str"),
            unit=item.get("unit", "none"),
            caliber=item.get("caliber", ""),
            category=item.get("category", "misc"),
            applicable_markets=tuple(item.get("applicable_markets", ["CN"])),
        )
    return specs


def parse_providers(raw: dict[str, Any]) -> dict[str, tuple[ProviderRef, ...]]:
    out: dict[str, tuple[ProviderRef, ...]] = {}
    for market, refs in (raw or {}).items():
        out[market] = tuple(
            ProviderRef(
                adapter=r["adapter"],
                source_field=r.get("source_field", ""),
                tier=int(r.get("tier", 1)),
            )
            for r in refs
        )
    return out


def parse_datasets(
    raw: dict[str, Any], global_fields: dict[str, FieldSpec], source: str
) -> list[DatasetSpec]:
    specs: list[DatasetSpec] = []
    for item in raw.get("dataset", []):
        fields: list[FieldSpec] = []
        for fitem in item.get("field", []):
            name = fitem["name"]
            base = global_fields.get(name)
            if base is None:
                raise ContractError(
                    f"{source}: dataset {item['id']} references field '{name}' "
                    f"which is not defined in fields.toml"
                )
            fields.append(
                FieldSpec(
                    name=name,
                    cn=base.cn,
                    type=base.type,
                    unit=base.unit,
                    caliber=fitem.get("caliber", base.caliber),
                    category=base.category,
                    applicable_markets=tuple(
                        fitem.get("applicable_markets", base.applicable_markets)
                    ),
                    providers=parse_providers(fitem.get("providers", {})),
                )
            )
        specs.append(
            DatasetSpec(
                id=item["id"],
                version=item.get("version", "0.0.0"),
                description=item.get("description", ""),
                grain=tuple(item.get("grain", [])),
                primary_key=tuple(item.get("primary_key", [])),
                market_scope=tuple(item.get("market_scope", [])),
                planned_markets=tuple(item.get("planned_markets", [])),
                refresh=item.get("refresh", "daily"),
                restatable=bool(item.get("restatable", False)),
                requires_as_of=bool(item.get("requires_as_of", False)),
                notes=item.get("notes", ""),
                fields=tuple(fields),
                source_file=source,
            )
        )
    return specs
