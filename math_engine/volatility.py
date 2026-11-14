import numpy as np
import pandas as pd
import statsmodels.api as sm

def yang_zhang_estimator(df: pd.DataFrame, window: int = 30) -> pd.Series:
    """
    Computes annualized Yang-Zhang volatility.
    
    Args:
        df: DataFrame with Open, High, Low, Close columns.
        window: Rolling window size.
        
    Returns:
        Series of annualized Yang-Zhang volatility.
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
    
    # Optimal weighting factor
    k = 0.34 / (1.34 + 2.0 / (window - 1))
    
    # Yang-Zhang variance
    # sigma^2 = overnight + k * open-to-close + (1 - k) * Rogers-Satchell (Yang & Zhang, 2000, eq. 10)
    sigma2_yz = sigma2_oj + k * sigma2_oc + (1 - k) * sigma2_rs
    
    # Annualize
    sigma_yz = np.sqrt(252 * sigma2_yz)
    
    return sigma_yz

def har_rv_forecast(yz_series: pd.Series, forecast_horizon: int = 22) -> dict:
    """
    Heterogeneous Autoregressive model of Realized Volatility.
    
    Args:
        yz_series: Series of annualized Yang-Zhang volatility.
        forecast_horizon: Forecast horizon (default 22).
        
    Returns:
        Dictionary containing forecast, r_squared, coefficients, and p_values.
    """
    # De-annualize to daily variance
    rv_d = (yz_series ** 2) / 252
    
    # Rolling means
    rv_w = rv_d.rolling(window=5).mean()
    rv_m = rv_d.rolling(window=22).mean()
    
    # Target
    rv_next = rv_d.shift(-1)
    
    # Regression DataFrame
    reg_df = pd.DataFrame({
        'rv_next': rv_next,
        'daily': rv_d,
        'weekly': rv_w,
        'monthly': rv_m
    }).dropna()
    
    if len(reg_df) == 0:
        return {}
    
    X = reg_df[['daily', 'weekly', 'monthly']]
    y = reg_df['rv_next']
    
    # Add constant
    X_with_const = sm.add_constant(X)
    
    # Fit OLS
    model = sm.OLS(endog=y, exog=X_with_const)
    results = model.fit()
    
    # Latest observation
    latest_d = rv_d.iloc[-1]
    latest_w = rv_w.iloc[-1]
    latest_m = rv_m.iloc[-1]
    
    # Predict next day variance
    latest_X = pd.DataFrame({'const': [1.0], 'daily': [latest_d], 'weekly': [latest_w], 'monthly': [latest_m]})
    pred_daily_var = results.predict(latest_X).iloc[0]
    
    # Annualized forecasted volatility
    forecast_vol = np.sqrt(252 * pred_daily_var)
    
    return {
        'forecast_vol': float(forecast_vol),
        'r_squared': float(results.rsquared),
        'coefficients': {
            'const': float(results.params.get('const', 0.0)),
            'daily': float(results.params.get('daily', 0.0)),
            'weekly': float(results.params.get('weekly', 0.0)),
            'monthly': float(results.params.get('monthly', 0.0))
        },
        'p_values': {
            'const': float(results.pvalues.get('const', 0.0)),
            'daily': float(results.pvalues.get('daily', 0.0)),
            'weekly': float(results.pvalues.get('weekly', 0.0)),
            'monthly': float(results.pvalues.get('monthly', 0.0))
        }
    }

def calculate_vrp(options_df: pd.DataFrame, forecast_vol: float, yz_series: pd.Series, lookback: int = 30) -> dict:
    """
    Calculate the Volatility Risk Premium.
    
    Args:
        options_df: DataFrame with options data.
        forecast_vol: Forecasted RV.
        yz_series: Historical Yang-Zhang volatility series.
        lookback: Rolling window for standardization.
        
    Returns:
        Dictionary containing VRP metrics.
    """
    if 'impliedVolatility' not in options_df.columns:
        return {}
        
    if 'strike' in options_df.columns and 'underlying_price' in options_df.columns:
        mask = (options_df['strike'] >= options_df['underlying_price'] * 0.95) & \
               (options_df['strike'] <= options_df['underlying_price'] * 1.05)
        near_atm = options_df[mask]
        if len(near_atm) > 0:
            median_iv = near_atm['impliedVolatility'].median()
        else:
            median_iv = options_df['impliedVolatility'].median()
    else:
        median_iv = options_df['impliedVolatility'].median()
        
    vrp = median_iv - forecast_vol
    
    # Standardize against typical vol fluctuations
    roll_std = yz_series.rolling(window=lookback).std().iloc[-1]
    
    if pd.isna(roll_std) or roll_std == 0:
        zscore = np.nan
    else:
        zscore = vrp / roll_std
        
    return {
        'vrp': float(vrp),
        'zscore': float(zscore),
        'iv': float(median_iv),
        'rv_forecast': float(forecast_vol)
    }
