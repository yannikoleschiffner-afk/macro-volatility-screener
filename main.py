#!/usr/bin/env python3
"""Macro-Driven Volatility Arbitrage System — CLI Entry Point.

An autonomous volatility arbitrage screener that fuses Yang-Zhang realized
volatility estimation, HAR-RV forecasting, and Federal Reserve Net Liquidity
regime filtering to identify mathematically mispriced warrants for Trade Republic.
"""
import argparse
import os
import sys
import time
from datetime import datetime

# Force UTF-8 output on Windows to handle Unicode characters
if sys.platform == 'win32':
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from config import (
    FRED_API_KEY, DEFAULT_TICKERS, MAX_RISK_PER_TRADE,
    DTE_MIN, DTE_MAX, YZ_WINDOW, HAR_FORECAST_HORIZON,
    VRP_ZSCORE_THRESHOLD, VRP_CHEAP_THRESHOLD,
)
from data.ingestion import fetch_ohlc, fetch_options_chain, fetch_current_price, fetch_macro_data
from math_engine.volatility import yang_zhang_estimator, har_rv_forecast, calculate_vrp
from math_engine.macro import calculate_net_liquidity, scissors_factor_oscillator
from strategy.screener import WarrantScreener, format_action_emoji

def parse_args() -> argparse.Namespace:
    """Parses command-line arguments."""
    parser = argparse.ArgumentParser(description="Volatility Arbitrage Screener")
    parser.add_argument('--tickers', type=str, default=",".join(DEFAULT_TICKERS), help="Comma-separated list of tickers")
    parser.add_argument('--max-risk', type=float, default=MAX_RISK_PER_TRADE, help="Max risk per trade in EUR")
    parser.add_argument('--dte-min', type=int, default=DTE_MIN, help="Minimum days to expiration")
    parser.add_argument('--dte-max', type=int, default=DTE_MAX, help="Maximum days to expiration")
    return parser.parse_args()

