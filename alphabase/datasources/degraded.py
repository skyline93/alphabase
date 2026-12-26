"""
datasources/degraded.py -- fallback sources.

These are used only when the primary (market-wide) source is unavailable.
They cost one request per company, so they are reserved for the depth layer.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import akshare as ak
import pandas as pd

from alphabase.core.http import AkshareClient, CircuitOpen, DataUnavailable

from .common import _to_float, fiscal_year_period, same_period_last_year
from .financial import fetch_yjbb

LOG = logging.getLogger("alphabase.data")

DATACENTER_HOST = "datacenter-web.eastmoney.com"


# ----------------------------------------------------------------------
# 5. Degradation plan A: per-stock valuation (only used when every batch endpoint fails)
# ----------------------------------------------------------------------
def fetch_valuation_per_stock(
    client: AkshareClient, codes: Sequence[str], *, ttl: float = 24 * 3600
) -> pd.DataFrame:
    """Call stock_value_em per stock; stop immediately when rate limited instead of issuing pointless requests."""
    records: list[dict] = []
    total = len(codes)
    for i, code in enumerate(codes, 1):
        if i % 50 == 0 or i == total:
            LOG.info("  Per-stock valuation progress %d/%d", i, total)
        try:
            df = client.call_dataframe(
                ak.stock_value_em,
                symbol=code,
                ttl=ttl,
                label=f"Valuation analysis {code}",
                host=DATACENTER_HOST,
            )
        except (CircuitOpen, DataUnavailable) as exc:
            LOG.error("Per-stock valuation aborted at stock %d (%s): %s", i, code, exc)
            break
        if df is None or df.empty:
            continue
        row = df.iloc[-1]
        records.append(
            {
                "代码": code,
                "市盈率(TTM)": _to_float(row.get("PE(TTM)")),
                "市盈率(静)": _to_float(row.get("PE(静)")),
                "市净率": _to_float(row.get("市净率")),
                "总市值": _to_float(row.get("总市值")),
                "收盘价": _to_float(row.get("当日收盘价")),
                "估值日期": row.get("数据日期"),
            }
        )
    return pd.DataFrame(records)


# ----------------------------------------------------------------------
# 6. Degradation plan B: derive PE(TTM) / PE(static) from the earnings reports
# ----------------------------------------------------------------------
def derive_pe_from_reports(
    client: AkshareClient,
    codes: Sequence[str],
    market_cap: dict[str, float],
    period: str,
) -> pd.DataFrame:
    """
    When the valuation endpoints are all unavailable, derive the values from the earnings reports:
        TTM net profit = current cumulative net profit + last year's annual net profit - last year's same-period cumulative net profit
        PE(TTM)  = total market cap / TTM net profit
        PE(static)   = total market cap / net profit of the previous fiscal year annual report
    Extra requests: 2 earnings reports (last year's annual report and last year's same period),
    still far fewer than the per-stock requests.
    """
    cur = fetch_yjbb(client, period)
    fy_period = fiscal_year_period(period)
    same_period = same_period_last_year(period)
    fy = fetch_yjbb(client, fy_period)
    last_same = fetch_yjbb(client, same_period)

    def _np_map(df: pd.DataFrame) -> dict[str, float]:
        col = "净利润-净利润"
        if col not in df.columns:
            return {}
        series = pd.to_numeric(df[col], errors="coerce")
        return dict(zip(df["代码"], series, strict=True))

    np_cur, np_fy, np_same = _np_map(cur), _np_map(fy), _np_map(last_same)

    records = []
    for code in codes:
        cap = market_cap.get(code)
        if cap is None or pd.isna(cap) or cap <= 0:
            continue
        c, f, s = np_cur.get(code), np_fy.get(code), np_same.get(code)
        pe_ttm = pe_static = None
        if (
            c is not None
            and f is not None
            and s is not None
            and not pd.isna(c)
            and not pd.isna(f)
            and not pd.isna(s)
        ):
            ttm = c + f - s
            if ttm > 0:
                pe_ttm = cap / ttm
        if f is not None and not pd.isna(f) and f > 0:
            pe_static = cap / f
        if pe_ttm is not None or pe_static is not None:
            records.append(
                {
                    "代码": code,
                    "市盈率(TTM)": pe_ttm,
                    "市盈率(静)": pe_static,
                    "PE来源": "业绩报表推算",
                }
            )
