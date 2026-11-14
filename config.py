"""Central configuration for the Volatility Arbitrage System."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
load_dotenv(Path(__file__).parent / '.env')

# --- API Keys ---
FRED_API_KEY: str = os.getenv('FRED_API_KEY', '')

# --- Portfolio Constraints ---
MAX_CAPITAL: float = 1000.0  # EUR total portfolio
MAX_RISK_PER_TRADE: float = 100.0  # EUR max per warrant position

# --- VRP Thresholds ---
VRP_ZSCORE_THRESHOLD: float = 1.5  # Min Z-score to trigger overpriced signal
VRP_CHEAP_THRESHOLD: float = -0.5  # Z-score below which vol is considered cheap

# --- Data Parameters ---
OHLC_LOOKBACK_PERIOD: str = '2y'  # yfinance period string
DTE_MIN: int = 14  # Minimum days to expiration for options/warrants
DTE_MAX: int = 90  # Maximum days to expiration
YZ_WINDOW: int = 30  # Yang-Zhang rolling window
HAR_FORECAST_HORIZON: int = 22  # Trading days to forecast

# --- Data Filters ---
MAX_BID_ASK_SPREAD_PCT: float = 0.15  # 15% max bid-ask spread
MIN_OPEN_INTEREST: int = 10
MIN_VOLUME: int = 1
MAX_IV: float = 5.0  # 500% cap - mathematical impossibility filter

# --- Macro Regime Thresholds ---
SUPPORTIVE_DELTA: float = 0.02  # Liquidity RoC - Asset RoC > this = Supportive
DIVERGENT_DELTA: float = -0.05  # Liquidity RoC - Asset RoC < this = Divergent
SCISSORS_LOOKBACK: int = 90  # Trading days for rate-of-change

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
