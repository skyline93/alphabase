"""
tests/test_report.py -- offline tests for the fact-table assembly.

The merge has to survive partial data: a source that failed, a field that is
missing for some companies, a market cap that is only available from one of
the two sources. Every case here ends in a table, never in an exception.

No network access. Run with:  python -m pytest tests/ -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alphabase.core.report import FINAL_COLUMNS, merge_data


def _cons() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "代码": ["600519", "000001", "300750"],
            "股票名称": ["A", "B", "C"],
            "交易所": ["上海", "深圳", "深圳"],
            "持仓占比(%)": [5.1, 3.2, 2.8],
        }
    )


def _quotes() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "代码": ["600519", "000001"],
            "股票名称_行情": ["A", "B"],
            "最新价": [1500.0, 12.3],
            "涨跌幅": [1.1, -0.5],
            "市盈动": [20.1, 5.2],
            "总市值_行情": [1.9e12, 2.4e11],
            "流通市值": [1.9e12, 2.4e11],
            "市净率_行情": [8.1, 0.5],
        }
    )


def _valuation() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "代码": ["600519", "000001", "300750"],
            "估值日期": ["2026-12-25"] * 3,
            "收盘价": [1498.0, 12.2, 300.0],
            "涨跌幅": [0.9, -0.4, 0.2],
            "总市值": [1.89e12, 2.3e11, 1.26e12],
            "流通市值": [1.89e12, 2.3e11, 1.0e12],
            "市盈率(TTM)": [19.8, 5.0, 22.1],
            "市盈率(静)": [21.0, 5.4, 25.0],
            "市净率": [8.0, 0.49, 4.2],
        }
    )


def _yjbb() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "代码": ["600519", "000001", "300750"],
            "净利润-净利润": [1.0e11, 4.5e10, 4.0e10],
            "净利润-同比增长": [12.5, -3.2, 20.1],
            "净资产收益率": [30.2, 11.5, 22.0],
            "所处行业": ["白酒", "股份制银行", "电池"],
            "最新公告日期": ["2026-10-25", "2026-10-28", "2026-10-30"],
            "报告期": ["20260930"] * 3,
        }
    )


def test_merge_produces_the_contract_columns():
    df = merge_data(_cons(), _quotes(), _valuation(), _yjbb())
    assert list(df.columns) == FINAL_COLUMNS
    assert len(df) == 3


def test_merge_prefers_the_quote_source():
    df = merge_data(_cons(), _quotes(), _valuation(), _yjbb())
    row = df[df["代码"] == "600519"].iloc[0]
    assert row["最新股价"] == 1500.0
    assert row["市盈动"] == 20.1
    assert row["总市值"] == 1.9e12


def test_merge_takes_financials_from_the_earnings_report():
    df = merge_data(_cons(), _quotes(), _valuation(), _yjbb())
    row = df[df["代码"] == "600519"].iloc[0]
    assert row["市盈率(TTM)"] == 19.8
    assert row["ROE(%)"] == 30.2
    assert row["归母同比(%)"] == 12.5
    assert row["所属行业"] == "白酒"
    assert row["A股市场代码"] == "600519.SH"


def test_merge_sorts_by_weight():
    df = merge_data(_cons(), _quotes(), _valuation(), _yjbb())
    assert list(df["持仓占比(%)"]) == [5.1, 3.2, 2.8]


def test_merge_falls_back_to_the_valuation_table():
    df = merge_data(_cons(), pd.DataFrame(), _valuation(), _yjbb())
    row = df[df["代码"] == "600519"].iloc[0]
    assert row["最新股价"] == 1498.0
    assert row["总市值"] == 1.89e12


def test_merge_survives_every_source_failing():
    df = merge_data(_cons(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert len(df) == 3
    assert list(df.columns) == FINAL_COLUMNS
    assert df["市盈率(TTM)"].isna().all()


def test_merge_handles_partial_coverage():
    partial = _valuation()[_valuation()["代码"] != "300750"]
    df = merge_data(_cons(), _quotes(), partial, _yjbb())
    missing = df[df["代码"] == "300750"].iloc[0]["市盈率(TTM)"]
    assert pd.isna(missing)
