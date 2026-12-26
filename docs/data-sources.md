# Static Fact-Layer Data Source Inventory (surveyed from the akshare 1.20.94 source code)

> Purpose: find directly usable data sources for the **static fact layer** of a general-purpose market-data
> foundation, and answer one question: **which data can be fetched once, cached, and used directly afterwards,
> without historical values changing over time.**
>
> Basis: a full read of the akshare 1.20.94 source code (`.venv/lib/python3.15/site-packages/akshare/`),
> **with no network requests issued**.
> Field names marked `unverified` (未确证) mean the source code does not hard-code them and you have to run
> the interface once and inspect `df.columns` to locate them.

---

## 0. Criterion: what counts as "cacheable static data"

For a datum to enter the static fact-layer cache, three conditions must hold at the same time:

| Criterion | Meaning | Counter-example |
|---|---|---|
| **Caliber frozen** | The value is determined by already-disclosed historical facts and is never back-written by later data | PE(TTM) rows: once EPS changes and the price moves, historical PE rows get recomputed |
| **No forward-looking content** | Contains no ex-post corrected expectation values | Consensus EPS: changes every time analyst reports are refreshed |
| **Point-in-time taggable** | The reporting period / announcement date / fetch time can be recorded | Cumulative dividends: there is no notion of "as of which period" |

Accordingly, akshare's interfaces are split into four tiers. **This is the most important table in the whole review** — it determines how the cache key is designed and which fields must not enter a static table.

| Tier | Definition | Typical interfaces | Caching strategy |
|---|---|---|---|
| **A · Immutable facts** | Events / raw line items; historical rows are never rewritten | Raw statement line items, dividend plans, share-capital changes, top-10 shareholder snapshots, litigation / guarantee / pledge events, goodwill detail, IPO and company profile | **Permanent cache**, key = interface + stock (or date) + fetch date |
| **B · Appending per period** | Appends one row per reporting period / trading day, **historical rows unchanged** | Earnings report yjbb, statement summaries zcfz/lrb/xjll, holder counts, pledge ratios, ESG, lock-up releases, revenue composition | The cache key **must include the reporting period**; historical rows can be reused retroactively |
| **C · Rolling caliber** | **Historical rows get back-written**, must never enter a static table | PE/PB/PS/PCF series, cumulative dividends / annualized dividends, the three rolling QoQ columns | Only point-in-time snapshots may be stored; **percentiles must be computed locally** — you cannot use cached PE rows |
| **D · Forecast** | Changes on every refresh | Earnings pre-announcement yjyg, consensus profit_forecast, research-report detail | Store snapshots + `as_of`; does not participate in the "fact" classification |

> Tier C is the easiest trap in the whole design: **if a "5-year PE percentile" screen is computed directly from the
> PE series, the stored percentile is wrong** — because the PE denominator (EPS) can be restated retroactively
> while the price series is not. The correct approach is to cache **unadjusted closing prices**
> (`stock_zh_a_hist_em(adjust="")`) plus EPS from each reporting period, and **compute the percentile on the fly**.

---

## 1. Overall picture

| Metric | Count |
|---|---|
| Total number of akshare exported interfaces | 998 |
| Of which `stock_*` stock-related | 393 |
| Of which per-stock interfaces (queried by `symbol`/`code`) | 249 |
| Of which whole-market / date-dimension interfaces | 212 |

Three conclusions:

1. **Most per-stock fields the fact layer needs have a "one query for the whole market" entry point** — earnings report, statement summaries, holder counts, top-10 shareholders, pledge ratios, litigation, guarantees, goodwill, dividends/bonus shares, consensus forecasts. This is what makes the load rate-limit friendly: **the request count is independent of the number of instruments and depends only on the number of reporting periods.**
2. **The full 10-year ratio set for a single stock has a 1-request entry point** — `stock_financial_analysis_indicator_em` (Eastmoney 东方财富 F10 key indicators, ps=200 covers roughly 50 years of quarters) and `stock_financial_key_indicator_ths` (THS 同花顺, size=50 covers roughly 12.5 years of quarters).
3. **What is genuinely expensive is "per-stock + paginated" interfaces**: the F10 statements (one page per 5 reporting periods, 10 years = 40 periods ≈ 10 calls per statement per stock), company profile, dividend detail, industry-membership changes. These are on the scale of "300 stocks × N calls" and must be compressed into a one-time build by caching.

---

## 2. Mapping by fact-table block

