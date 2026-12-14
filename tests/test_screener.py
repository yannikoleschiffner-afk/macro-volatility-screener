"""Rule table in strategy/screener.py."""
import pytest

from strategy.screener import WarrantScreener


def screen(regime, score, **kwargs):
    return WarrantScreener(
        ticker="TEST",
        current_price=100.0,
        options_df=None,
        vrp_data={"vrp_scaled": score, "iv": 0.25, "rv_forecast": 0.20, "vrp": 0.05},
        regime_data={"regime": regime},
        **kwargs,
    ).screen()


@pytest.mark.parametrize(
    "regime, score, action, direction",
    [
        ("Supportive", 2.0, "NO_TRADE", "N/A"),
        ("Supportive", 1.5, "BUY_CALL", "CALL"),
        ("Supportive", 0.0, "BUY_CALL", "CALL"),
        ("Supportive", -1.0, "BUY_CALL", "CALL"),
        ("Neutral", -1.0, "WAIT", "N/A"),
        ("Neutral", 2.0, "WAIT", "N/A"),
        ("Divergent", -1.0, "BUY_PUT", "PUT"),
        ("Divergent", 0.0, "BUY_PUT", "PUT"),
        ("Divergent", 1.5, "BUY_PUT", "PUT"),
        ("Divergent", 2.0, "CAUTION", "N/A"),
    ],
)
def test_rule_table(regime, score, action, direction):
    res = screen(regime, score)
    assert res["action"] == action
    assert res["direction"] == direction


@pytest.mark.parametrize("regime", ["Supportive", "Neutral", "Divergent"])
def test_missing_scaled_vrp_gives_wait_with_its_own_reason(regime):
    res = screen(regime, float("nan"))
    assert res["action"] == "WAIT"
    assert res["reason"] == "Insufficient data to scale the VRP"


def test_thresholds_and_expiry_window_are_configurable():
    res = screen("Supportive", 1.2, rich_threshold=1.0, dte_min=20, dte_max=60)
    assert res["action"] == "NO_TRADE"
    assert (res["target_dte_min"], res["target_dte_max"]) == (20, 60)


def test_heuristic_score_follows_the_documented_rule():
    call = screen("Supportive", 0.0)
    assert call["heuristic_score"] == pytest.approx(0.50)  # 0.45 base + 0.05 regime
    put = screen("Divergent", -1.0)
    assert put["heuristic_score"] == pytest.approx(0.53)  # 0.40 base + 0.05 cheap + 0.08 regime
    assert screen("Neutral", 0.0)["heuristic_score"] is None


def test_strike_zones():
    call = screen("Supportive", 0.0)
    assert (call["target_strike_low"], call["target_strike_high"]) == pytest.approx((100.0, 105.0))
    put = screen("Divergent", 0.0)
    assert (put["target_strike_low"], put["target_strike_high"]) == pytest.approx((95.0, 100.0))
