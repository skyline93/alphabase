"""
tests/test_contract.py -- offline tests for the contract layer.

Two directions:
  positive -- the contract loads, is self-consistent, and answers queries
  negative -- deliberately broken contracts MUST be rejected. This is where the
             contract earns its keep: a mistake in the contract has to surface
             at load time, not months later when the data turns out to be
             measured the wrong way.

No network access. Run with:  python -m pytest tests/ -q
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alphabase.core.contract import ContractError, load_contracts

CONTRACT_DIR = ROOT / "contracts"

# Fields that must never appear in the contract: they either require manual
# entry, or they have to be computed from other stored facts.
NOT_STORED = {
    "store_count",
    "capacity_utilization",
    "customer_concentration",
    "catalyst_event",
    "audit_opinion",
    "auditor_change_count",
    "related_party_txn_amount",
    "penalty_amount",
    "penalty_count",
    "net_cash",
    "interest_bearing_debt",
    "minority_interest",
    "dividend_ratio",
    "dividend_years_streak",
    "dividend_years_count",
    "industry_cr3",
    "company_market_share",
    "lifecycle_stage",
    "forecast_eps_yoy",
    "institution_holding_ratio",
    "pe_ttm_percentile_5y",
    "pb_percentile_5y",
}


# ---------------------------------------------------------------------------
# positive
# ---------------------------------------------------------------------------
def test_loads():
    reg = load_contracts(CONTRACT_DIR)
    assert len(reg.fields) > 100, "unexpectedly few fields"
    assert len(reg.datasets) >= 12, "unexpectedly few datasets"
    assert len(reg.reasons) >= 5, "unexpectedly few reason codes"


def test_every_field_has_caliber():
    reg = load_contracts(CONTRACT_DIR)
    for name, f in reg.fields.items():
        assert f.caliber.strip(), f"field {name} has no caliber"


def test_every_field_has_a_provider_in_supported_markets():
    """Every field of every supported market must have at least one source."""
    reg = load_contracts(CONTRACT_DIR)
    for ds in reg.datasets.values():
        for f in ds.fields:
            for market in ds.market_scope:
                assert f.provider_chain(market), f"{ds.id}/{f.name} has no provider for {market}"


def test_provider_chain_ordered_by_tier():
    reg = load_contracts(CONTRACT_DIR)
    for ds in reg.datasets.values():
        for f in ds.fields:
            for market in ds.known_markets:
                tiers = [p.tier for p in f.provider_chain(market)]
                assert tiers == sorted(tiers), f"{ds.id}/{f.name}/{market}: tiers are not ascending"


def test_providers_only_reference_known_markets():
    reg = load_contracts(CONTRACT_DIR)
    for ds in reg.datasets.values():
        for f in ds.fields:
            for market in f.providers:
                assert market in ds.known_markets, f"{ds.id}/{f.name}: unknown market {market}"


def test_planned_markets_are_declared():
    """A market declared as planned may have no adapter yet."""
    reg = load_contracts(CONTRACT_DIR)
    planned = {m for ds in reg.datasets.values() for m in ds.planned_markets}
    assert planned, "expected at least one planned market to be declared"


def test_contract_holds_only_stored_facts():
    """The store holds source-observed facts only -- no manual, no derived."""
    reg = load_contracts(CONTRACT_DIR)
    assert not (NOT_STORED & set(reg.fields)), "contract contains fields that are not stored facts"


def test_validate_row_catches_problems():
    reg = load_contracts(CONTRACT_DIR)
    dataset = "financial.quarterly"
    good = {
        "market": "CN",
        "symbol": "CN:SH600519",
        "report_period": "20250930",
        "revenue": 1.0e11,
        "roe_weighted": 30.2,
        "gross_margin": 88.0,
    }
    assert reg.validate_row(dataset, good) == []

    bad = dict(good, symbol=None)
    assert any("symbol" in p for p in reg.validate_row(dataset, bad))

    bad = dict(good, revenue="not a number")
    assert any("revenue" in p for p in reg.validate_row(dataset, bad))

    bad = dict(good, roe_weighted=float("nan"))
    assert any("NaN" in p for p in reg.validate_row(dataset, bad))

    bad = dict(good, roe_weighted=99999)
    assert any("out of range" in p for p in reg.validate_row(dataset, bad))


def test_missing_reason_registry():
    reg = load_contracts(CONTRACT_DIR)
    assert "NOT_APPLICABLE" in reg.reasons
    assert reg.reasons["NOT_APPLICABLE"].counts_as_gap is False
    assert reg.reasons["SOURCE_UNAVAILABLE"].counts_as_gap is True
    assert reg.reasons["SOURCE_UNAVAILABLE"].alert is True


# ---------------------------------------------------------------------------
# negative: break the contract, the validator must complain
# ---------------------------------------------------------------------------
def _mutated(tmp: Path, filename: str, old: str, new: str) -> Path:
    """Copy the contract directory and change one thing in it."""
    dst = tmp / "contracts"
    shutil.copytree(CONTRACT_DIR, dst)
    path = dst / filename
    text = path.read_text(encoding="utf-8")
    assert old in text, f"anchor not found for the negative case: {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return dst


def _expect_error(mutator, why: str):
    with tempfile.TemporaryDirectory() as tmpdir:
        dst = mutator(Path(tmpdir))
        try:
            load_contracts(dst)
        except ContractError:
            return
        raise AssertionError(f"validator did not reject: {why}")


def test_reject_missing_caliber():
    # Locate the caliber text in the file that actually holds the field, so the
    # test survives rewording and re-categorisation.
    reg = load_contracts(CONTRACT_DIR)
    sample = next(f for f in reg.fields.values() if f.caliber)
    anchor = f'caliber = "{sample.caliber}"'
    holder = next(
        str(p.relative_to(CONTRACT_DIR))
        for p in sorted((CONTRACT_DIR / "fields").glob("*.toml"))
        if anchor in p.read_text(encoding="utf-8")
    )
    _expect_error(
        lambda tmp: _mutated(tmp, holder, anchor, 'caliber = ""'),
        "field without caliber",
    )


def test_reject_unknown_field_reference():
    _expect_error(
        lambda tmp: _mutated(
            tmp, "financial.toml", 'name = "revenue"', 'name = "revenue_not_exist"'
        ),
        "dataset references an undefined field",
    )


def test_reject_provider_without_source_field():
    _expect_error(
        lambda tmp: _mutated(
            tmp,
            "financial.toml",
            '{ adapter = "cn.em_yjbb", source_field = "营业总收入-营业总收入", tier = 1 }',
            '{ adapter = "cn.em_yjbb", source_field = "", tier = 1 }',
        ),
        "provider without source_field",
    )


def test_reject_duplicate_tier():
    _expect_error(
        lambda tmp: _mutated(
            tmp,
            "financial.toml",
            '{ adapter = "cn.em_lrb", source_field = "PARENT_NETPROFIT", tier = 2 }',
            '{ adapter = "cn.em_lrb", source_field = "PARENT_NETPROFIT", tier = 1 }',
        ),
        "duplicate provider tier",
    )


def test_reject_market_out_of_scope():
    _expect_error(
        lambda tmp: _mutated(
            tmp,
            "quality.toml",
            'applicable_markets = ["CN"]',
            'applicable_markets = ["CN", "JP"]',
        ),
        "field applicable outside the dataset scope",
    )


def test_reject_bad_version():
    _expect_error(
        lambda tmp: _mutated(tmp, "market.toml", 'version = "1.0.0"', 'version = "v1"'),
        "version is not semver",
    )


def test_reject_primary_key_not_in_grain():
    _expect_error(
        lambda tmp: _mutated(
            tmp,
            "market.toml",
            'primary_key = ["market", "symbol", "trade_date"]',
            'primary_key = ["market", "symbol", "not_in_grain"]',
        ),
        "primary key outside grain",
    )


def test_reject_field_without_provider():
    """Removing every provider of a field must be rejected."""
    _expect_error(
        lambda tmp: _mutated(
            tmp,
            "market.toml",
            """  [[dataset.field]]
  name = "turnover_rate"
  providers = { CN = [
    { adapter = "cn.em_quote_batch", source_field = "f8", tier = 1 },
  ] }
""",
            """  [[dataset.field]]
  name = "turnover_rate"
  providers = { CN = [
  ] }
""",
        ),
        "field without a provider in a supported market",
    )


def _run_all() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS  {t.__name__}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {t.__name__}: {exc}")
    print()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
