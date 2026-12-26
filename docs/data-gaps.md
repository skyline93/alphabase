# Data gaps

> What the fact table cannot contain, and why.
>
> Two kinds of gap, and they need different handling:
>
> * **No source** -- the concept does not exist in the data. Only an external
>   source or a human can close it. The store does not pretend otherwise: the
>   field is simply not in the contract.
> * **Depth only** -- the data exists, but only via an expensive per-company
>   endpoint. The broad layer carries `SOURCE_UNAVAILABLE`; the deep layer
>   fills it in.
>
> Status legend: **yes** = available in the broad layer, **depth** = available
> only per company, **no** = no source, **derived** = computable at read time
> from stored facts (not stored, by project rule).

## 1. Market data

| field | status | note |
|---|---|---|
| price (unadjusted close) | yes | 1 request per company; the only stable price series |
| market cap, float market cap | yes | from the market-wide valuation table |
| PE (TTM / static / dynamic), PB, PS, PCF | yes | **restated** after every earnings restatement |
| valuation percentile (5y) | derived | recomputed from unadjusted prices and reported earnings; never read off the stored ratio rows |
| dividend yield | depth | from the per-company dividend plans |
| institutional holding ratio | depth | fund holding is the affordable caliber; the all-institution caliber needs the shareholder detail table |
| shareholder count | yes | one request per reporting period for the whole market |
| share pledge ratio | yes | official weekly figures, 2 requests for the whole market |
| free float, total shares | yes | from the valuation table |

## 2. Financial statements

| field | status | note |
|---|---|---|
| operating revenue, revenue growth | yes | from the market-wide earnings report table |
| net profit attributable to the parent | yes | |
| net profit excluding non-recurring items | depth | exactly one confirmed source for A-shares |
| EPS (basic / excluding non-recurring / diluted) | yes | |
| ROE (weighted / excluding non-recurring / TTM) | yes | the caliber of the market-wide column is unverified -- see the open questions |
| gross margin, net margin | yes | |
| operating cash flow | yes | from the market-wide cash flow summary |
| capital expenditure | depth | the market-wide summary has no capex column; it exists only in the full statements |
| accounts receivable, inventory | yes | |
| goodwill | depth | from the goodwill tables (1 request per period) or the full statements |
| total assets / liabilities / equity | yes | |
| interest-bearing debt | derived | short-term + long-term borrowings + bonds payable; the market-wide table has no breakdown |
| restricted cash | no | only in the notes to the accounts |
| minority interest | depth | the market-wide equity figure is a total; the split needs the full statements |
| free cash flow | derived | operating cash flow minus capital expenditure |

## 3. Dividends

| field | status | note |
|---|---|---|
| dividend per share, bonus and capitalisation ratios | yes | 1 request per company, full history |
| record date, ex-dividend date, plan status | yes | |
| payout ratio | derived | cash dividend per share divided by annual earnings per share |
| consecutive dividend years | derived | count the events; a cumulative "dividends paid" figure is rewritten with every new distribution and must not be stored |

Note that the 20-year dividend record that value screens ask for **is**
obtainable for A-shares: the per-company dividend endpoint returns every
scheme since listing, so the full history costs one request per company.

## 4. Structure and classification

| field | status | note |
|---|---|---|
| industry classification (level 1/2/3) | yes | 1 request returns the whole market's classification history with effective dates |
| industry (alternative taxonomies) | yes | several classifications coexist; they are stored side by side, never merged |
| segment revenue, share, gross margin | depth | 1 request per company returns every reporting period across three classification dimensions |
| industry concentration (CR3), company share | derived | computable from the market-wide classification and market caps |
| lifecycle stage | derived | needs the revenue history and the listing date |

## 5. Expectations

| field | status | note |
|---|---|---|
| consensus EPS (4 forecast years) | yes | market-wide; **must carry an as-of stamp**, the values move with every research update |
| research coverage, rating distribution | yes | part of the same market-wide table |
| guidance type, change magnitude, reason | yes | market-wide per reporting period |
| target price | no | the field exists upstream but is dropped by the wrapper library |
| catalyst events (policy, capacity, orders) | no | no structured source; only narrative hints |

## 6. Quality and governance

| field | status | note |
|---|---|---|
| external guarantee balance | yes | 1 request covers every company |
| litigation count | derived | the event table is stored; the count is a query |
| pledge events | yes | |
| restricted-share unlock schedule | yes | |
| announcements (title, category) | yes | the announcement stream is the raw material for red flags |
| audit opinion type | no | no structured field upstream; only derivable from announcement titles, which yields a flag, not a classification |
| auditor changes | no | same: count from the announcement stream, not a stored field |
| related-party transaction amounts | no | announcement titles only, no amounts |
| regulatory penalties and amounts | no | announcement stream gives the event, not the amount |
| risk-warning flag (ST) | yes | a current-state set, stored with an as-of stamp |
| ESG rating | yes | four agencies; each has its own scale, so the agency is part of the key. Only the latest rating is published -- there is no history |
| actual controller | yes | a current-state snapshot, not a history |

## 7. Unit economics

| field | status | note |
|---|---|---|
| store count, capacity utilisation, customer concentration | no | no source. Segment revenue and share are the closest thing that is available automatically |
| business description | depth | free text from the company profile |

## 8. What this means in practice

Two consequences are worth stating plainly.

**A field that cannot be sourced stays out of the contract.** There is no
placeholder, no estimate, no "filled from a neighbouring period". A consumer
that needs the audit opinion gets a `NOT_DISCLOSED` or `SOURCE_UNAVAILABLE`
marker and can decide what to do with it -- which is much better than a
plausible-looking number.

**The gaps are not evenly spread.** The broad layer covers the financial
statements well and the governance/qualitative side poorly. Any analysis that
leans on quality screens or red flags has to run against the deep layer, which
means a smaller universe and more requests. That is a cost decision, not a
technical one, and it should be made explicitly rather than discovered later.

## 9. Maintenance

1. When a new dataset or field is added, update the relevant table here.
2. When a `[DD]` gets closed, add the source to the contract and update the
   status column.
3. When a source disappears, **do not change this file** -- swap the provider
   in the contract. The status column stays "yes"; that a source was replaced
   is recorded in the contract's version history instead.
