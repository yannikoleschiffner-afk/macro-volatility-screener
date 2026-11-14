# Macro Volatility Screener

A command-line screener that looks for **mispriced options volatility** and only acts when the **macro liquidity regime** supports the trade. It produces long-call or long-put ideas sized for a small retail account (built for warrants on Trade Republic).

## How it works

1. **Realised volatility:** a [Yang–Zhang](https://www.jstor.org/stable/10.1086/209650) estimator on daily OHLC data. It uses overnight, open-to-close and Rogers–Satchell components, so it is robust to opening gaps and drift.
2. **Volatility forecast:** a **HAR-RV** model (Corsi, 2009) that regresses future realised volatility on daily, weekly and monthly components and forecasts over 22 trading days.
3. **Volatility risk premium (VRP):** market implied volatility from the option chain minus the forecast. It is expressed as a **z-score** against its own recent history.
4. **Macro regime:** Fed **net liquidity** = Fed balance sheet (WALCL) − Treasury General Account − reverse repo, from FRED. A "scissors" oscillator compares its rate of change with the asset's to classify the regime as *Supportive*, *Neutral* or *Divergent*.
5. **Decision:** regime × VRP z-score → `BUY_CALL`, `BUY_PUT`, `WAIT` or `NO_TRADE`, with a strike zone, an expiry window (14–90 days), an estimated probability of profit and a risk cap per trade.

## Example

```
$ python main.py --tickers AAPL,SPY
│ Ticker │   Price │ YZ RV (30d) │ HAR-RV Forecast │ Market IV │  VRP │ Z-Score │
│ AAPL   │ $356.27 │       29.0% │           28.9% │     32.2% │ 3.3% │    1.16 │
│ SPY    │ $754.37 │       14.9% │           15.1% │     19.6% │ 4.6% │    2.77 │
→ WAIT: no clear macro edge in the current regime, stand aside
```

## Layout

| Path | Contents |
|---|---|
| `math_engine/volatility.py` | Yang–Zhang estimator, HAR-RV forecast, VRP z-score |
| `math_engine/macro.py` | Net liquidity and the scissors-factor regime oscillator |
| `data/ingestion.py` | yfinance OHLC and option chains, FRED series, with retries and backoff |
| `strategy/screener.py` | Decision rules and trade construction |
| `config.py` | Thresholds, risk limits, ticker universe |

## Running

```bash
pip install -r requirements.txt
cp .env.example .env   # add a free FRED API key: https://fred.stlouisfed.org/docs/api/api_key.html
python main.py --tickers AAPL,MSFT,SPY --max-risk 100
```

Educational project, not investment advice.

## Stack

Python · pandas · NumPy · statsmodels · yfinance · FRED API · rich
