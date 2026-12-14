"""Yang-Zhang estimator, daily variance proxy, HAR forecast and VRP."""
import math

import numpy as np
import pandas as pd
import pytest

from math_engine.volatility import (
    calculate_vrp,
    daily_range_variance,
    har_rv_forecast,
    yang_zhang_estimator,
    yang_zhang_k,
)


def test_yang_zhang_k_matches_paper():
    # k = 0.34 / (1.34 + (n + 1) / (n - 1)), Yang and Zhang (2000)
    assert yang_zhang_k(30) == pytest.approx(0.34 / (1.34 + 31 / 29))
    assert yang_zhang_k(30) == pytest.approx(0.1411, abs=1e-4)


def test_yang_zhang_recovers_known_volatility(ohlc_long):
    yz = yang_zhang_estimator(ohlc_long, window=30).dropna()
    assert yz.mean() == pytest.approx(0.20, abs=0.005)


def test_daily_range_variance_is_close_to_true_daily_variance(ohlc_long):
    dv = daily_range_variance(ohlc_long).dropna()
    assert dv.mean() == pytest.approx(0.20 ** 2 / 252, rel=0.03)


def test_har_forecast_recovers_constant_volatility(ohlc_two_years):
    res = har_rv_forecast(daily_range_variance(ohlc_two_years), forecast_horizon=22)
    assert res["horizon"] == 22
    assert res["forecast_vol"] == pytest.approx(0.20, abs=0.02)


def test_har_target_is_the_mean_over_the_next_h_days():
    # On a linear ramp v_t = a + b t, the mean of v over t+1..t+h is
    # a + b (t + (h + 1) / 2), and the fitted model reproduces it exactly.
    a, b, n, h = 1e-4, 1e-7, 300, 22
    v = pd.Series(a + b * np.arange(n, dtype=float))
    res = har_rv_forecast(v, forecast_horizon=h)
    expected_var = a + b * ((n - 1) + (h + 1) / 2)
    assert res["forecast_vol"] == pytest.approx(math.sqrt(252 * expected_var), rel=1e-6)

    res_1 = har_rv_forecast(v, forecast_horizon=1)
    assert res_1["forecast_vol"] == pytest.approx(math.sqrt(252 * (a + b * n)), rel=1e-6)


def _options(strikes, ivs):
    return pd.DataFrame({"strike": strikes, "impliedVolatility": ivs})


def test_vrp_uses_near_the_money_strikes_when_spot_is_given():
    opts = _options([80, 90, 99, 100, 101, 110, 120], [0.60, 0.50, 0.25, 0.24, 0.26, 0.45, 0.55])
    yz = pd.Series(np.linspace(0.18, 0.22, 60))

    near = calculate_vrp(opts, forecast_vol=0.20, yz_series=yz, spot=100.0)
    assert near["iv_scope"] == "near the money"
    assert near["iv"] == pytest.approx(0.25)
    assert near["vrp"] == pytest.approx(0.05)

    all_strikes = calculate_vrp(opts, forecast_vol=0.20, yz_series=yz)
    assert all_strikes["iv_scope"] == "all strikes"
    assert all_strikes["iv"] == pytest.approx(0.45)


def test_scaled_vrp_divides_by_recent_std_of_yang_zhang():
    opts = _options([100], [0.25])
    yz = pd.Series(np.linspace(0.10, 0.30, 100))
    res = calculate_vrp(opts, forecast_vol=0.20, yz_series=yz, spot=100.0, lookback=30)
    expected = 0.05 / yz.iloc[-30:].std()
    assert res["vrp_scaled"] == pytest.approx(expected)


def test_scaled_vrp_is_nan_with_too_little_history():
    res = calculate_vrp(_options([100], [0.25]), 0.20, pd.Series([0.2] * 10), spot=100.0, lookback=30)
    assert math.isnan(res["vrp_scaled"])
