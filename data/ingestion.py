"""Data ingestion: yfinance OHLC and option chains, FRED liquidity series."""
import time
import logging
from typing import Dict, Any, Callable

import pandas as pd
import yfinance as yf
from fredapi import Fred

from config import (
    MAX_BID_ASK_SPREAD_PCT,
    MIN_OPEN_INTEREST,
    MIN_VOLUME,
    MAX_IV,
    DTE_MIN,
    DTE_MAX,
    OHLC_LOOKBACK_PERIOD,
)

logger = logging.getLogger(__name__)

# FRED units: WALCL and WTREGEN are in millions of USD, RRPONTSYD in billions.
RRP_BILLIONS_TO_MILLIONS: float = 1_000.0

def retry_with_backoff(retries: int = 3, backoff_in_seconds: float = 1.0) -> Callable:
    """Decorator to retry a function with exponential backoff."""
    def decorator(func: Callable) -> Callable:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            x = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if x == retries:
                        logger.error(f"Failed after {retries} retries in {func.__name__}: {e}")
                        raise
                    sleep_time = backoff_in_seconds * (2 ** x)
                    logger.warning(f"Error in {func.__name__}: {e}. Retrying in {sleep_time} seconds...")
                    time.sleep(sleep_time)
                    x += 1
        return wrapper
    return decorator


@retry_with_backoff(retries=3)
def fetch_ohlc(ticker: str, period: str = OHLC_LOOKBACK_PERIOD) -> pd.DataFrame:
    """Fetch OHLC data for a given ticker.
    
    Args:
        ticker: The stock symbol to fetch.
        period: Time period to fetch data for.
        
    Returns:
        DataFrame with columns Open, High, Low, Close, Volume.
    """
    t = yf.Ticker(ticker)
    df = t.history(period=period, auto_adjust=True)
    if df.empty:
        raise ValueError(f"Empty dataframe returned for {ticker}")
    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_options_chain(ticker: str, dte_min: int = DTE_MIN, dte_max: int = DTE_MAX) -> pd.DataFrame:
    """Fetch options chain within DTE bounds, returning filtered combined dataframe.
    
    Args:
        ticker: The stock symbol to fetch options for.
        dte_min: Minimum days to expiration.
        dte_max: Maximum days to expiration.
        
    Returns:
        DataFrame containing all filtered valid option contracts.
    """
    t = yf.Ticker(ticker)
    try:
        expirations = t.options
    except Exception as e:
        logger.error(f"Could not fetch expirations for {ticker}: {e}")
        return pd.DataFrame()
        
    today = pd.Timestamp.now().normalize()
    valid_expirations = []
    
    for exp in expirations:
        try:
            exp_date = pd.Timestamp(exp).normalize()
            dte = (exp_date - today).days
            if dte_min <= dte <= dte_max:
                valid_expirations.append((exp, dte))
        except Exception:
            continue

    all_options = []

    for exp_str, dte in valid_expirations:
        try:
            @retry_with_backoff(retries=3)
            def _fetch_chain() -> Any:
                return t.option_chain(exp_str)
            
            chain = _fetch_chain()
            
            calls = chain.calls
            calls["option_type"] = "call"
            
            puts = chain.puts
            puts["option_type"] = "put"
            
            combined = pd.concat([calls, puts], ignore_index=True)
            if not combined.empty:
                combined["expiration"] = exp_str
                combined["dte"] = dte
                all_options.append(combined)
        except Exception as e:
            logger.warning(f"Failed to fetch or process chain for {ticker} at {exp_str}: {e}")
            
    if not all_options:
        return pd.DataFrame()

    df = pd.concat(all_options, ignore_index=True)
    if df.empty:
        return df

    # Data sanitization filters
    midpoint = (df["ask"] + df["bid"]) / 2
    spread_pct = (df["ask"] - df["bid"]) / midpoint.replace(0, pd.NA)
    
    spread_mask = spread_pct <= MAX_BID_ASK_SPREAD_PCT
    vol_oi_mask = (df["volume"] >= MIN_VOLUME) & (df["openInterest"] >= MIN_OPEN_INTEREST)
    iv_mask = (df["impliedVolatility"] > 0) & (df["impliedVolatility"] <= MAX_IV)

    valid_mask = spread_mask.fillna(False) & vol_oi_mask.fillna(False) & iv_mask.fillna(False)
    
    return df[valid_mask].reset_index(drop=True)


@retry_with_backoff(retries=3)
def fetch_current_price(ticker: str) -> float:
    """Fetch the latest close price for the ticker.
    
    Args:
        ticker: The stock symbol to fetch.
        
    Returns:
        The latest closing price as a float.
    """
    t = yf.Ticker(ticker)
    hist = t.history(period="1d", auto_adjust=True)
    if hist.empty:
        raise ValueError(f"No price data available for {ticker}")
    return float(hist["Close"].iloc[-1])


@retry_with_backoff(retries=3)
def fetch_macro_data(api_key: str) -> Dict[str, pd.Series]:
    """Fetch macroeconomic data from FRED.

    All three series are returned in millions of US dollars. FRED reports
    WALCL and WTREGEN in millions but RRPONTSYD in billions, so the reverse
    repo series is multiplied by 1,000 here.

    Args:
        api_key: FRED API key.

    Returns:
        Dictionary mapping indicator name to its pandas Series.
    """
    if not api_key:
        raise ValueError("FRED API key is not provided.")
    
    fred = Fred(api_key=api_key)
    start_date = (pd.Timestamp.now() - pd.DateOffset(years=5)).strftime("%Y-%m-%d")
    
    data = {}
    try:
        data["walcl"] = fred.get_series("WALCL", observation_start=start_date)
        data["tga"] = fred.get_series("WTREGEN", observation_start=start_date)
        # RRPONTSYD is published in billions; convert to millions to match the others.
        data["rrp"] = fred.get_series("RRPONTSYD", observation_start=start_date) * RRP_BILLIONS_TO_MILLIONS
    except Exception as e:
        logger.error(f"Error fetching FRED data: {e}")
        raise
        
    return data
