"""Fed net liquidity and the scissors-factor regime oscillator."""
import pandas as pd

try:
    from config import SUPPORTIVE_DELTA, DIVERGENT_DELTA, SCISSORS_LOOKBACK
except ImportError:
    SUPPORTIVE_DELTA = 0.02
    DIVERGENT_DELTA = -0.05
    SCISSORS_LOOKBACK = 90

def calculate_net_liquidity(walcl: pd.Series, tga: pd.Series, rrp: pd.Series) -> pd.Series:
    """
    Calculates Fed net liquidity = WALCL - TGA - RRP.

    All three inputs must be in the same units. data.ingestion.fetch_macro_data
    returns them in millions of US dollars (RRPONTSYD is converted from billions).
    The series are aligned on the union of their dates and forward-filled, so
    the weekly WALCL and WTREGEN values carry over to the daily RRP dates.

    Args:
        walcl: Fed total assets (WALCL), millions of USD.
        tga: Treasury General Account (WTREGEN), millions of USD.
        rrp: Overnight reverse repo (RRPONTSYD), millions of USD.

    Returns:
        Net liquidity series in millions of USD.
    """
    # Strip timezone info if present for consistent alignment
    w = walcl.copy()
    t = tga.copy()
    r = rrp.copy()
    for s in [w, t, r]:
        if hasattr(s.index, 'tz') and s.index.tz is not None:
            s.index = s.index.tz_localize(None)

    df = pd.DataFrame({
        'WALCL': w,
        'TGA': t,
        'RRP': r
    })
    
    df = df.ffill().dropna()
    net_liquidity = df['WALCL'] - df['TGA'] - df['RRP']
    return net_liquidity

def scissors_factor_oscillator(net_liquidity: pd.Series, asset_prices: pd.Series, lookback: int = None) -> dict:
    """
    Computes the scissors-factor regime.

    The rate of change of net liquidity over the last `lookback` observations is
    compared with that of a benchmark price series (main.py passes SPY closes):
    delta = liquidity RoC - benchmark RoC. Supportive if delta > SUPPORTIVE_DELTA,
    Divergent if delta < DIVERGENT_DELTA, otherwise Neutral.

    Args:
        net_liquidity: Net liquidity series.
        asset_prices: Benchmark price series.
        lookback: Number of aligned observations for the rate of change.

    Returns:
        Dictionary with regime and related metrics (empty if too little data).
    """
    if lookback is None:
        lookback = SCISSORS_LOOKBACK
        
    # Normalize timezones — FRED is tz-naive, yfinance is tz-aware
    liq = net_liquidity.copy()
    asset = asset_prices.copy()
    if hasattr(liq.index, 'tz') and liq.index.tz is not None:
        liq.index = liq.index.tz_localize(None)
    if hasattr(asset.index, 'tz') and asset.index.tz is not None:
        asset.index = asset.index.tz_localize(None)

    # Align by index
    df = pd.DataFrame({
        'liquidity': liq,
        'asset': asset
    }).ffill().dropna()
    
    if len(df) <= lookback:
        return {}
        
    liq_roc = (df['liquidity'].iloc[-1] - df['liquidity'].iloc[-1 - lookback]) / df['liquidity'].iloc[-1 - lookback]
    asset_roc = (df['asset'].iloc[-1] - df['asset'].iloc[-1 - lookback]) / df['asset'].iloc[-1 - lookback]
    
    delta = liq_roc - asset_roc
    
    if delta > SUPPORTIVE_DELTA:
        regime = 'Supportive'
    elif delta < DIVERGENT_DELTA:
        regime = 'Divergent'
    else:
        regime = 'Neutral'
        
    return {
        'regime': regime,
        'delta': float(delta),
        'liq_roc': float(liq_roc),
        'asset_roc': float(asset_roc),
        'net_liquidity': float(df['liquidity'].iloc[-1])
    }
