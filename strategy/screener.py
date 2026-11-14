"""
Warrant screening engine for the volatility arbitrage system.
"""

def format_action_emoji(action: str) -> str:
    """Returns an emoji prefix for the given action."""
    mapping = {
        'BUY_CALL': '📈',
        'BUY_PUT': '📉',
        'NO_TRADE': '⛔',
        'WAIT': '⏸️',
        'CAUTION': '⚠️'
    }
    return mapping.get(action, '')

class WarrantScreener:
    """Warrant screening engine adapted for Trade Republic."""
    
    def __init__(self, ticker: str, current_price: float, options_df, vrp_data: dict, regime_data: dict, max_risk: float = 100.0):
        self.ticker = ticker
        self.current_price = current_price
        self.options_df = options_df
        self.vrp_data = vrp_data
        self.regime_data = regime_data
        self.max_risk = max_risk

    def screen(self) -> dict:
        """
        Runs the core screening logic based on macro regime and volatility risk premium (VRP) z-score.
        
        Returns:
            dict: Screening recommendation and associated trade parameters.
        """
        regime = self.regime_data.get('regime', 'Neutral')
        zscore = self.vrp_data.get('zscore', 0.0)
        
        action = 'WAIT'
        reason = 'No clear macro edge — stand aside'
        direction = 'N/A'
        
        if regime == 'Supportive':
            if zscore > 1.5:
                action = 'NO_TRADE'
                reason = 'Warrants overpriced — IV significantly exceeds RV forecast'
            elif -0.5 <= zscore <= 1.5:
                action = 'BUY_CALL'
                reason = 'Fair vol + expanding liquidity'
                direction = 'CALL'
            elif zscore < -0.5:
                action = 'BUY_CALL'
                reason = 'Cheap vol + expanding liquidity — strong setup'
                direction = 'CALL'
        elif regime == 'Neutral':
            action = 'WAIT'
            reason = 'No clear macro edge — stand aside'
        elif regime == 'Divergent':
            if zscore < -0.5:
                action = 'BUY_PUT'
                reason = 'Cheap vol + contracting liquidity — high conviction'
                direction = 'PUT'
            elif -0.5 <= zscore <= 1.5:
                action = 'BUY_PUT'
                reason = 'Macro hedge — liquidity divergence'
                direction = 'PUT'
            elif zscore > 1.5:
                action = 'CAUTION'
                reason = 'Put warrants expensive but macro risk elevated'
                
        target_strike_low = None
        target_strike_high = None
        estimated_pop = None
        
        if action in ('BUY_CALL', 'BUY_PUT'):
            if direction == 'CALL':
                target_strike_low = self.current_price
                target_strike_high = self.current_price * 1.05
                base_pop = 0.45
                adj = min(0.15, abs(zscore) * 0.05) if zscore < 0 else -min(0.10, zscore * 0.03)
                estimated_pop = base_pop + adj + (0.05 if regime == 'Supportive' else 0)
            elif direction == 'PUT':
                target_strike_low = self.current_price * 0.95
                target_strike_high = self.current_price
                base_pop = 0.40
                adj = min(0.15, abs(zscore) * 0.05) if zscore < 0 else -min(0.10, zscore * 0.03)
                estimated_pop = base_pop + adj + 0.08
                
            if estimated_pop is not None:
                estimated_pop = max(0.20, min(0.80, estimated_pop))

        return {
            'ticker': self.ticker,
            'current_price': self.current_price,
            'action': action,
            'reason': reason,
            'direction': direction,
            'target_strike_low': target_strike_low,
            'target_strike_high': target_strike_high,
            'target_dte_min': 14,
            'target_dte_max': 90,
            'max_cost_per_warrant': self.max_risk,
            'edge_score': zscore,
            'estimated_pop': estimated_pop,
            'iv': self.vrp_data.get('iv', 0.0),
            'rv_forecast': self.vrp_data.get('rv_forecast', 0.0),
            'vrp': self.vrp_data.get('vrp', 0.0)
        }
