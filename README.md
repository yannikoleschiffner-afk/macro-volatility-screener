<!-- header:start: banner and badges are generated; edit the generator, not this block -->
<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
  <img alt="Macro volatility screener. Implied volatility against a 22-day HAR forecast, gated by Fed net liquidity. A 44-day axis with three nested brackets for the HAR-RV regressors the code builds from daily realised variance (daily 1 day, weekly 5-day mean, monthly 22-day mean) ending today, a bracket for the forecast target, the mean daily variance over the next 22 trading days, and the net-liquidity identity NL = WALCL − TGA − RRP with FRED series WALCL, WTREGEN and RRPONTSYD." src=".github/assets/banner-light.svg" width="100%">
</picture>
</p>

<p>
<img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-4b4842?style=flat-square&labelColor=1c1b19">
</p>
<!-- CI badge, off until .github/workflows/tests.yml has had a green run on GitHub; then show it (at most three badges in the row):
<a href="https://github.com/yannikoleschiffner-afk/macro-volatility-screener/actions/workflows/tests.yml"><img alt="check: tests.yml" src="https://img.shields.io/github/actions/workflow/status/yannikoleschiffner-afk/macro-volatility-screener/tests.yml?style=flat-square&labelColor=1c1b19&label=check"></a>
-->
<!-- header:end -->

A command-line screener that looks for **mispriced options volatility** and only acts when the **macro liquidity regime** supports the trade. It produces long-call or long-put ideas (built for warrants on Trade Republic), using listed US option chains as the implied-volatility reference.

## How it works

```mermaid
flowchart TD
    subgraph ING["data/ingestion.py"]
        OHLC["Daily OHLC, 2 years (yfinance)"]
        OPT["Option chains, 14–90 days, liquidity filters (yfinance)"]
        FRED["WALCL, WTREGEN, RRPONTSYD (FRED)"]
        SPY["SPY daily closes (yfinance)"]
    end
    subgraph VOL["math_engine/volatility.py"]
        YZ["Yang–Zhang volatility, 30-day window"]
        DV["Daily range-based variance"]
        HAR["HAR forecast, next 22 trading days"]
        IV["Market IV: median, strikes within ±5% of spot"]
        VRP["Scaled VRP: (IV − forecast) / std of recent YZ"]
    end
    subgraph MAC["math_engine/macro.py"]
        NL["Net liquidity, USD millions"]
        REG["Regime: 90-observation RoC, liquidity minus SPY"]
    end
    OHLC --> YZ
    OHLC --> DV --> HAR --> VRP
    OPT --> IV --> VRP
    YZ --> VRP
    FRED --> NL --> REG
    SPY --> REG
    VRP --> RULE["Rule table (strategy/screener.py)"]
    REG --> RULE
    RULE --> OUT["Terminal tables (main.py)"]
```

