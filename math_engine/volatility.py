"""Realised volatility, HAR forecast and volatility risk premium."""
import numpy as np
import pandas as pd
import statsmodels.api as sm

TRADING_DAYS_PER_YEAR = 252


def yang_zhang_k(window: int) -> float:
    """Weight on the open-to-close variance in the Yang-Zhang estimator.

    k = 0.34 / (1.34 + (n + 1) / (n - 1)), from Yang and Zhang (2000), which
    minimises the variance of the estimator. For n = 30, k is about 0.141.
    """
    if window < 2:
        raise ValueError("window must be at least 2")
    return 0.34 / (1.34 + (window + 1) / (window - 1))


def yang_zhang_estimator(df: pd.DataFrame, window: int = 30) -> pd.Series:
    """
    Computes annualised Yang-Zhang volatility.

    Args:
        df: DataFrame with Open, High, Low, Close columns.
        window: Rolling window size.

    Returns:
        Series of annualised Yang-Zhang volatility.
    """
    # Log returns
    o = np.log(df['Open'] / df['Close'].shift(1))
    u = np.log(df['High'] / df['Open'])
    d = np.log(df['Low'] / df['Open'])
    c = np.log(df['Close'] / df['Open'])

    # Rolling component variances
    sigma2_oj = o.rolling(window=window).var()
    sigma2_oc = c.rolling(window=window).var()
    rs = u * (u - c) + d * (d - c)
    sigma2_rs = rs.rolling(window=window).mean()

    # sigma^2 = overnight + k * open-to-close + (1 - k) * Rogers-Satchell (Yang and Zhang, 2000)
    k = yang_zhang_k(window)
    sigma2_yz = sigma2_oj + k * sigma2_oc + (1 - k) * sigma2_rs

    # Annualise
    return np.sqrt(TRADING_DAYS_PER_YEAR * sigma2_yz)


def daily_range_variance(df: pd.DataFrame) -> pd.Series:
    """One-day realised variance proxy from daily OHLC.

    Squared overnight log return plus the Rogers-Satchell term for the trading
    session. For a driftless Brownian motion in continuous time, both parts are
    unbiased for their share of the day's variance, so the sum is a noisy daily
    variance proxy. It is the input to the HAR forecast.
    """
    o = np.log(df['Open'] / df['Close'].shift(1))
    u = np.log(df['High'] / df['Open'])
    d = np.log(df['Low'] / df['Open'])
    c = np.log(df['Close'] / df['Open'])
    return o ** 2 + u * (u - c) + d * (d - c)


def har_rv_forecast(daily_var: pd.Series, forecast_horizon: int = 22) -> dict:
    """
    HAR model of realised variance (Corsi, 2009) with a direct h-step target.

    Regresses the average daily variance over the next `forecast_horizon`
    trading days on the latest daily value and its 5-day and 22-day averages,
    then applies the fitted model to the latest observation. Standard errors
    are Newey-West (HAC) because the h-step targets overlap.

    Args:
        daily_var: Series of daily variance proxies (see daily_range_variance).
        forecast_horizon: Number of trading days averaged in the target.

    Returns:
        Dictionary with the annualised forecast volatility over the horizon,
        r_squared, coefficients and p_values. Empty if the model cannot be
        fitted or the forecast variance is not positive.
    """
    rv_d = daily_var.astype(float)
    rv_w = rv_d.rolling(window=5).mean()
    rv_m = rv_d.rolling(window=22).mean()

    # Target: mean of rv_d over t+1 ... t+h
    rv_target = rv_d.rolling(window=forecast_horizon).mean().shift(-forecast_horizon)

    reg_df = pd.DataFrame({
        'rv_target': rv_target,
        'daily': rv_d,
        'weekly': rv_w,
        'monthly': rv_m
    }).dropna()

    if len(reg_df) <= 10:
        return {}

    X = sm.add_constant(reg_df[['daily', 'weekly', 'monthly']])
    y = reg_df['rv_target']
    results = sm.OLS(endog=y, exog=X).fit(cov_type='HAC', cov_kwds={'maxlags': forecast_horizon})

    latest_X = pd.DataFrame({
        'const': [1.0],
        'daily': [rv_d.iloc[-1]],
        'weekly': [rv_w.iloc[-1]],
        'monthly': [rv_m.iloc[-1]],
    })
    pred_daily_var = float(results.predict(latest_X).iloc[0])
    if not np.isfinite(pred_daily_var) or pred_daily_var <= 0:
        return {}

    forecast_vol = np.sqrt(TRADING_DAYS_PER_YEAR * pred_daily_var)

    return {
        'forecast_vol': float(forecast_vol),
        'horizon': int(forecast_horizon),
        'r_squared': float(results.rsquared),
        'coefficients': {name: float(results.params.get(name, 0.0))
                         for name in ('const', 'daily', 'weekly', 'monthly')},
        'p_values': {name: float(results.pvalues.get(name, np.nan))
                     for name in ('const', 'daily', 'weekly', 'monthly')},
    }


def calculate_vrp(options_df: pd.DataFrame, forecast_vol: float, yz_series: pd.Series,
                  spot: float = None, lookback: int = 30, moneyness_band: float = 0.05) -> dict:
    """
    Calculate the volatility risk premium (VRP) and its scaled version.

    Market IV is the median implied volatility of contracts with strikes within
    +/- `moneyness_band` of `spot`. If no spot is given, or no contract falls in
    the band, the median across all strikes is used and `iv_scope` says so.

    The scaled VRP divides the VRP by the standard deviation of the Yang-Zhang
    volatility over the last `lookback` observations. It is not a z-score
    against the VRP's own history, which would need historical implied
    volatility.

    Args:
        options_df: DataFrame with options data.
        forecast_vol: Forecast volatility (annualised).
        yz_series: Historical Yang-Zhang volatility series.
        spot: Current price of the underlying.
        lookback: Window for the scaling standard deviation.
        moneyness_band: Half-width of the near-the-money strike band.

    Returns:
        Dictionary containing VRP metrics.
    """
    if 'impliedVolatility' not in options_df.columns:
        return {}

    iv_scope = 'all strikes'
    median_iv = options_df['impliedVolatility'].median()
    if spot is not None and spot > 0 and 'strike' in options_df.columns:
        mask = ((options_df['strike'] >= spot * (1 - moneyness_band)) &
                (options_df['strike'] <= spot * (1 + moneyness_band)))
        near_atm = options_df[mask]
        if len(near_atm) > 0:
            median_iv = near_atm['impliedVolatility'].median()
            iv_scope = 'near the money'

    vrp = median_iv - forecast_vol

    roll_std = yz_series.rolling(window=lookback).std().iloc[-1]
    if pd.isna(roll_std) or roll_std == 0:
        vrp_scaled = np.nan
    else:
        vrp_scaled = vrp / roll_std

    return {
        'vrp': float(vrp),
        'vrp_scaled': float(vrp_scaled),
        'iv': float(median_iv),
        'iv_scope': iv_scope,
        'rv_forecast': float(forecast_vol)
    }
