"""
datasources/market.py -- market data sources: quotes, valuation, per-stock valuation.

These are the highest-volume sources. Prefer the market-wide endpoints: they
cover every listed company in a handful of requests instead of one request
per company.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import pandas as pd

from alphabase.core.http import AkshareClient, DataUnavailable

from .common import _codes, _col, chunks, to_secid

LOG = logging.getLogger("alphabase.data")

DATACENTER_HOST = "datacenter-web.eastmoney.com"
PUSH2_HOST = "push2.eastmoney.com"

VALUATION_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
PUSH2_QUOTE_URL = "https://push2.eastmoney.com/api/qt/ulist.np/get"

# Number of securities per quote request: 100 keeps the URL around 1.2 KB
QUOTE_BATCH_SIZE = 100
# Upper bound on the pages of the market-wide valuation table
VALUATION_MAX_PAGES = 30


# ----------------------------------------------------------------------
# 2. Whole-market daily valuation (PE(TTM) / PE(static) / PB / market cap / close)
# ----------------------------------------------------------------------
def _valuation_validator(payload: dict) -> bool:
    result = payload.get("result") if isinstance(payload, dict) else None
    data = result.get("data") if isinstance(result, dict) else None
    return isinstance(data, list) and len(data) > 0


def fetch_valuation_market(client: AkshareClient, *, ttl: float = 6 * 3600) -> pd.DataFrame:
    """
    The East Money "valuation analysis" whole-market daily table: a single query returns
    PE(TTM), PE(static), PB, total market cap and close price for every stock.
    About 12 paginated requests.
    """
    base_params = {
        "sortColumns": "TRADE_DATE",
        "sortTypes": "-1",
        "pageSize": "500",
        "pageNumber": "1",
        "reportName": "RPT_VALUEANALYSIS_DET",
        "columns": "ALL",
        "quoteColumns": "",
        "source": "WEB",
        "client": "WEB",
    }

    def _page(page: int) -> dict:
        params = dict(base_params, pageNumber=str(page))
        return client.get_json(
            VALUATION_URL,
            params,
            ttl=ttl,
            validator=_valuation_validator,
            label=f"Whole-market valuation table page {page}",
            host=DATACENTER_HOST,
        )

    first = _page(1)
    result = first.get("result") or {}
    rows = list(result.get("data") or [])
    if not rows:
        raise DataUnavailable("The whole-market valuation table has no data")
    max_date = str(rows[0].get("TRADE_DATE"))

    total_pages = int(result.get("pages") or 1)
    page = 2
    while page <= min(total_pages, VALUATION_MAX_PAGES):
        payload = _page(page)
        page_rows = (payload.get("result") or {}).get("data") or []
        if not page_rows:
            break
        if all(str(r.get("TRADE_DATE")) != max_date for r in page_rows):
            break  # already reached the previous trading day, stop
        rows.extend(r for r in page_rows if str(r.get("TRADE_DATE")) == max_date)
        page += 1

    df = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "代码": _codes(_col(df, "SECURITY_CODE")),
            "估值日期": _col(df, "TRADE_DATE"),
            "收盘价": _col(df, "CLOSE_PRICE"),
            "涨跌幅": _col(df, "CHANGE_RATE"),
            "总市值": _col(df, "TOTAL_MARKET_CAP"),
            "流通市值": _col(df, "NOTLIMITED_MARKETCAP_A"),
            "市盈率(TTM)": _col(df, "PE_TTM"),
            "市盈率(静)": _col(df, "PE_LAR"),
            "市净率": _col(df, "PB_MRQ"),
        }
    )
    for col in ("收盘价", "涨跌幅", "总市值", "流通市值", "市盈率(TTM)", "市盈率(静)", "市净率"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.drop_duplicates(subset=["代码"], keep="first")
    LOG.info("Whole-market valuation table: %d rows (trading day %s)", len(out), max_date)
    return out


# ----------------------------------------------------------------------
# 3. Real-time quotes (last price / change / dynamic PE)
# ----------------------------------------------------------------------
def _ulist_validator(payload: dict) -> bool:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return False
    diff = data.get("diff")
    return bool(diff)


def fetch_quotes(
    client: AkshareClient,
    codes: Sequence[str],
    exchanges: dict[str, str] | None = None,
    *,
    ttl: float = 300,
) -> pd.DataFrame:
    """
    East Money push2 batched quotes: 300 stocks are queried in 3 batches, 3 requests in total,
    replacing the 50+ pages of whole-market paging in stock_zh_a_spot_em().
    """
    exchanges = exchanges or {}
    secids = [to_secid(c, exchanges.get(c, "")) for c in codes]
    rows: list[dict] = []
    batches = chunks(secids, QUOTE_BATCH_SIZE)
    for idx, batch in enumerate(batches, 1):
        params = {
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": "2",
            "invt": "2",
            "fields": "f2,f3,f9,f12,f13,f14,f20,f21,f23",
            "secids": ",".join(batch),
            "pn": "1",
            "pz": str(QUOTE_BATCH_SIZE),
            "np": "1",
            "po": "1",
        }
        payload = client.get_json(
            PUSH2_QUOTE_URL,
            params,
            ttl=ttl,
            validator=_ulist_validator,
            label=f"push2 real-time quotes batch {idx}/{len(batches)}",
            host=PUSH2_HOST,
        )
        diff = (payload.get("data") or {}).get("diff")
        if isinstance(diff, dict):
            diff = [diff]
        rows.extend(diff or [])

    if not rows:
        raise DataUnavailable("The push2 batched quotes returned no data")
    df = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "代码": _codes(_col(df, "f12")),
            "股票名称_行情": _col(df, "f14"),
            "最新价": _col(df, "f2"),
            "涨跌幅": _col(df, "f3"),
            "市盈动": _col(df, "f9"),
            "总市值_行情": _col(df, "f20"),
            "流通市值": _col(df, "f21"),
            "市净率_行情": _col(df, "f23"),
        }
    )
    for col in ("最新价", "涨跌幅", "市盈动", "总市值_行情", "流通市值", "市净率_行情"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.drop_duplicates(subset=["代码"], keep="first")
    LOG.info("push2 batched quotes: %d rows (%d batches)", len(out), len(batches))
    return out
