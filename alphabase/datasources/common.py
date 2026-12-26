"""
datasources/common.py -- shared helpers for the data source functions.

Symbol handling, column normalisation and reporting-period arithmetic live
here so that every source function speaks the same language.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import pandas as pd

LOG = logging.getLogger("alphabase.data")


# ----------------------------------------------------------------------
# Utility functions
# ----------------------------------------------------------------------
def chunks(items: Sequence[str], size: int) -> list[list[str]]:
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def to_secid(code: str, exchange: str = "") -> str:
    """Convert a 6-digit stock code into an East Money secid (1. = Shanghai, 0. = Shenzhen/Beijing exchange)."""
    code = str(code).strip().zfill(6)
    if "上海" in str(exchange) or code.startswith(("6", "9")):
        return f"1.{code}"
    return f"0.{code}"


def to_market_code(code: str, exchange: str = "") -> str:
    """Build a market code such as 600519.SH / 000001.SZ."""
    code = str(code).strip().zfill(6)
    if "上海" in str(exchange) or code.startswith(("6", "9")):
        return f"{code}.SH"
    if "深圳" in str(exchange):
        return f"{code}.SZ"
    return f"{code}.SZ"


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text in ("", "-", "--", "None", "nan"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    """Get a column; when the endpoint did not return the field, return an equally long empty column so that merging tables does not fail on mismatched lengths."""
    if name in df.columns:
        return df[name]
    return pd.Series([None] * len(df), index=df.index, dtype="object")


def _codes(series: pd.Series) -> pd.Series:
    """Normalize a security code column into 6-character strings; missing values are left empty so that no dirty code such as 'None' is produced."""
    return series.map(lambda v: str(v).strip().zfill(6) if v is not None and str(v).strip() else "")


def latest_report_period(now: datetime | None = None) -> str:
    """The reporting period most likely already disclosed as of now (YYYYMMDD)."""
    now = now or datetime.now()
    year, month = now.year, now.month
    if month >= 11:
        return f"{year}0930"
    if month >= 8:
        return f"{year}0630"
    if month >= 5:
        return f"{year}0331"
    return f"{year - 1}1231"


def previous_report_period(period: str) -> str:
    """The previous reporting period (used to fill in stocks with incomplete disclosure)."""
    year, month_day = int(period[:4]), period[4:]
    if month_day == "0331":
        return f"{year - 1}1231"
    if month_day == "0630":
        return f"{year}0331"
    if month_day == "0930":
        return f"{year}0630"
    return f"{year - 1}0930"


def fiscal_year_period(period: str) -> str:
    """The most recent annual report period before `period`."""
    year, month_day = int(period[:4]), period[4:]
    if month_day == "1231":
        return f"{year - 1}1231"
    return f"{year - 1}1231"


def same_period_last_year(period: str) -> str:
    return f"{int(period[:4]) - 1}{period[4:]}"