def run_analysis(args) -> None:
    """Main orchestration function to run the arbitrage analysis."""
    console = Console()
    
    if not FRED_API_KEY:
        console.print("[bold red]Error:[/bold red] FRED_API_KEY is not set in config.")
        sys.exit(1)
        
    tickers = [t.strip().upper() for t in args.tickers.split(',') if t.strip()]
    
    console.print(Panel(Text(f"Macro-Driven Volatility Arbitrage System\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", justify="center", style="bold cyan"), box=box.ROUNDED))
    
    with console.status("[bold green]Fetching macroeconomic telemetry...") as status:
        try:
            macro_raw = fetch_macro_data(FRED_API_KEY)
            net_liq_series = calculate_net_liquidity(
                macro_raw['walcl'], macro_raw['tga'], macro_raw['rrp']
            )
            # Use SPY as the market benchmark for the Scissors Factor
            spy_ohlc = fetch_ohlc('SPY')
            regime_data_global = scissors_factor_oscillator(
                net_liq_series, spy_ohlc['Close']
            )
            if not regime_data_global:
                console.print("[bold yellow]Warning: Could not compute macro regime (insufficient data).[/bold yellow]")
                regime_data_global = {'regime': 'Neutral', 'delta': 0.0, 'liq_roc': 0.0, 'asset_roc': 0.0, 'net_liquidity': 0.0}
            console.print("[green]✓ Macro data fetched and net liquidity computed.[/green]")
        except Exception as e:
            console.print(f"[bold red]Fatal error during macro data fetch:[/bold red] {e}")
            sys.exit(1)

    results = []

    for ticker in tickers:
        with console.status(f"[bold yellow]Analyzing {ticker}...") as status:
            try:
                # 1. Fetch OHLC and compute Yang-Zhang volatility
                ohlc = fetch_ohlc(ticker)
                yz_vol = yang_zhang_estimator(ohlc, window=YZ_WINDOW)

                # 2. Forecast realized volatility via HAR-RV
                har_result = har_rv_forecast(yz_vol, forecast_horizon=HAR_FORECAST_HORIZON)
                if not har_result:
                    console.print(f"[yellow]⚠ {ticker}: HAR-RV model failed to fit, skipping.[/yellow]")
                    continue
                forecast_vol = har_result['forecast_vol']

                # 3. Fetch options chain for IV surface
                options_chain = fetch_options_chain(ticker, dte_min=args.dte_min, dte_max=args.dte_max)

                # 4. Calculate VRP
                if options_chain.empty:
                    console.print(f"[yellow]⚠ {ticker}: No valid options data, skipping.[/yellow]")
                    continue
                vrp_data = calculate_vrp(options_chain, forecast_vol, yz_vol)
                if not vrp_data:
                    console.print(f"[yellow]⚠ {ticker}: VRP calculation failed, skipping.[/yellow]")
                    continue

                # 5. Current price
                current_price = fetch_current_price(ticker)

                # 6. Run screener (uses global regime from SPY benchmark)
                screener = WarrantScreener(
                    ticker=ticker,
                    current_price=current_price,
                    options_df=options_chain,
                    vrp_data=vrp_data,
                    regime_data=regime_data_global,
                    max_risk=args.max_risk
                )
                res = screener.screen()

                # Attach YZ RV for the vol dashboard table
                yz_latest = float(yz_vol.dropna().iloc[-1]) if not yz_vol.dropna().empty else 0.0
                res['yz_vol'] = yz_latest
                res['r_squared'] = har_result.get('r_squared', 0.0)

                results.append((ticker, res, regime_data_global))
                console.print(f"[green]✓ {ticker} analysis complete.[/green]")

            except Exception as e:
                console.print(f"[yellow]⚠ Failed to analyze {ticker}: {e}[/yellow]")
                continue

    # Table 1: Macroeconomic Telemetry
    macro_table = Table(title="Macroeconomic Telemetry", box=box.ROUNDED)
    macro_table.add_column("Metric", style="cyan")
    macro_table.add_column("Value", style="magenta")

    # Net liquidity from the Series
    latest_net_liq = float(net_liq_series.iloc[-1]) if not net_liq_series.empty else 0.0
    fed_liq_trillions = latest_net_liq / 1e6  # FRED reports in millions
    liq_roc = regime_data_global.get('liq_roc', 0.0)

    macro_table.add_row("Fed Net Liquidity", f"${fed_liq_trillions:.2f} T")
    macro_table.add_row("Net Liquidity 90d RoC", f"{liq_roc * 100:.1f}%")

    if regime_data_global:
        regime = regime_data_global.get('regime', 'Neutral')
        regime_color = "green" if regime == "Supportive" else "yellow" if regime == "Neutral" else "red"
        macro_table.add_row("Macro Regime", f"[{regime_color}]{regime}[/{regime_color}]")
        macro_table.add_row("Scissors Factor Delta", f"{regime_data_global.get('delta', 0.0):.4f}")
        macro_table.add_row("Asset 90d RoC", f"{regime_data_global.get('asset_roc', 0.0) * 100:.1f}%")

    console.print(macro_table)
    
    if not results:
        console.print("\n[bold yellow]No tickers could be analyzed successfully.[/bold yellow]")
        console.print("[dim]Check your internet connection and API key, or try fewer tickers.[/dim]")
        return

    # Table 2: Volatility Dashboard
    vol_table = Table(title="Volatility Dashboard", box=box.ROUNDED)
    vol_table.add_column("Ticker", style="cyan")
    vol_table.add_column("Price", justify="right")
    vol_table.add_column("YZ RV (30d)", justify="right")
    vol_table.add_column("HAR-RV Forecast", justify="right")
    vol_table.add_column("Market IV", justify="right")
    vol_table.add_column("VRP", justify="right")
    vol_table.add_column("Z-Score", justify="right")
    
    for ticker, res, _ in results:
        z = res.get('edge_score', 0.0)
        z_color = "green" if z < -0.5 else "red" if z > 1.5 else "yellow"
        
        yz_val = res.get('yz_vol', 0.0)
        if isinstance(yz_val, (int, float)):
            yz_str = f"{yz_val * 100:.1f}%"
        else:
            yz_str = "N/A"
            
        vol_table.add_row(
            ticker,
            f"${res['current_price']:.2f}",
            yz_str,
            f"{res.get('rv_forecast', 0.0) * 100:.1f}%",
            f"{res.get('iv', 0.0) * 100:.1f}%",
            f"{res.get('vrp', 0.0) * 100:.1f}%",
            f"[{z_color}]{z:.2f}[/{z_color}]"
        )
        
    console.print(vol_table)
    
    # Table 3: Warrant Recommendations
    rec_table = Table(title="Warrant Recommendations", box=box.ROUNDED)
    rec_table.add_column("#", justify="right")
    rec_table.add_column("Ticker", style="cyan")
    rec_table.add_column("Action")
    rec_table.add_column("Direction")
    rec_table.add_column("Strike Zone")
    rec_table.add_column("Expiry Range")
    rec_table.add_column("Edge", justify="right")
    rec_table.add_column("Est. PoP", justify="right")
    rec_table.add_column("Reason")
    
    idx = 1
    for ticker, res, _ in results:
        action = res['action']
        emoji = format_action_emoji(action)
        
        style = ""
        if action == "BUY_CALL":
            style = "green"
        elif action == "BUY_PUT":
            style = "red"
        elif action == "CAUTION":
            style = "yellow"
        else:
            style = "dim"
            
        direction = res.get('direction', 'N/A')
        
        # Non-actionable signals: no strike/expiry info
        if action in ("WAIT", "NO_TRADE", "CAUTION") or res.get('target_strike_low') is None:
            edge_str = f"{res['edge_score']:.2f}" if isinstance(res.get('edge_score'), (int, float)) else "-"
            rec_table.add_row(
                str(idx),
                f"[{style}]{ticker}[/{style}]",
                f"[{style}]{emoji} {action}[/{style}]",
                f"[{style}]{direction}[/{style}]",
                f"[{style}]-[/{style}]",
                f"[{style}]-[/{style}]",
                f"[{style}]{edge_str}[/{style}]",
                f"[{style}]-[/{style}]",
                f"[{style}]{res['reason']}[/{style}]"
            )
        else:
            sz = f"${res['target_strike_low']:.2f} - ${res['target_strike_high']:.2f}"
            ex = f"{res['target_dte_min']} - {res['target_dte_max']}d"
            edge = f"{res['edge_score']:.2f}"
            pop = f"{res['estimated_pop'] * 100:.1f}%" if res.get('estimated_pop') else "-"
            
            rec_table.add_row(
                str(idx),
                f"[{style}]{ticker}[/{style}]",
                f"[{style}]{emoji} {action}[/{style}]",
                f"[{style}]{direction}[/{style}]",
                f"[{style}]{sz}[/{style}]",
                f"[{style}]{ex}[/{style}]",
                f"[{style}]{edge}[/{style}]",
                f"[{style}]{pop}[/{style}]",
                f"[{style}]{res['reason']}[/{style}]"
            )
        idx += 1
        
    console.print(rec_table)
    
    console.print(Panel("To execute: Open Trade Republic → Search → Derivatives → Select underlying → Filter by Call/Put, Strike, Expiry", style="bold cyan", box=box.ROUNDED))
    console.print("[dim]Disclaimer: This system is for educational purposes only. Not financial advice.[/dim]")

if __name__ == '__main__':
    args = parse_args()
    try:
        run_analysis(args)
    except KeyboardInterrupt:
        Console().print('\n[yellow]Interrupted by user.[/yellow]')
        sys.exit(0)
    except Exception as e:
        Console().print(f'\n[bold red]Fatal error:[/bold red] {e}')
        sys.exit(1)