1. **Realised volatility:** a [Yang–Zhang](https://doi.org/10.1086/209650) estimator on daily OHLC data over a 30-day window, annualised with 252 trading days. It uses overnight, open-to-close and Rogers–Satchell components, so it is robust to opening gaps and drift.
2. **Volatility forecast:** a **HAR** model (Corsi, 2009) on a daily range-based variance (squared overnight return plus the Rogers–Satchell term). It regresses the average daily variance over the next 22 trading days on the latest daily value and its 5-day and 22-day averages, and gives an annualised 22-day forecast. Standard errors are Newey–West, because the 22-day targets overlap.
3. **Volatility risk premium (VRP):** market implied volatility minus the forecast. Market IV is the median implied volatility of calls and puts with strikes within ±5% of the spot price, over expiries of 14–90 days, after liquidity filters (bid–ask spread at most 15% of mid, open interest at least 10, volume at least 1, IV between 0 and 500%). If no contract falls in the ±5% band, all strikes are used and the program prints a warning. The VRP is then divided by the standard deviation of the 30-day Yang–Zhang volatility over the last 30 trading days. This **scaled VRP** is not a z-score against the VRP's own history: the option chain only gives today's implied volatility.
4. **Macro regime:** Fed **net liquidity** = Fed balance sheet (WALCL) − Treasury General Account (WTREGEN) − overnight reverse repo (RRPONTSYD), from FRED, in millions of US dollars (FRED publishes RRPONTSYD in billions, so it is converted first). A "scissors" oscillator compares the rate of change of net liquidity over the last 90 observations with that of SPY, used as the market benchmark. The regime is *Supportive* if the difference is above +0.02, *Divergent* if it is below −0.05 and *Neutral* otherwise. The same regime applies to every ticker.
5. **Decision:** regime × scaled VRP gives one of five labels.

   | Regime | Scaled VRP below −0.5 | −0.5 to 1.5 | Above 1.5 |
   |---|---|---|---|
   | Supportive | `BUY_CALL` | `BUY_CALL` | `NO_TRADE` |
   | Neutral | `WAIT` | `WAIT` | `WAIT` |
   | Divergent | `BUY_PUT` | `BUY_PUT` | `CAUTION` |

   If the scaled VRP cannot be computed, the label is `WAIT`. For `BUY_CALL` and `BUY_PUT` the output adds a strike zone (spot to +5% for calls, −5% to spot for puts), an expiry window (14–90 days by default) and a heuristic ranking score between 0.20 and 0.80. The score starts at 0.45 for calls and 0.40 for puts, rises when the scaled VRP is negative, falls when it is positive, and adds a fixed regime bonus (+0.05 for calls, +0.08 for puts). It is a hand-set rule, not a probability of profit.

## Example

The Volatility Dashboard for `--tickers AAPL,SPY`, computed on 14 December 2026 from Yahoo Finance data to the close of 11 December 2026 (the macro-regime and recommendation tables are not shown):

```
                                  Volatility Dashboard
┌────────┬─────────┬─────────────┬────────────────────┬───────────┬───────┬────────────┐
│ Ticker │   Price │ YZ RV (30d) │ HAR Forecast (22d) │ Market IV │   VRP │ Scaled VRP │
├────────┼─────────┼─────────────┼────────────────────┼───────────┼───────┼────────────┤
│ AAPL   │ $338.65 │       29.6% │              28.5% │     25.7% │ -2.8% │      -1.95 │
│ SPY    │ $705.29 │       25.8% │              18.9% │     19.9% │  0.9% │       0.16 │
└────────┴─────────┴─────────────┴────────────────────┴───────────┴───────┴────────────┘
```

## Validation

`python -m pytest` runs an offline test suite on synthetic data (no network, no API key):

- The Yang–Zhang weight matches the paper, k = 0.34 / (1.34 + (n + 1)/(n − 1)), about 0.141 for a 30-day window. On simulated prices with a known 20% volatility, the estimator's average is within half a volatility point of it.
- The daily variance proxy is close to the true daily variance on simulated prices, and the HAR target is the mean of the next 22 days (checked exactly on a deterministic series).
- The reverse-repo series is converted from billions to millions before net liquidity is computed.
- Market IV uses near-the-money strikes when the spot price is known, and the scaled VRP is missing when there is too little history.
- The regime classification and the full rule table, including `CAUTION` and the missing-data case.

The simulated prices draw each day's high and low from the exact Brownian-bridge distributions of the maximum and the minimum between grid points, so the Rogers–Satchell and Yang–Zhang estimators are tested without discretisation bias.

## Limitations

- Listed US option implied volatility stands in for how issuers price warrants. Warrant prices themselves are not read.
- Implied volatilities are the values Yahoo Finance reports in the option chain. They are not recomputed here and may lag for thinly traded contracts.
- The horizons differ: the forecast covers the next 22 trading days, while market IV is a median across expiries of 14 to 90 calendar days.
- Net liquidity is a heuristic indicator of Fed balance-sheet conditions, not a causal model, and one regime benchmarked on SPY is applied to every ticker.
- The thresholds (scaled VRP 1.5 and −0.5, regime +0.02 and −0.05) are hand-set. The screener has not been backtested.

## Layout

| Path | Contents |
|---|---|
| `main.py` | Command-line entry point and output tables |
| `math_engine/volatility.py` | Yang–Zhang estimator, daily variance proxy, HAR forecast, scaled VRP |
| `math_engine/macro.py` | Net liquidity and the scissors-factor regime oscillator |
| `data/ingestion.py` | yfinance OHLC and option chains, FRED series, with retries and backoff |
| `strategy/screener.py` | Rule table, strike zone and heuristic score |
| `config.py` | Thresholds, data filters, ticker universe |
| `tests/` | Offline tests on synthetic data |

## Running

Requires Python 3.10 or later and a free [FRED API key](https://fred.stlouisfed.org/docs/api/api_key.html).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
# edit .env and set FRED_API_KEY
python main.py --tickers AAPL,MSFT,SPY --max-risk 100
```

`FRED_API_KEY` can also be set as an environment variable. Without `--tickers`, the screener runs the 22 US stocks and ETFs listed in `config.py`.

| Option | Default | Effect |
|---|---|---|
| `--tickers` | universe in `config.py` | Comma-separated tickers |
| `--max-risk` | 100 | Budget per position in EUR, printed with the results. No position sizing is computed. |
| `--dte-min`, `--dte-max` | 14, 90 | Expiry window in calendar days, for the implied-volatility median and the suggested expiry range |

To run the tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Educational project, not investment advice.

## References

- Corsi, F. (2009). A simple approximate long-memory model of realized volatility. *Journal of Financial Econometrics*, 7(2), 174–196. [doi:10.1093/jjfinec/nbp001](https://doi.org/10.1093/jjfinec/nbp001)
- Yang, D. and Zhang, Q. (2000). Drift-independent volatility estimation based on high, low, open, and close prices. *Journal of Business*, 73(3), 477–492. [doi:10.1086/209650](https://doi.org/10.1086/209650)

## Stack

Python · pandas · NumPy · statsmodels · yfinance · FRED API · rich
