"""Net liquidity units and the scissors-factor regime."""
import pandas as pd
import pytest

import data.ingestion as ingestion
from math_engine.macro import calculate_net_liquidity, scissors_factor_oscillator


class FakeFred:
    """Stands in for fredapi.Fred, returning values in FRED's published units."""

    def __init__(self, api_key):
        self.api_key = api_key

    def get_series(self, series_id, observation_start=None):
        index = pd.to_datetime(["2026-12-02", "2026-12-09"])
        values = {
            "WALCL": [6_750_000.0, 6_743_107.0],  # millions of USD
            "WTREGEN": [850_000.0, 867_519.0],  # millions of USD
            "RRPONTSYD": [0.5, 0.376],  # billions of USD
        }[series_id]
        return pd.Series(values, index=index)


def test_fetch_macro_data_returns_all_series_in_millions(monkeypatch):
    monkeypatch.setattr(ingestion, "Fred", FakeFred)
    data = ingestion.fetch_macro_data("dummy-key")
    assert data["rrp"].iloc[-1] == pytest.approx(376.0)  # 0.376 billion = 376 million
    net = calculate_net_liquidity(data["walcl"], data["tga"], data["rrp"])
    assert net.iloc[-1] == pytest.approx(6_743_107.0 - 867_519.0 - 376.0)


def test_net_liquidity_forward_fills_weekly_series_onto_daily_dates():
    days = pd.bdate_range("2026-01-05", periods=10)
    walcl = pd.Series([7_000_000.0, 7_100_000.0], index=[days[0], days[5]])
    tga = pd.Series([800_000.0, 900_000.0], index=[days[0], days[5]])
    rrp = pd.Series(100_000.0, index=days)
    net = calculate_net_liquidity(walcl, tga, rrp)
    assert len(net) == 10
    assert net.iloc[4] == pytest.approx(6_100_000.0)
    assert net.iloc[-1] == pytest.approx(6_100_000.0)


@pytest.mark.parametrize(
    "spy_change, regime",
    [(-0.10, "Supportive"), (0.01, "Neutral"), (0.10, "Divergent")],
)
def test_regime_compares_liquidity_with_spy(spy_change, regime):
    days = pd.bdate_range("2026-01-01", periods=200)
    liquidity = pd.Series(6_000_000.0, index=days)  # flat: RoC = 0
    spy = pd.Series(100.0, index=days.tz_localize("America/New_York"))
    spy.iloc[-1] = 100.0 * (1 + spy_change)
    out = scissors_factor_oscillator(liquidity, spy, lookback=90)
    assert out["regime"] == regime
    assert out["delta"] == pytest.approx(-spy_change)


def test_regime_needs_more_observations_than_the_lookback():
    days = pd.bdate_range("2026-01-01", periods=50)
    assert scissors_factor_oscillator(pd.Series(1.0, index=days), pd.Series(1.0, index=days), lookback=90) == {}
