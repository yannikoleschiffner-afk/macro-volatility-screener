"""Shared fixtures: synthetic OHLC data with a known volatility."""
import numpy as np
import pandas as pd
import pytest


def simulate_ohlc(n_days: int, sigma_annual: float = 0.20, overnight_share: float = 0.2,
                  steps_per_day: int = 20, seed: int = 0) -> pd.DataFrame:
    """Driftless log-normal prices with an overnight gap and a continuous session.

    Daily variance sigma_annual**2 / 252 is split between the overnight return
    (overnight_share) and the trading session (the rest). The session is
    simulated on a grid, and the high and low between grid points are drawn
    from the exact Brownian-bridge distributions of the maximum and the minimum
    (independently of each other), so each of High and Low, jointly with Close,
    matches continuous monitoring and the Rogers-Satchell and Yang-Zhang
    estimators are unbiased.
    """
    rng = np.random.default_rng(seed)
    var_d = sigma_annual ** 2 / 252
    var_step = (1 - overnight_share) * var_d / steps_per_day

    overnight = rng.normal(0.0, np.sqrt(overnight_share * var_d), n_days)
    steps = rng.normal(0.0, np.sqrt(var_step), (n_days, steps_per_day))
    session = np.concatenate([np.zeros((n_days, 1)), np.cumsum(steps, axis=1)], axis=1)

    a, b = session[:, :-1], session[:, 1:]
    gap2 = (b - a) ** 2
    bridge_max = (a + b + np.sqrt(gap2 - 2 * var_step * np.log(rng.uniform(size=a.shape)))) / 2
    bridge_min = (a + b - np.sqrt(gap2 - 2 * var_step * np.log(rng.uniform(size=a.shape)))) / 2

    log_open = np.log(100.0) + np.cumsum(overnight + np.r_[0.0, session[:-1, -1]])
    df = pd.DataFrame(
        {
            "Open": np.exp(log_open),
            "High": np.exp(log_open + bridge_max.max(axis=1)),
            "Low": np.exp(log_open + bridge_min.min(axis=1)),
            "Close": np.exp(log_open + session[:, -1]),
        },
        index=pd.bdate_range("2020-01-01", periods=n_days),
    )
    df["Volume"] = 1_000_000
    return df


@pytest.fixture(scope="session")
def ohlc_long() -> pd.DataFrame:
    return simulate_ohlc(3000, sigma_annual=0.20, seed=1)


@pytest.fixture(scope="session")
def ohlc_two_years() -> pd.DataFrame:
    return simulate_ohlc(504, sigma_annual=0.20, seed=2)
