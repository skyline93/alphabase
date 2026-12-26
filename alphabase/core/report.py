"""
core/report.py -- assembling and exporting a fact table.

The fetch log is the second half of the contract with the user: whatever the
pipeline managed to collect, the report says which source produced it, how
long it took and what is missing.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from alphabase import datasources as ds
from alphabase.core.http import CircuitOpen, DataUnavailable

LOG = logging.getLogger("alphabase.report")

FINAL_COLUMNS = [
    "股票名称",
    "代码",
    "A股市场代码",
    "所属行业",
    "持仓占比(%)",
    "市盈率(TTM)",
    "市盈率(静)",
    "市盈动",
    "市净率",
    "ROE(%)",
    "最新股价",
    "总市值",
    "归母同比(%)",
    "最新财报更新时间",
    "PE来源",
    "数据完整度",
]


# ----------------------------------------------------------------------
# Fetch log
# ----------------------------------------------------------------------
@dataclass
class StepResult:
    name: str
    status: str = "未执行"
    rows: int = 0
    seconds: float = 0.0
    note: str = ""


@dataclass
class FetchReport:
    steps: list[StepResult] = field(default_factory=list)

    def add(
        self, name: str, status: str, rows: int = 0, seconds: float = 0.0, note: str = ""
    ) -> None:
        self.steps.append(StepResult(name, status, rows, seconds, note))
        LOG.info(
            "[%s] %s: %d rows, took %.1fs%s",
            status,
            name,
            rows,
            seconds,
            f"({note})" if note else "",
        )

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "数据源": s.name,
                    "状态": s.status,
                    "记录数": s.rows,
                    "耗时(秒)": round(s.seconds, 1),
                    "备注": s.note,
                }
                for s in self.steps
            ]
        )


def run_step(
    report: FetchReport,
    name: str,
    func: Callable[..., pd.DataFrame],
    *args: Any,
    **kwargs: Any,
) -> pd.DataFrame:
    """Execute one data fetching step; on failure the reason is logged and an empty frame is returned, never raising."""
    started = time.time()
    try:
        df = func(*args, **kwargs)
    except (DataUnavailable, CircuitOpen) as exc:
        report.add(name, "失败", 0, time.time() - started, str(exc))
        LOG.error("Step '%s' failed: %s", name, exc)
        return pd.DataFrame()
    except Exception as exc:  # no exception should ever abort the whole script
        report.add(name, "失败", 0, time.time() - started, f"{type(exc).__name__}: {exc}")
        LOG.exception("Step '%s' raised an unexpected exception", name)
        return pd.DataFrame()
    if df is None:
        df = pd.DataFrame()
    report.add(name, "成功", len(df), time.time() - started)
    return df


# ----------------------------------------------------------------------
# Data merging
# ----------------------------------------------------------------------
def _first_available(df: pd.DataFrame, columns: Sequence[str]) -> pd.Series:
    """Take the first non-empty column in order and combine them into one column (used as a fallback between data sources)."""
    result = pd.Series(index=df.index, dtype="object")
    for col in columns:
        if col not in df.columns:
            continue
        values = df[col]
        fill = result.isna() & values.notna()
        result[fill] = values[fill]
    return result


def merge_data(
    cons: pd.DataFrame, quotes: pd.DataFrame, valuation: pd.DataFrame, yjbb: pd.DataFrame
) -> pd.DataFrame:
    df = cons.copy()
    for part in (quotes, valuation, yjbb):
        if part is not None and not part.empty:
            part = part.drop(columns=[c for c in ("股票名称_行情",) if c in part.columns])
            df = df.merge(part, on="代码", how="left")

    # When both the quotes and the valuation provide market cap / PB / price, prefer the live values from the quote endpoint
    df["最新股价"] = _first_available(df, ["最新价", "收盘价"])
    df["总市值"] = _first_available(df, ["总市值_行情", "总市值"])
    df["市净率"] = _first_available(df, ["市净率_行情", "市净率"])
    df["流通市值"] = _first_available(df, ["流通市值"])
    df["涨跌幅"] = _first_available(df, ["涨跌幅"])

    # Industry, ROE, net profit growth and the announcement date all come from
    # the earnings report; the column keys below are the source's own names.
    df["所属行业"] = _first_available(df, ["所处行业"])
    df["ROE(%)"] = df["净资产收益率"] if "净资产收益率" in df.columns else None
    df["归母同比(%)"] = df["净利润-同比增长"] if "净利润-同比增长" in df.columns else None
    df["最新财报更新时间"] = df["最新公告日期"] if "最新公告日期" in df.columns else None
    df["市盈率(TTM)"] = _first_available(df, ["市盈率(TTM)"])
    df["市盈率(静)"] = _first_available(df, ["市盈率(静)"])
    df["市盈动"] = _first_available(df, ["市盈动"])
    df["PE来源"] = _first_available(df, ["PE来源"])

    df["A股市场代码"] = [
        ds.to_market_code(code, exch)
        for code, exch in zip(df["代码"], df.get("交易所", [""] * len(df)), strict=True)
    ]

    for col in (
        "市盈率(TTM)",
        "市盈率(静)",
        "市盈动",
        "市净率",
        "ROE(%)",
        "最新股价",
        "总市值",
        "归母同比(%)",
        "持仓占比(%)",
    ):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Data completeness: the share of key fields that have a value
    key_cols = ["最新股价", "市盈率(TTM)", "市净率", "ROE(%)", "归母同比(%)"]
    key_cols = [c for c in key_cols if c in df.columns]
    if key_cols:
        filled = df[key_cols].notna().sum(axis=1)
        df["数据完整度"] = (filled / len(key_cols) * 100).round(0).astype("Int64").astype(str) + "%"
    else:
        df["数据完整度"] = "0%"

    for col in FINAL_COLUMNS:
        if col not in df.columns:
            df[col] = None
    out = df[FINAL_COLUMNS]
    if "持仓占比(%)" in out.columns:
        out = out.sort_values("持仓占比(%)", ascending=False, na_position="last")
    return out.reset_index(drop=True)
