"""Central configuration for the Macro Volatility Screener."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
load_dotenv(Path(__file__).parent / '.env')

# --- API Keys ---
FRED_API_KEY: str = os.getenv('FRED_API_KEY', '')

# --- Position budget ---
MAX_RISK_PER_TRADE: float = 100.0  # EUR budget per position, shown in the output (no sizing is computed)

# --- Scaled VRP thresholds (heuristic, not calibrated) ---
# The scaled VRP is (market IV - HAR forecast) / std of the 30-day Yang-Zhang
# volatility over the last 30 trading days. See math_engine/volatility.py.
VRP_RICH_THRESHOLD: float = 1.5  # Above this, options are treated as expensive
VRP_CHEAP_THRESHOLD: float = -0.5  # Below this, options are treated as cheap

# --- Data Parameters ---
OHLC_LOOKBACK_PERIOD: str = '2y'  # yfinance period string
DTE_MIN: int = 14  # Minimum calendar days to expiration for options
DTE_MAX: int = 90  # Maximum calendar days to expiration
YZ_WINDOW: int = 30  # Yang-Zhang rolling window (trading days)
HAR_FORECAST_HORIZON: int = 22  # Trading days averaged in the HAR forecast target

# --- Option chain filters ---
MAX_BID_ASK_SPREAD_PCT: float = 0.15  # 15% max bid-ask spread relative to mid
MIN_OPEN_INTEREST: int = 10
MIN_VOLUME: int = 1
MAX_IV: float = 5.0  # 500% cap, a sanity filter for bad quotes
ATM_MONEYNESS_BAND: float = 0.05  # Market IV uses strikes within +/-5% of spot

# --- Macro Regime Thresholds ---
SUPPORTIVE_DELTA: float = 0.02  # Liquidity RoC - SPY RoC > this = Supportive
DIVERGENT_DELTA: float = -0.05  # Liquidity RoC - SPY RoC < this = Divergent
SCISSORS_LOOKBACK: int = 90  # Observations (roughly trading days) for rate of change

# --- Default Tickers ---
# Expanded list of high-liquidity stocks with active warrant markets on Trade Republic
DEFAULT_TICKERS: list[str] = [
    # US Mega-Cap Tech
    'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'NVDA', 'TSLA',
    # US Semiconductor
    'AMD', 'INTC', 'AVGO',
    # US Financials
    'JPM', 'GS', 'BAC',
    # US Consumer / Industrial
    'DIS', 'NKE', 'BA',
    # US Healthcare / Pharma
    'JNJ', 'PFE', 'UNH',
    # Major ETFs (for index-level VRP)
    'SPY', 'QQQ', 'IWM',
]
