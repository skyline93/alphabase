"""core/contract/__main__.py -- print a summary of the loaded contract."""

from __future__ import annotations

from .loader import load_contracts


def main() -> int:
    reg = load_contracts()
    print(f"fields={len(reg.fields)} datasets={len(reg.datasets)} reasons={len(reg.reasons)}")
    for ds in reg.datasets.values():
        chains = sum(len(f.provider_chain(m)) for f in ds.fields for m in ds.market_scope)
        print(
            f"  {ds.id:32s} v{ds.version:8s} fields={len(ds.fields):3d} "
            f"chains={chains:3d}  [{ds.source_file}]"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