### 2.1 Market block (price, market cap, current PE/PB and their 5-year percentiles, dividend yield, institutional holdings, holder counts)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| Price / market cap / PB / PE(TTM) / PE(static) | **Whole-market daily valuation table** `RPT_VALUEANALYSIS_DET` (the backend of `stock_value_em`, adapted into a whole-market query) | datacenter-web.eastmoney.com | ~12/period | **C** | Confirmed field names: `CLOSE_PRICE`/`TOTAL_MARKET_CAP`/`PE_TTM`/`PE_LAR`/`PB_MRQ`/`PCF_OCF_TTM`/`PS_TTM`. **PE rows get back-written** |
| Unadjusted historical prices (raw material for percentiles) | `stock_zh_a_hist_em(symbol, adjust="")` | push2his.eastmoney.com | 1/stock | **A** | Historical rows are never rewritten. **The only reliable raw material for PE/PB percentiles** |
| Per-stock valuation history series | `stock_value_em(symbol)` | datacenter-web.eastmoney.com | 1/stock | C | Full history; only the closing-price column is trustworthy |
| Market PE/PB/dividend yield (regime reference) | `stock_market_pe_lg` / `stock_market_pb_lg` / `stock_a_ttm_lyr` / `stock_a_all_pb` / `stock_a_gxl_lg` | legulegu.com | 1/market | A | Equal-weight / median PE, PB and dividend-yield history for all A-shares; **the raw material for interest-rate regime assessment** |
| Below-book-value stock statistics (NCAV candidate pool for value screens) | `stock_a_below_net_asset_statistics` | legulegu.com | 1 | A | Whole-market history of the number of stocks trading below net assets |
| Holder counts (**full history per stock, cheapest**) | `stock_zh_a_gdhs_detail_em(symbol)` | datacenter-web.eastmoney.com | **1-2/stock** | B | Includes holder count, change, change ratio, statistical cut-off date, average holdings per holder. ⚠ "average holding market value / total market cap / latest price" are quote-derived → excluded from static tables |
| Holder counts (whole market, quarterly) | `stock_zh_a_gdhs(date)` / `stock_hold_num_cninfo(date)` | datacenter-web / webapi.cninfo.com.cn | ~10/period · **1/period** | B | The CNINFO 巨潮资讯 caliber **starts from 20170331** → about 40 calls to obtain the whole market's full history |
| Top-10 shareholders / top-10 tradable shareholders detail | `stock_gdfx_holding_detail_em(date)` / `stock_gdfx_free_holding_detail_em(date)` | datacenter-web.eastmoney.com | 1+ceil(N/**50**) very fragmented · 1+ceil(N/**2000**) | **B** | Whole market by reporting period. ⚠ **The output columns carry no shareholding ratio** (`HOLD_RATIO` is dropped) → the ratio must be computed by dividing by total share capital |
| Top-10 shareholders (**per stock, with shareholder nature**) | `stock_gdfx_free_top_10_em(symbol, date)` | emweb.securities.eastmoney.com | 1/stock/period | B | ★ **The only per-stock interface carrying both "shareholder nature" and "share of tradable share capital"** → the cheapest caliber for identifying institutional holders. `stock_gdfx_top_10_em` has no shareholder-nature column |
| Institutional holding ratio (**the cheapest direct caliber**) | `stock_fund_stock_holder(symbol)` (Sina 新浪财经) | vip.stock.finance.sina.com.cn | **1/stock** | B | ★ Includes "percentage of tradable shares (%)", holding quantity, holding market value, percentage of net assets, cut-off date, **all history for that stock in a single call** |
| Institutional holdings overview | `stock_institute_hold` / `stock_institute_hold_detail` | vip.stock.finance.sina.com.cn | 1/stock | B | Sina caliber (broker / fund / social-security and other classifications) |
| Stock Connect holdings | `stock_hsgt_individual_em(symbol)` / `stock_hsgt_individual_detail_em` | datacenter-web.eastmoney.com | 1/stock | B | Northbound holding history |
| Share-pledge ratio (**Eastmoney caliber, whole market**) | `stock_gpzy_pledge_ratio_em(date)` | datacenter-web.eastmoney.com | ~10/period | B | ⚠ The `date` default is a hard-coded stale value, **an explicit trading day must be passed**; the columns also conveniently carry **所属行业 + 所属行业代码** (industry + industry code) (≈10 calls to obtain whole-market industry membership) |
| Share-pledge ratio (**official CSDC 中登 caliber, weekly**) | `stock_gpzy_pledge_ratio_chinaclear(date)` | biz.chinaclear.cn | **2** | A | Published weekly since 2018-03-09; `date` must be the **last trading day of the week**; columns include `质押比例(%)` (pledge ratio) and `A股总股本(万)` (total A-share capital, in units of 10k shares). One call covers all A-shares |
| Share pledge (CNINFO caliber) | `stock_cg_equity_mortgage_cninfo(date)` | webapi.cninfo.com.cn | **1/period** | A | CNINFO topic statistics |
| Material shareholder pledge detail (event stream) | `stock_gpzy_pledge_ratio_detail_em()` | datacenter-web.eastmoney.com | ~10/period | A | Includes estimated liquidation line, pledge start/end, status; ⚠ "latest price" is quote-derived |

### 2.2 Financial statements block (10 years: revenue, net profit attributable to parent excluding non-recurring items, EPS, ROE, OCF, FCF, gross margin, receivables, inventory, goodwill, interest-bearing debt, monetary funds and restricted cash, minority interest share)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| **Full 10-year ratio set for one stock** (revenue / non-recurring-excluded profit / EPS×3 / weighted ROE / non-recurring-excluded weighted ROE / gross margin / net margin / debt-to-asset ratio / OCF per share / turnover ratios) | `stock_financial_analysis_indicator_em(symbol="301389.SZ")` | datacenter.eastmoney.com | **1/stock** | B | ★ **Main workhorse**. Confirmed field names: `TOTALOPERATEREVE`/`KCFJCXSYJLR` (net profit excluding non-recurring items)/`EPSJB`/`EPSKCJB`/`ROEJQ`/`ROEKCJQ`/`XSMLL`/`ZCFZL`/`MGJYXJJE`/`JYXJLYYSR`. ⚠ **The three rolling QoQ columns `YYZSRGDHBZC`/`NETPROFITRPHBZC`/`KFJLRGDHBZC` are back-written every period → drop them or tag them separately with `as_of`** |
| Same (second data source) | `stock_financial_key_indicator_ths(symbol, indicator)` | basic.10jqka.com.cn | **1/stock** | B | Long-table `metric_name` structure; size=50 ≈ 12.5 years. ⚠ In the source, "按年度" falls into the else branch and is equivalent to period=4 — a trap |
| Full 10-year ratio set for one stock (Sina 新浪财经, 84 Chinese columns) | `stock_financial_analysis_indicator(symbol, start_year)` | money.finance.sina.com.cn | 1+N years | B | Confirmed to contain: `扣除非经常性损益后的净利润`, `加权净资产收益率`, `销售毛利率`, `资产负债率`, `每股经营性现金流`, **`股息发放率(%)`**, and the ratio of net operating cash flow to net profit |
| Financial indicator panel (Sina) | `stock_financial_abstract(symbol)` | quotes.sina.cn | **1/stock** | B | ⚠ **The source hard-codes an `sh` prefix, so Shenzhen-listed stocks cannot be retrieved**; returns a wide table (columns = reporting periods) |
| **Whole-market** earnings report (revenue / net profit / EPS / ROE / gross margin / BVPS / OCF per share / QoQ / 所处行业 (industry) / announcement date) | `stock_yjbb_em(date)` | datacenter-web.eastmoney.com | ~12/period | **B** | ★ The preferred entry point for a whole-market rollout. **No non-recurring-excluded profit, no parent/minority split** |
| Whole-market income statement summary (net profit attributable to parent, revenue, three expense lines, operating profit) | `stock_lrb_em(date)` | datacenter-web.eastmoney.com | ~12/period | B | Confirmed `PARENT_NETPROFIT`/`TOTAL_OPERATE_INCOME`/`OPERATE_PROFIT`. **No non-recurring-excluded profit, no minority interest** |
| Whole-market balance sheet summary (monetary funds / receivables / inventory / total assets / total liabilities / debt-to-asset ratio) | `stock_zcfz_em(date)` | datacenter-web.eastmoney.com | ~12/period | B | Confirmed `MONETARYFUNDS`/`ACCOUNTS_RECE`/`INVENTORY`/`TOTAL_ASSETS`/`TOTAL_LIABILITIES`/`DEBT_ASSET_RATIO`/`TOTAL_EQUITY`. ⚠ **`TOTAL_EQUITY` is the aggregate and does not split out minority interest**; no goodwill / interest-bearing debt / restricted cash |
| Whole-market cash flow statement summary (OCF absolute amount / investing / financing net) | `stock_xjll_em(date)` | datacenter-web.eastmoney.com | ~12/period | B | Confirmed `NETCASH_OPERATE`. ⚠ **No capex column** |
| Full line-item statements (the only candidate for goodwill / minority interest / interest-bearing debt / restricted cash / capex) | `stock_financial_report_sina(symbol, indicator)` (balance sheet / income statement / cash flow statement) | quotes.sina.cn | **1/statement** | A | Chinese line-item names (interface `item_title`); the tail carries `是否审计`/`公告日期`/`更新日期`/`币种` metadata; **wide table (rows = line items, columns = reporting periods), must be transposed on ingest** |
| Full line-item statements (raw English field names) | `stock_balance_sheet_by_report_em` / `stock_profit_sheet_by_report_em` / `stock_cash_flow_sheet_by_report_em` (+ `_by_yearly_` / `_by_quarterly_` variants) | emweb.securities.eastmoney.com | 1+1+ceil(N/5) ≈ **10/statement/stock** | A | **One page per 5 reporting periods**; 10 years = 40 periods ≈ 10 calls per statement. Field names unverified (raw English), requires a live dump |
| Single-quarter statements (TTM / QoQ trends) | `stock_profit_sheet_by_quarterly_em` / `stock_cash_flow_sheet_by_quarterly_em` (reportType=2) | emweb.securities.eastmoney.com | ≈10/statement/stock | A | Single-quarter rows may be recomputed when the annual-report split caliber changes |
| Single-quarter key indicators (**1 call**) | `stock_financial_analysis_indicator_em(symbol, indicator="按单季度")` | datacenter.eastmoney.com | **1/stock** | B | `RPT_F10_QTR_MAINFINADATA` |
| Goodwill / goodwill impairment / industry goodwill | `stock_sy_em(date)` / `stock_sy_jz_em(date)` / `stock_sy_hy_em(date)` / `stock_sy_profile_em()` | datacenter-web.eastmoney.com | 1-2/period | A/B | `RPT_GOODWILL_STOCKDETAILS` and similar; includes goodwill, share of net assets, impairment detail, **industry goodwill (→ structure block)** |

### 2.3 Dividends block (consecutive dividend years, payout-ratio series)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| Whole-market dividend and bonus distribution (by reporting period) | `stock_fhps_em(date)` | datacenter-web.eastmoney.com | ~12/period | B | The preferred source for consecutive dividend years (whole-market rollout) |
| Per-stock dividend history (plan level) | `stock_dividend_cninfo(symbol)` | webapi.cninfo.com.cn | **1/stock** | **A** | ★ Confirmed fields: dividend type, **bonus share ratio / capital-reserve conversion ratio / cash payout ratio**, record date, ex-dividend date, payment date, implementation announcement date. **The consecutive dividend years and the payout-ratio series are computed from here** |
| Per-stock dividend detail (event level) | `stock_history_dividend_detail(symbol, indicator="分红")` | vip.stock.finance.sina.com.cn | 1/stock | A | Includes the pre-tax cash dividend and the ex-dividend / ex-rights date; the `进度` column changes with the ex-dividend event → do not treat it as a fact |
| Whole-market dividend summary (cumulative caliber) | `stock_history_dividend()` | vip.stock.finance.sina.com.cn | 1 | **C** | ⚠ Cumulative dividends / annualized dividends / dividend counts **rewrite old values on every dividend** → cannot enter a static table |
| Dividend payout ratio (historical) | Sina 新浪财经 `stock_financial_analysis_indicator` | money.finance.sina.com.cn | 1+N | B | Does indeed have a `股息发放率(%)` column |

> **The 20-year dividend record used by value screens**: `stock_dividend_cninfo` returns all of a company's dividend
> plans (no start year), covering back to the IPO year; the cost is 1 call/stock. For 300 constituents that is
> 300 calls — a one-time build followed by permanent caching.

### 2.4 Structure block (industry CR3 and its changes, company share, lifecycle stage determination)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| **★ Whole-market stock → industry mapping (the optimal solution for CR3 / share)** | `stock_industry_clf_hist_sw()` | www.swsresearch.com | **1** | **A** | ★ **A single xls download gives the full history of Shenwan 申万 industry classification changes for all A-shares** (stock code / industry code / inclusion date / update date). Combined with market cap it yields industry CR3 and company share |
| Shenwan level-1/2/3 industry lists | `index_first_info_sw` / `index_second_info_sw` / `index_third_info_sw` | legulegu.com | 1 | B | Classification tree + industry-level static PE and dividend yield |
| Shenwan level-3 industry constituents | `index_third_cons_sw(symbol="801120.SI")` | legulegu.com | 1/industry | B | About 124 level-3 industries → 124 calls; industry membership changes slowly, cache for half a year |
| Shenwan index constituents | `index_component_sw(symbol="801001")` | legulegu.com | 1/index | B | |
| Eastmoney industry lists + constituents | `stock_board_industry_name_em()` / `stock_board_industry_cons_em(symbol)` | push2.eastmoney.com | 1 + 1/industry | B | Loops per industry → ~**90-150 calls** for a whole-market mapping, high rate-limit risk, use with care |
| CNINFO 巨潮资讯 / CSRC industry classification standard | `stock_industry_category_cninfo(symbol="巨潮行业分类标准")` | webapi.cninfo.com.cn | 1 | A | Only gives the classification tree, not the per-stock mapping |
| CNINFO industry membership (per stock) | `stock_industry_change_cninfo(symbol, start_date, end_date)` | webapi.cninfo.com.cn | 1/stock | B | **A whole-market run would need ≈5000 calls → not recommended**; use it when you need to determine whether a given stock has changed industry |
| **Stock → industry mapping (next best)** | ① the quote batch interface `f100`; ② the **所处行业** (industry) column of `stock_yjbb_em`; ③ the **所属行业 + 所属行业代码** (industry + industry code) columns of `stock_gpzy_pledge_ratio_em` | push2 / datacenter-web | 3 / ~12 / ~10 | B | Already reserved in `datasources.fetch_quotes` |
| Revenue composition (segment revenue share) | `stock_zygc_em(symbol="SH688041")` | emweb.securities.eastmoney.com | **1/stock** | B | ★ **One call returns every reporting period × 3 classifications** (by industry / by product / by region). Columns: 主营收入 (main operating revenue), **收入比例** (revenue share), 成本比例 (cost share), 利润比例 (profit share), 毛利率 (gross margin). → segment revenue mix and concentration |
| Main business introduction (text) | `stock_zyjs_ths(symbol)` | basic.10jqka.com.cn | 1/stock | A | Business description (text, schema not fixed) |
| Industry goodwill (industry level) | `stock_sy_hy_em(date)` | datacenter-web.eastmoney.com | 1/period | B | Corroborating evidence for industry concentration |
| Industry PE (valuation percentile reference) | `stock_industry_pe_ratio_cninfo(symbol)` | webapi.cninfo.com.cn | 1/industry | B | ⚠ Industry-level aggregate; market cap / PE change with the market |
| Listing date (lifecycle stage determination) | `stock_ipo_summary_cninfo(symbol)` / the "上市日期" (listing date) field of `stock_profile_cninfo` | cninfo | 1/stock | A | ★ The starting point for the four lifecycle stages (exploration / growth / maturity / decline) |
| Actual controller | `stock_hold_control_cninfo(symbol="全部")` | webapi.cninfo.com.cn | 1 | ⚠ | ⚠ **This is the latest snapshot, not a historical series**; controller / control type can change → unsuitable for static caching |
| Former names / name changes | `stock_info_change_name(symbol)` / `stock_info_sz_change_name(symbol)` | vip.stock.finance.sina / www.szse.cn | 1/stock | A | Determines whether a company has been through a backdoor listing or a rename — supporting evidence for governance red flags |

### 2.5 Expectations block (consensus EPS and growth, catalyst events)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| **Consensus EPS (4 forecast years)** + research-report count + institution rating distribution over the last six months | `stock_profit_forecast_em(symbol="")` | datacenter-web.eastmoney.com | ~10 (**whole market**) | **D** | ★ The only direct source for conservative EPS and expected growth. **Changes on every refresh → must be stored as a snapshot carrying `as_of`** |
| Consensus growth | computed locally from the `{year1..year4}预测每股收益` (forecast EPS) columns of the table above | — | 0 | D | |
| Per-stock research-report detail | `stock_research_report_em(symbol)` | reportapi.eastmoney.com | **2/stock** | D | ★ The granularity is **one row per report** (not company × fiscal year). Columns include the Eastmoney rating, the institution, **{本年/次年/第三年}-盈利预测-收益(EPS) and -市盈率(PE)** (EPS and PE forecasts for this year / next year / the third year), and a PDF link. ⚠ **The EPS column names change dynamically with `currentYear`** (you must re-run and rename across years); ⚠ **The target-price field is dropped → akshare cannot provide target prices**; ⚠ "number of per-stock research reports over the last month" is a rolling window → cannot enter a static table |
| Consensus (research-report aggregate caliber) | computed locally: median of the EPS values from the table above over a 90-day window | — | 0 | D | Self-computed: consensus EPS, EPS growth, rating distribution, report count |
| Earnings pre-announcement (catalyst: inflection point) | `stock_yjyg_em(date)` | datacenter-web.eastmoney.com | ~12/period | D | Whole market; includes the forecast type and the reason for the earnings change |
| Express earnings report | `stock_yjkb_em(date)` | datacenter-web.eastmoney.com | ~12/period | B/D | The express figures can conflict with the formal financial statements → **on conflict, defer to the formal statement and flag it** |
| Financial-report disclosure calendar (catalyst event: report timing) | `stock_calendar_report_baidu(date)` | Baidu Stock Connect 百度股市通 | 1/day | B | Requires a cookie |
| Scheduled disclosure inquiry | `stock_zh_a_disclosure_relation_cninfo(symbol, market, start, end)` | www.cninfo.com.cn | 1+paging | B | |
| Shareholders' meetings | `stock_gddh_em()` | datacenter-web.eastmoney.com | 1 | B | |
| Share buybacks | `stock_repurchase_em()` | datacenter-web.eastmoney.com | 1 | B | Whole market |
| Restricted-share lock-up releases (supply shock) | `stock_restricted_release_detail_em(start,end)` (whole market) / `stock_restricted_release_queue_em(symbol)` | datacenter-web.eastmoney.com | 1/interval | B | ⚠ In the Sina version `stock_restricted_release_queue_sina`, the "解禁股流通市值" (market value of the unlocked tradable shares) changes with price |
| Concert parties | `stock_yzxdr_em(date)` | datacenter-web.eastmoney.com | ~12/period | B | |
| Interactive-platform Q&A (operational clues) | `stock_irm_cninfo(symbol)` / `stock_irm_ans_cninfo(questionId)` | irm.cninfo.com.cn | 1+paging | A | Up to 10 pages; can supplement "capacity / order" clues |

### 2.6 Unit economics block (store count, revenue per store, penetration, capacity utilization, customer concentration)

> **akshare basically does not provide this** (flagged upstream as requiring manual input). The usable **indirect raw
> materials**: the segment revenue of `stock_zygc_em` (from which segment growth and concentration can be derived),
> the annual-report full text (requires building your own parser), and `stock_irm_cninfo` (interactive-platform Q&A,
> which can surface clues about operating-data calibers).

### 2.7 Quality & governance block (audit opinion, auditor changes, related-party transactions, share pledges, regulatory penalties)

| Field | Interface | Host | Requests | Tier | Caliber notes |
|---|---|---|---|---|---|
| **Audit opinion type** | ❌ **No structured field**. The only path: `stock_zh_a_disclosure_report_cninfo(symbol="", market="沪深京", category="年报", keyword="审计报告"/"保留意见"/"非标准审计意见")` to scrape the announcement **title stream**, matching "保留意见/无法表示意见/否定意见/带强调事项段" locally | www.cninfo.com.cn | 1+paging | A | ★ The returned columns contain only **title + time + link** → it can only produce a **flag**, not the opinion type or the amount |
| Auditor change | ❌ No interface. Same announcement stream, keyword="会计师事务所"/"改聘"/"续聘" | www.cninfo.com.cn | 1+paging | A | Aggregated from the title stream |
| Related-party transactions | ❌ No structured field. Announcement stream keyword="关联交易" (no matching category; can be supplemented with `category="日常经营"/"公司治理"`) | www.cninfo.com.cn | 1+paging | A | ⚠ Only titles are obtainable, **not the size** |
| Regulatory penalties | ❌ No structured field. `market="监管"` (cninfo column=regulator) + keyword="处罚"/"警示函"/"监管措施"/"纪律处分" | www.cninfo.com.cn | 1+paging | A | The closest usable path |
| **Red-flag taxonomy (already built in)** | ★ the `category` parameter itself contains **"澄清致歉"/"风险提示"/"特别处理和退市"/"补充更正"/"退市整理期"** | www.cninfo.com.cn | 1+paging | A | **These five categories are the red-flag event stream**, more stable than custom keywords |
| External guarantees | `stock_cg_guarantee_cninfo(symbol="全部", start_date, end_date)` | webapi.cninfo.com.cn | **1** | A | ★ `symbol="全部"` → whole market |
| Company litigation | `stock_cg_lawsuit_cninfo(symbol="全部", start_date, end_date)` | webapi.cninfo.com.cn | **1** | A | ★ Same |
| Share pledge | the three sources in §2.1 | — | 1-10/period | B | |
| ST / risk-warning list | `stock_zh_a_st_em()` | push2.eastmoney.com | ~55 | ⚠ | ⚠ **It is a "current state set" that changes** → it can only be stored as a daily snapshot time series, never as static data |
| Executive and director shareholding changes | `stock_hold_management_detail_em()` (whole market) / `stock_hold_management_person_em(symbol, name)` | datacenter-web.eastmoney.com | 1 | B | |
| Director / supervisor / senior-management holdings changes (exchange caliber) | `stock_share_hold_change_sse/szse/bse(symbol="全部")` | sse / szse / bse official sites | 1+paging | A | |
| Actual-controller holdings changes | `stock_hold_control_cninfo(symbol)` | webapi.cninfo.com.cn | 1/stock | B | |
| Executive holdings changes (CNINFO) | `stock_hold_management_detail_cninfo(symbol)` | webapi.cninfo.com.cn | 1 | ⚠ | ⚠ **The time window is determined by the run date ("same day last year") → not reproducible, cannot be cached** |
| ESG ratings (4 providers) | `stock_esg_hz_sina` / `stock_esg_msci_sina` / `stock_esg_rft_sina` / `stock_esg_zd_sina` | global.finance.sina.com.cn | 1/provider (whole market) | B | ⚠ Only the **latest** rating + rating date are given; historical score series are not provided |
| Share-capital changes (including institutional holding counts) | `stock_share_change_all_cninfo(symbol="全部")` (whole market) / `stock_share_change_cninfo(symbol, start, end)` (per stock, full history) | webapi.cninfo.com.cn | 1 | A | ★ The per-stock version contains 30+ columns such as securities-investment-fund holdings / state-owned legal-person holdings / controlling shareholder and actual controller |

---

## 3. Request budget

### 3.1 Building the whole-market fact base (5000+ stocks, looped by reporting period)

| Batch | Coverage | Requests per period | 10-year total |
|---|---|---|---|
| `stock_yjbb_em` × 40 periods | revenue / net profit / EPS / ROE / gross margin / OCF per share / industry | 12 | ~480 |
| `stock_zcfz_em` × 40 periods | monetary funds / receivables / inventory / total assets & liabilities | 12 | ~480 |
| `stock_xjll_em` × 40 periods | OCF / investing / financing net | 12 | ~480 |
| `stock_lrb_em` × 40 periods | net profit attributable to parent / revenue / three expense lines / operating profit | 12 | ~480 |
| `stock_fhps_em` × 40 periods | dividends and bonus shares | 12 | ~480 |
| `stock_gdfx_holding_detail_em` × 40 periods | top-10 shareholders | 1+ceil(N/**50**) very fragmented | ~1500 |
| `stock_gpzy_pledge_ratio_em` × 40 periods | pledge ratio + **whole-market industry membership as a by-product** | 10 | 400 |
| `stock_hold_num_cninfo` × 40 periods | holder counts (**1 call/period**, since 2017) | 1 | 40 |
| `stock_cg_*_cninfo` (litigation / guarantees / pledges) | quality events | 1/item/period | ~120 |
| `stock_sy_em` × 40 periods | goodwill | 1 | 40 |
| `stock_industry_clf_hist_sw()` | **whole-market Shenwan industry mapping** | **1** | 1 |
| `stock_profit_forecast_em()` | consensus forecast snapshot (daily) | 10 | 10 per day |
| **Total** | | | **≈ 3600 + daily increments** |

> **The CSDC pledge ratio** (`stock_gpzy_pledge_ratio_chinaclear`, 2 calls/week, since 2018) can replace the Eastmoney
> day-by-day pledge table: it covers a longer history and has a more official caliber, at the price of dropping to
> a weekly frequency.

A one-time cost; everything after that hits the cache.

### 3.2 Constituent pool only (300 stocks, per-stock interfaces)

| Batch | Interface | Requests/stock | Total for 300 stocks |
|---|---|---|---|
| Key indicators (full 10-year ratio set) | `stock_financial_analysis_indicator_em` | **1** | 300 |
| THS key indicators (cross-validation) | `stock_financial_key_indicator_ths` | 1 | 300 |
| Historical dividend plans | `stock_dividend_cninfo` | **1** | 300 |
| Company profile | `stock_profile_cninfo` | 1 | 300 |
| Revenue composition | `stock_zygc_em` | 1 | 300 |
| Industry-membership changes | `stock_industry_change_cninfo` | 1 | 300 |
| Share-capital changes (incl. institutional holding structure) | `stock_share_change_cninfo` | 1 | 300 |
| Historical prices (for percentiles) | `stock_zh_a_hist_em(adjust="")` | 1 | 300 |
| **Holder counts, full history** | `stock_zh_a_gdhs_detail_em` | **1-2** | 300-600 |
| **Fund holding ratio (incl. share of tradable shares)** | `stock_fund_stock_holder` | **1** | 300 |
| Top-10 tradable shareholders (incl. shareholder nature) | `stock_gdfx_free_top_10_em` | 1/stock/period | 300/period |
| Research reports (consensus cross-validation) | `stock_research_report_em` | 2 | 600 |
| Full line-item statements | `stock_financial_report_sina` | 3 | 900 |
| **Total** | | | **≈ 4000-4700** |

**Conclusion**: whole-market rollout (~3600) and per-stock for 300 names (~4000+) cost the same order of magnitude,
but the calibers differ —
- If the target pool is **index constituents** (e.g. CSI 300) → per-stock is cheaper, and it also yields the full
  line-item statements (goodwill / interest-bearing debt / minority interest / capex).
- If the target pool is **whole-market stock selection** → only the whole-market interfaces are usable
  (yjbb/zcfz/xjll), and the non-recurring-excluded profit and full line-item statements are unobtainable.
  **This is a hard trade-off at the data layer: it decides which downstream analyses can actually be run.**

---

## 4. Staticity red lines (hard rules for the fact layer)

1. **Never treat historical PE/PB/PS/PCF rows as facts** (tier C). For a percentile, store unadjusted prices plus
   EPS per reporting period and compute on the fly.
   → a "5-year PE percentile" is therefore a **derived quantity**, not a fetched quantity.
2. **Never put the three rolling QoQ columns of `stock_financial_analysis_indicator_em` into a static table** (they are back-written every period).
3. **Never treat the cumulative dividends / annualized dividends of `stock_history_dividend()` as facts**; the
   consecutive dividend years must be derived event by event from the **dividend-plan events** of
   `stock_dividend_cninfo`.
4. **Tier D (pre-announcements / consensus / research reports) must carry the `as_of` fetch date**; in the fact table
   they are "point-in-time snapshots", not historical facts.
   → the "do not impute, mark the item `[DD]`" rule is implemented here as: missing stays missing, never filled with forecasts.
5. **Restatement announcements retroactively restate figures**: akshare provides no version number; only
   `stock_financial_report_sina` carries `公告日期`/`更新日期`/`是否审计`, which can be used to identify the version
   → **the fact table must store these three columns**.
6. **Consensus and "expected growth" must not share a column with actual growth** (different calibers — one is tier D, the other tier B).
7. **"Latest snapshot" interfaces ≠ historical series**: `stock_hold_control_cninfo` (actual controller),
   `stock_individual_info_em` (industry / total share capital), `stock_profile_cninfo` (industry / main business /
   company profile), `stock_zh_a_st_em` (ST list) — all are **current state** and change over time. → they can only
   be stored as snapshot time series, not written into the fact table as "attributes of this company".
8. **Derived columns mixed into raw tables must be stripped**: `stock_gdfx_holding_statistics_em` /
   `stock_gdfx_holding_change_em` carry "post-announcement price change" and "tradable market-cap statistics",
   `stock_zh_a_gdhs` carries "average holding market value / latest price", `stock_gpzy_pledge_ratio_em` carries
   "price change over the last year" — these are quote-derived and roll with the market.
   → **discard them via a column allow-list when caching**, rather than storing whole tables.
9. **Non-reproducible interfaces must not enter the cache**: the time window of `stock_hold_management_detail_cninfo`
   is "same day last year", so running it on a different day returns a different batch → exclude.
10. **Research-report forecast column names change with the year**: `stock_research_report_em` builds its column names
    from `currentYear`, so it must be re-run and renamed across years; and **the target-price field is dropped by akshare**.

---

## 5. Gaps (unobtainable from akshare; needs external sources or manual input)

| Required field | Status | Notes |
|---|---|---|
| Audit opinion **type** | ❌ No structured field, can only be flagged from the announcement title stream | A non-standard audit opinion is a hard red flag for value screens — prefer marking `[DD]` over guessing |
| Number of auditor changes | ❌ No interface, must be aggregated from the announcement title stream | |
| Related-party transaction **size** | ❌ Only announcement titles and types, no amount field | One of the look-through dimensions; if missing, mark that item `[DD]` |
| Regulatory penalties (amount / reason) | ❌ The announcement search with `market="监管"` can retrieve the events, but there is no structured amount | |
| **Target price** | ❌ `stock_research_report_em` drops `indvAimPriceT/L` | |
| **A-share dividend payout ratio (%)** | ❌ In akshare, `DIVI_RATIO→派息比率(%)` **only exists in the Hong Kong variant** | The A-share payout ratio must be computed locally: `现金分红比例 ÷ (每股收益×10)`, or use the `现金分红-股息率` column of `stock_fhps_em` directly |
| Unit economics (stores / per-store revenue / penetration / capacity / customer concentration) | ❌ Essentially unavailable | Flagged upstream as requiring manual input; `stock_zygc_em` can only give segment revenue shares |
| Catalyst events (policy / capacity / orders) | ❌ No structured source | `stock_irm_cninfo` (interactive platform) and research reports only give clues |
| ESG **historical** score series | ❌ All four ESG interfaces only give the latest rating + rating date | |
| **Minority interest share** | ⚠ `TOTAL_EQUITY` is the aggregate; minority interest has to come from the full line-item statements | Requires a live run to confirm the Sina line-item name |
| **Interest-bearing debt / restricted monetary funds** | ⚠ Same — only obtainable from the full line-item statements | Two of the look-through dimensions |
| **capex (purchase of fixed assets)** | ⚠ `stock_xjll_em` has no such column | A key deduction for FCF; it must come from the full cash flow statement |
| Xueqiu company profile | ❌ Anonymous access to `stock_individual_basic_info_xq` is restricted, **effectively unusable** | |

---

## 6. Suggested store layout and refresh triggers

The store keeps four zones (see the implementation plan for the rationale):
raw payloads, provider records, canonical records per dataset, and the
missing-value matrix. The logical layout of the canonical zone:

```
.data/
├── facts/          # per-company datasets, keyed by (entity, period)
│   ├── dividend/{code}            # dividend plan events (permanent)
│   ├── financial_indicator/{code} # main financial indicators (per reporting period)
│   ├── price_daily/{code}         # unadjusted daily bars (append)
│   ├── holder/{code}              # top-10 shareholders / holder-count snapshots
│   ├── business/{code}            # revenue composition (segment revenue share)
│   └── announcement/{code}        # announcement title stream (red-flag events)
├── catalog/        # market-wide datasets, keyed by reporting period
│   ├── yjbb/{report_date}
│   ├── zcfz/{report_date}
│   ├── xjll/{report_date}
│   ├── fhps/{report_date}
│   ├── gdfx/{report_date}
│   └── gdhs/{report_date}
├── reference/      # market-wide static reference
│   ├── sw_industry_classify       # stock_industry_clf_hist_sw, 1 call
│   ├── index_cons_000300
│   └── market_pe_pb                # legulegu market PE/PB/dividend yield history
└── snapshot/       # point-in-time snapshots carrying an as-of stamp
    ├── profit_forecast/{as_of}
    ├── yjyg/{report_date}
    ├── st_list/{date}              # risk-warning list (a state set, daily)
    └── hold_control/{date}         # actual controller (snapshot, not history)
```

Refresh triggers follow each source's own disclosure rhythm, not the calendar:

| source | trigger | suggested frequency |
|---|---|---|
| earnings report / statement summaries | a new reporting period (0331/0630/0930/1231) is disclosed | quarterly, plus backfill |
| dividend plans | a new distribution announcement | daily, incremental |
| main financial indicators / statements | a restatement announcement appears | follows the announcement stream |
| unadjusted daily bars | after each trading day | daily, incremental |
| valuation ratios | follows the daily bars and the statements | recompute the derived values daily |
| consensus estimates / guidance | research updates | daily, snapshot |
| litigation / guarantees / pledges / announcements | daily | daily, incremental |
| shareholder counts / top-10 holders / pledge ratios | a new reporting period | quarterly |
| industry classification | the annual taxonomy revision | yearly |

## 7. How this maps onto the code

| Module | Role |
|---|---|
| `alphabase/datasources/market.py` | the market-wide valuation table (12 calls per period), the batched push2 quotes (3 calls for 300 companies), the per-company fallback |
| `alphabase/datasources/financial.py` | the market-wide earnings report table |
| `alphabase/datasources/degraded.py` | the per-company fallbacks, used only when the market-wide endpoint is unavailable |
| `alphabase/datasources/indices.py` | index constituents and weights |
| `alphabase/core/http/` | the transport layer every source goes through: cache, pacing, backoff, circuit breaker |
| `alphabase/core/contract/` | the field registry and the provider chains that name these sources |

The next steps, in dependency order:

1. Write the genuinely unobtainable items into the gap list (**expose the gaps
   first, then talk about filling them**).
2. Implement the sources whose data never changes after it is published
   (dividend plans, main financial indicators, unadjusted daily bars, the
   announcement stream). They are built once and reused forever.
3. Implement the market-wide catalog layer incrementally, by reporting period.
4. Only then build the derived quantities -- and keep them outside the store.

---

## 8. Known pitfalls (source-code level; know them before you start)

| Pitfall | Interface | Consequence | Workaround |
|---|---|---|---|
| **Hard-coded `sh` prefix** | `stock_financial_abstract` | Shenzhen-listed stocks cannot be fetched, or the wrong ones are fetched | Use `stock_financial_analysis_indicator_em` instead |
| **`raise` of a string** | `stock_add_stock` | Raises `TypeError` instead of a business exception when there is no placement record | Handle it with your own try/except |
| **Default date hard-coded** | `stock_gpzy_pledge_ratio_em(date="20240906")` | Without an explicit date you get stale 2024 data | **Always pass** a trading day at call time |
| **One page per 5 reporting periods** | The 6 EM F10 statement functions | 10 years of data = 10 calls per statement per stock, do not assume 1 | Prefer `stock_financial_analysis_indicator_em`; only pull the full statements when you need every line item |
| **"按年度" falls into the else branch** | `stock_financial_key_indicator_ths` | `indicator="按年度"` is equivalent to period=4 | Do not use "按年度"; use "按报告期" and filter by annual report yourself |
| **pageSize=50 is extremely fragmented** | `stock_gdfx_holding_detail_em` | The request count per period explodes | Prefer `stock_gdfx_free_holding_detail_em` (pageSize=2000) or the per-stock `_top_10_em` |
| **Ratio column dropped** | `stock_gdfx_holding_detail_em` / `_analyse_em` | Shareholding ratios unobtainable | Compute the ratio yourself (÷ total share capital) or switch to `stock_gdfx_free_top_10_em` |
| **Raw English field names are not renamed** | EM F10 statements / `_analysis_indicator_em` | Column names look like `TOTALOPERATEREVE` | Build a field-mapping table; **dump `df.columns` once on the first live run** |
| **Renamed by position** | `stock_yjbb_em` / `stock_yjyg_em` / `stock_zcfz_em` etc. | A change in the upstream column order causes misalignment | Only use the confirmed columns; validate once on the first live run |
| **Time window depends on the run date** | `stock_hold_management_detail_cninfo` | Results are not reproducible across days | Exclude this source and use the `_em` variant |
| **cninfo needs dynamic headers** | all `*_cninfo` | Requires `py_mini_racer` to compute `Accept-Enckey` locally (**no extra network request**) | akshare already handles this; you do not need to write it |
| **Requires a cookie** | Baidu Stock Connect calendar family (`stock_calendar_dividend_baidu` / `stock_calendar_report_baidu` / `stock_calendar_suspend_baidu`) | May fail to fetch | Non-critical path, can be skipped for now; or switch to `stock_report_disclosure` |

---

## Appendix: Scope of this review

- All conclusions come from a **full read of the akshare 1.20.94 source code** with **no network requests issued**, therefore:
  - the "request count" is a **formula extrapolated from the source's loop logic** (`1 + ceil(rows/pageSize)`); the actual row count depends on the specific reporting period;
  - field names marked `unverified` need **one live run of `df.columns`** to be finally confirmed (mainly the EM F10 statements and the THS `metric_name`);
  - the **availability** of each interface (whether it has been changed or blocked upstream) must be verified by a live run.
- This document only surveys data sources; it contains **no fetching implementation**. For rate-limit backoff and caching
  strategy during implementation, see this project's `alphabase/core/http/` package.
