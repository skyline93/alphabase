"""
datasources/financial.py -- financial statement sources.

The earnings-report table (yjbb) covers the whole market per reporting period,
which is the cheapest way to build a broad financial layer.
"""

from __future__ import annotations

import logging

import akshare as ak
import pandas as pd

from alphabase.core.http import AkshareClient, DataUnavailable

LOG = logging.getLogger("alphabase.data")

DATACENTER_HOST = "datacenter-web.eastmoney.com"


# ----------------------------------------------------------------------
# 4. Earnings reports (ROE / net profit attributable to parent YoY / industry / latest announcement date)
# ----------------------------------------------------------------------
def fetch_yjbb(client: AkshareClient, period: str, *, ttl: float = 24 * 3600) -> pd.DataFrame:
    """
    The East Money earnings report (a single query for the whole market), fields:
    股票代码 / 净利润-净利润 / 净利润-同比增长 / 净资产收益率 / 所处行业 / 最新公告日期
    """
    df = client.call_dataframe(
        ak.stock_yjbb_em,
        date=period,
        ttl=ttl,
        label=f"Earnings report {period}",
        host=DATACENTER_HOST,
    )
    if df is None or df.empty:
        raise DataUnavailable(f"The earnings report {period} is empty")
    df = df.copy()
    df["代码"] = df["股票代码"].astype(str).str.zfill(6)
    for col in ("净利润-净利润", "净利润-同比增长", "净资产收益率"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    keep = [
        "代码",
        "净利润-净利润",
        "净利润-同比增长",
        "净资产收益率",
        "所处行业",
        "最新公告日期",
    ]
    keep = [c for c in keep if c in df.columns]
    df = df[keep].drop_duplicates(subset=["代码"], keep="first")
    df["报告期"] = period
    LOG.info("Earnings report %s: %d rows", period, len(df))
    return df
