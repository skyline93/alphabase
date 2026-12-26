"""
datasources/indices.py -- index constituents and weights.

Constituent weights come from the index provider itself (one file download),
which is both cheaper and more authoritative than reconstructing them from
constituent prices.
"""

from __future__ import annotations

import logging

import akshare as ak
import pandas as pd

from alphabase.core.http import AkshareClient, DataUnavailable

LOG = logging.getLogger("alphabase.data")

CSINDEX_HOST = "oss-ch.csindex.com.cn"


# ----------------------------------------------------------------------
# 1. CSI 300 constituents and weights
# ----------------------------------------------------------------------
def fetch_cons_weights(client: AkshareClient, symbol: str = "000300") -> pd.DataFrame:
    """The constituent weight file from the CSI Index official site; a single request returns all 300 stocks."""
    df = client.call_dataframe(
        ak.index_stock_cons_weight_csindex,
        symbol=symbol,
        ttl=24 * 3600,
        label=f"CSI Index constituent weights {symbol}",
        host=CSINDEX_HOST,
    )
    if df is None or df.empty:
        raise DataUnavailable("The CSI Index constituent weights are empty")
    df = df.rename(
        columns={
            "成分券代码": "代码",
            "成分券名称": "股票名称",
            "交易所": "交易所",
            "权重": "持仓占比(%)",
        }
    )
    df["代码"] = df["代码"].astype(str).str.zfill(6)
    df["持仓占比(%)"] = pd.to_numeric(df["持仓占比(%)"], errors="coerce")
    return df[["代码", "股票名称", "交易所", "持仓占比(%)"]].copy()
