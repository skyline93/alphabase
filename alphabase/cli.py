"""
alphabase/cli.py -- the command line entry point.

An example of what the data foundation is for: pull the constituents of an
index, attach market data and financials, and export the result as a
spreadsheet -- without ever letting a flaky upstream source abort the run.

Usage:
    python main.py                        # normal run (cached, with backoff)
    python main.py --refresh              # ignore the cache and fetch again
    python main.py --offline              # use only what is already cached
    python main.py --data-dir ~/alphabase-data  # store the data somewhere else
"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated

import akshare as ak
import pandas as pd
import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

from alphabase import __version__
from alphabase import datasources as ds
from alphabase.core.http import AkshareClient
from alphabase.core.report import FetchReport, merge_data, run_step
from alphabase.datasources import indices as ds_indices

LOG = logging.getLogger("alphabase")
CONSOLE = Console()

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="AlphaBase -- a local-first research data foundation for market data.",
)


def _version_callback(show: bool) -> None:
    if show:
        CONSOLE.print(f"alphabase {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """
    AlphaBase command line.

    Currently the only command is `export`, which writes an index's constituents
    with market data and financials to a spreadsheet.
    """


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        datefmt="%H:%M:%S",
        handlers=[RichHandler(console=CONSOLE, rich_tracebacks=True, show_path=False)],
    )


@app.command()
def export(
    index: Annotated[
        str, typer.Option("--index", help="Index code, e.g. 000300 (CSI 300).")
    ] = "000300",
    data_dir: Annotated[
        Path, typer.Option("--data-dir", help="Where the local store and the HTTP cache live.")
    ] = Path(".data"),
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Ignore cache freshness and fetch everything again.")
    ] = False,
    offline: Annotated[
        bool, typer.Option("--offline", help="Use only what is already cached; make no requests.")
    ] = False,
    min_interval: Annotated[
        float,
        typer.Option(
            "--min-interval", help="Minimum gap between two requests to the same host (seconds)."
        ),
    ] = 1.0,
    max_wait: Annotated[
        float,
        typer.Option(
            "--max-wait", help="Maximum accumulated wait per host before giving up (seconds)."
        ),
    ] = 1800.0,
    output: Annotated[Path | None, typer.Option("--output", help="Output file name.")] = None,
    verbose: Annotated[bool, typer.Option("--verbose", help="Show debug logging.")] = False,
) -> None:
    """Fetch the data and write an Excel workbook."""
    _setup_logging(verbose)
    started = time.time()

    client = AkshareClient(
        cache_dir=data_dir / "cache" / "http",
        ttl=6 * 3600,
        min_interval=min_interval,
        max_wait=max_wait,
        offline=offline,
    )
    client.force_refresh = refresh

    report = FetchReport()

    # -- 1. constituents and weights ------------------------------------
    with CONSOLE.status("[bold]Fetching index constituents and weights..."):
        cons = run_step(
            report, "Constituent weights (index provider)", ds.fetch_cons_weights, client, index
        )
        if cons.empty:
            # Degradation: the constituent list without weights, same host, one request
            cons = run_step(
                report,
                "Constituent list (degraded, no weights)",
                _constituents_without_weights(client, index),
            )
    if cons.empty:
        _write_log_csv(report)
        CONSOLE.print("[bold red]Could not obtain the constituent list; aborting.")
        raise typer.Exit(code=1)

    codes = cons["代码"].tolist()
    exchange_series = cons.get("交易所", pd.Series([""] * len(codes)))
    exchanges = dict(zip(cons["代码"], exchange_series, strict=True))
    CONSOLE.print(f"[green]✓[/green] {len(codes)} constituents")

    # -- 2. quotes -------------------------------------------------------
    with CONSOLE.status("[bold]Fetching real-time quotes..."):
        quotes = run_step(
            report, "Real-time quotes (batched)", ds.fetch_quotes, client, codes, exchanges
        )

    # -- 3. valuation ----------------------------------------------------
    with CONSOLE.status("[bold]Fetching valuation data..."):
        valuation = run_step(
            report, "Valuation table (market-wide)", ds.fetch_valuation_market, client
        )
        if valuation.empty:
            # Degradation A: one request per company, only when the market-wide table is down
            valuation = run_step(
                report,
                "Valuation (degraded, per company)",
                ds.fetch_valuation_per_stock,
                client,
                codes,
            )
        if valuation.empty and not quotes.empty:
            # Degradation B: derive the ratios from the earnings reports (needs market caps)
            valuation = run_step(
                report,
                "Valuation (derived from earnings reports)",
                ds.derive_pe_from_reports,
                client,
                codes,
                _market_caps(quotes),
                ds.latest_report_period(),
            )

    # -- 4. earnings reports ---------------------------------------------
    with CONSOLE.status("[bold]Fetching earnings reports..."):
        period = ds.latest_report_period()
        yjbb = run_step(report, f"Earnings report {period}", ds.fetch_yjbb, client, period)
        previous = ds.previous_report_period(period)
        if yjbb.empty:
            yjbb = run_step(
                report, f"Earnings report {previous} (degraded)", ds.fetch_yjbb, client, previous
            )
        else:
            # Fill in the companies that have not disclosed yet
            yjbb_prev = run_step(
                report, f"Earnings report {previous} (fill-in)", ds.fetch_yjbb, client, previous
            )
            if not yjbb_prev.empty:
                yjbb = pd.concat([yjbb, yjbb_prev], ignore_index=True)
                yjbb = yjbb.drop_duplicates(subset=["代码"], keep="first")

    # -- 5. merge and export ---------------------------------------------
    with CONSOLE.status("[bold]Assembling the fact table..."):
        df_out = merge_data(cons, quotes, valuation, yjbb)

    stats = client.stats()
    report.add(
        "Request statistics",
        "done",
        0,
        time.time() - started,
        f"{stats['requests_made']} requests, {stats['cache_hits']} cache hits, "
        f"{stats['rate_limits']} rate limits, {stats['waited_seconds']}s waiting",
    )

    output_path = output or Path(f"index_{index}_export_{datetime.now():%Y%m%d}.xlsx")
    _write_workbook(df_out, report, output_path)

    _print_summary(df_out, report, output_path)

    missing = df_out[["市盈率(TTM)", "市净率", "ROE(%)"]].isna().sum().to_dict()
    if any(missing.values()):
        CONSOLE.print(
            f"[yellow]Some fields are missing:[/yellow] {missing} -- see the fetch log sheet."
        )


def _constituents_without_weights(client: AkshareClient, index: str):
    def _fetch() -> pd.DataFrame:
        df = client.call_dataframe(
            ak.index_stock_cons_csindex,
            symbol=index,
            ttl=24 * 3600,
            label="Constituent list",
            host=ds_indices.CSINDEX_HOST,
        )
        df = df.rename(columns={"成分券代码": "代码", "成分券名称": "股票名称"})
        df["代码"] = df["代码"].astype(str).str.zfill(6)
        df["持仓占比(%)"] = None
        return df[["代码", "股票名称", "交易所", "持仓占比(%)"]]

    return _fetch


def _market_caps(quotes: pd.DataFrame) -> dict[str, float]:
    series = quotes.get("总市值_行情")
    if series is None:
        return {}
    return dict(zip(quotes["代码"], pd.to_numeric(series, errors="coerce"), strict=True))


def _write_workbook(df_out: pd.DataFrame, report: FetchReport, path: Path) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df_out.to_excel(writer, sheet_name="Constituents", index=False)
        report.to_frame().to_excel(writer, sheet_name="Fetch log", index=False)
        for sheet in writer.sheets.values():
            for column in sheet.columns:
                width = max((len(str(cell.value)) for cell in column if cell.value), default=10)
                sheet.column_dimensions[column[0].column_letter].width = min(width * 1.3, 30)


def _write_log_csv(report: FetchReport) -> None:
    path = Path(f"fetch_log_{datetime.now():%Y%m%d_%H%M%S}.csv")
    report.to_frame().to_csv(path, index=False, encoding="utf-8-sig")
    LOG.error("Fetch log written to %s", path)


def _print_summary(df_out: pd.DataFrame, report: FetchReport, path: Path) -> None:
    CONSOLE.print(f"\n[bold green]✓[/bold green] {len(df_out)} records written to {path}")

    log = Table(title="Fetch log", title_justify="left")
    log.add_column("source")
    log.add_column("status")
    log.add_column("rows", justify="right")
    log.add_column("seconds", justify="right")
    log.add_column("note")
    for row in report.to_frame().to_dict("records"):
        status = row["状态"]
        colour = "green" if status in ("成功", "完成") else "red"
        log.add_row(
            row["数据源"],
            f"[{colour}]{status}[/{colour}]",
            str(row["记录数"]),
            f"{row['耗时(秒)']:.1f}",
            row["备注"],
        )
    CONSOLE.print(log)

    preview = Table(title="Preview", title_justify="left")
    for column in df_out.columns:
        preview.add_column(column, overflow="fold")
    for _, row in df_out.head(5).iterrows():
        preview.add_row(*["" if pd.isna(v) else str(v) for v in row.tolist()])
    CONSOLE.print(preview)


if __name__ == "__main__":
    app()
