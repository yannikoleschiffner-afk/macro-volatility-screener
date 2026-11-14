import pandas as pd

try:
    from config import SUPPORTIVE_DELTA, DIVERGENT_DELTA, SCISSORS_LOOKBACK
except ImportError:
    SUPPORTIVE_DELTA = 0.02
    DIVERGENT_DELTA = -0.05
    SCISSORS_LOOKBACK = 90

def calculate_net_liquidity(walcl: pd.Series, tga: pd.Series, rrp: pd.Series) -> pd.Series:
    """
    Calculates net liquidity.
    
    Args:
        walcl: WALCL series.
        tga: TGA series.
        rrp: RRP series.
        
    Returns:
        Net liquidity series.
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
    Computes scissors factor oscillator regime.
    
    Args:
        net_liquidity: Net liquidity series.
        asset_prices: Asset prices series.
        lookback: Rolling lookback period.
        
    Returns:
        Dictionary with regime and related metrics.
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
