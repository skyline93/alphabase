"""
datasources/__init__.py -- the data source functions.

Each function fetches one kind of data and returns a DataFrame whose columns
are canonical field names. The column mapping from the upstream source is
kept inside these modules, so a change in the upstream shape stays local.
"""

from .common import (
    chunks,
    fiscal_year_period,
    latest_report_period,
    previous_report_period,
    same_period_last_year,
    to_market_code,
    to_secid,
)
from .degraded import derive_pe_from_reports, fetch_valuation_per_stock
from .financial import fetch_yjbb
from .indices import fetch_cons_weights
from .market import fetch_quotes, fetch_valuation_market

__all__ = [
    "chunks",
    "derive_pe_from_reports",
    "fetch_cons_weights",
    "fetch_quotes",
    "fetch_valuation_market",
    "fetch_valuation_per_stock",
    "fetch_yjbb",
    "fiscal_year_period",
    "latest_report_period",
    "previous_report_period",
    "same_period_last_year",
    "to_market_code",
    "to_secid",
]
