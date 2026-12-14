"""
Rule table that turns the macro regime and the scaled VRP into a screening label.
"""
import math

try:
    from config import VRP_RICH_THRESHOLD, VRP_CHEAP_THRESHOLD, DTE_MIN, DTE_MAX
except ImportError:
    VRP_RICH_THRESHOLD = 1.5
    VRP_CHEAP_THRESHOLD = -0.5
    DTE_MIN = 14
    DTE_MAX = 90


class WarrantScreener:
    """Screens one underlying for long-call or long-put warrant ideas."""

    def __init__(self, ticker: str, current_price: float, options_df, vrp_data: dict, regime_data: dict,
                 max_risk: float = 100.0, rich_threshold: float = VRP_RICH_THRESHOLD,
                 cheap_threshold: float = VRP_CHEAP_THRESHOLD, dte_min: int = DTE_MIN, dte_max: int = DTE_MAX):
        self.ticker = ticker
        self.current_price = current_price
        self.options_df = options_df
        self.vrp_data = vrp_data
        self.regime_data = regime_data
        self.max_risk = max_risk
        self.rich_threshold = rich_threshold
        self.cheap_threshold = cheap_threshold
        self.dte_min = dte_min
        self.dte_max = dte_max

    def screen(self) -> dict:
        """
        Applies the rule table to the macro regime and the scaled VRP.

        Returns:
            dict: Screening label and associated parameters.
        """
        regime = self.regime_data.get('regime', 'Neutral')
        score = self.vrp_data.get('vrp_scaled', float('nan'))
        rich, cheap = self.rich_threshold, self.cheap_threshold

        action = 'WAIT'
        reason = 'No clear macro edge — stand aside'
        direction = 'N/A'

        if score is None or (isinstance(score, float) and math.isnan(score)):
            reason = 'Insufficient data to scale the VRP'
        elif regime == 'Supportive':
            if score > rich:
                action = 'NO_TRADE'
                reason = 'Warrants overpriced — IV significantly exceeds RV forecast'
            elif score >= cheap:
                action = 'BUY_CALL'
                reason = 'Fair vol + expanding liquidity'
                direction = 'CALL'
            else:
                action = 'BUY_CALL'
                reason = 'Cheap vol + expanding liquidity — strong setup'
                direction = 'CALL'
        elif regime == 'Divergent':
            if score < cheap:
                action = 'BUY_PUT'
                reason = 'Cheap vol + contracting liquidity — high conviction'
                direction = 'PUT'
            elif score <= rich:
                action = 'BUY_PUT'
                reason = 'Macro hedge — liquidity divergence'
                direction = 'PUT'
            else:
                action = 'CAUTION'
                reason = 'Put warrants expensive but macro risk elevated'

        target_strike_low = None
        target_strike_high = None
        heuristic_score = None

        # Heuristic ranking score in [0.20, 0.80]. It is a hand-set rule, not a
        # probability of profit: base 0.45 (calls) or 0.40 (puts), raised when
        # options look cheap and lowered when they look rich, plus a fixed
        # regime bonus (+0.05 calls, +0.08 puts).
        if action in ('BUY_CALL', 'BUY_PUT'):
            adj = min(0.15, abs(score) * 0.05) if score < 0 else -min(0.10, score * 0.03)
            if direction == 'CALL':
                target_strike_low = self.current_price
                target_strike_high = self.current_price * 1.05
                heuristic_score = 0.45 + adj + (0.05 if regime == 'Supportive' else 0)
            else:
                target_strike_low = self.current_price * 0.95
                target_strike_high = self.current_price
                heuristic_score = 0.40 + adj + 0.08
            heuristic_score = max(0.20, min(0.80, heuristic_score))

        return {
            'ticker': self.ticker,
            'current_price': self.current_price,
            'action': action,
            'reason': reason,
            'direction': direction,
            'target_strike_low': target_strike_low,
            'target_strike_high': target_strike_high,
            'target_dte_min': self.dte_min,
            'target_dte_max': self.dte_max,
            'max_cost_per_warrant': self.max_risk,
            'edge_score': score,
            'heuristic_score': heuristic_score,
            'iv': self.vrp_data.get('iv', 0.0),
            'rv_forecast': self.vrp_data.get('rv_forecast', 0.0),
            'vrp': self.vrp_data.get('vrp', 0.0)
        }
