"""
Trade Validator - The First Line of Defense
UPDATED: Phase 2 (Risk Management Enforcement)
With Peer Review Fixes: Centralized Sizing, Fee Awareness, Safe Checks.
"""
from typing import Dict, List, Tuple, Any
import config  # Import the single source of truth

class TradeValidator:
    def __init__(self, total_equity: float, positions: List[Dict], current_prices: Dict[str, float]):
        self.total_equity = total_equity
        self.positions = positions
        self.current_prices = current_prices

        # --- RISK SETTINGS ---
        self.MIN_RISK_REWARD_RATIO = 1.5
        self.MAX_RISK_PER_TRADE_PCT = 0.02 
        self.ESTIMATED_FEE_PCT = 0.002 # 0.2% Round trip (Entry + Exit)

    def validate(self, decision: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
        """
        Validates trade logic, R:R math, and risk limits.
        """
        errors = []
        action = decision.get('action', 'hold').lower()
        symbol = decision.get('symbol')

        # 1. Basic Structure
        if action not in ['buy', 'sell', 'hold', 'close']:
            errors.append(f"Invalid action: {action}")

        if action == 'hold':
            return True, [], decision

        if not symbol:
            errors.append("Missing symbol")
            return False, errors, decision

        # 2. Price Check
        current_price = self.current_prices.get(symbol)
        if not current_price:
            errors.append(f"No market price found for {symbol}")
            return False, errors, decision

        # 3. BUY Logic & Risk Checks
        if action == 'buy':
            tp_raw = decision.get('take_profit_price')
            sl_raw = decision.get('stop_loss_price')

            # A. Check Inputs - must be valid numbers before any arithmetic
            if not isinstance(tp_raw, (int, float)) or tp_raw <= 0:
                errors.append("Invalid or missing take_profit_price")
            if not isinstance(sl_raw, (int, float)) or sl_raw <= 0:
                errors.append("Invalid or missing stop_loss_price")

            if errors:
                return False, errors, decision

            # Safe to use as floats after validation
            tp: float = float(tp_raw)
            sl: float = float(sl_raw)

            # B. Check Directionality (TP > Entry > SL)
            if not (tp > current_price > sl):
                errors.append(f"Invalid Buy Logic: Price(${current_price}) must be between SL(${sl}) and TP(${tp})")
                return False, errors, decision

            # C. Fee-Adjusted Risk/Reward Ratio
            # We treat fees as a reduction of reward AND an increase of risk (worst case)
            raw_reward = tp - current_price
            raw_risk = current_price - sl

            fee_drag = current_price * self.ESTIMATED_FEE_PCT

            effective_reward = raw_reward - fee_drag
            effective_risk = raw_risk + fee_drag

            if effective_risk <= 0:
                 errors.append("Effective risk is zero or negative (Stop Loss too tight relative to fees)")
            else:
                rr_ratio = effective_reward / effective_risk
                if rr_ratio < self.MIN_RISK_REWARD_RATIO:
                    errors.append(f"Fee-Adjusted R:R {rr_ratio:.2f} is too low (Min: {self.MIN_RISK_REWARD_RATIO}). Raw Reward: ${raw_reward:.2f}, Fee Drag: ${fee_drag:.2f}")

            # D. Check Max Risk (The "Ruin" Check)
            # USES CONFIG CONSTANT NOW
            standard_size_usd = self.total_equity * config.FIXED_POSITION_SIZE
            position_size_asset = standard_size_usd / current_price

            # Risk is loss if SL hits
            total_dollar_risk = position_size_asset * effective_risk
            risk_pct_of_account = total_dollar_risk / self.total_equity

            if risk_pct_of_account > self.MAX_RISK_PER_TRADE_PCT:
                errors.append(f"Trade risks {risk_pct_of_account*100:.2f}% of equity (Max allowed: {self.MAX_RISK_PER_TRADE_PCT*100}%). Tighten SL or skip.")

        # 4. SELL/CLOSE - Removed brittle check per peer review.
        # We trust the engine/database to reject sells if we have no inventory.

        return (len(errors) == 0), errors, decision