from typing import Dict, List, Tuple, Any, Optional
import config
from core.position_sizing import validate_confidence, calculate_position_size, MINIMUM_TRADE_USD, MINIMUM_TRADE_PERCENT


class TradeValidator:
    def __init__(self, total_account_value: float, open_positions: List[Dict], current_prices: Dict[str, float] = None):
        self.total_account_value = total_account_value
        self.open_positions = open_positions
        self.position_map = {pos['symbol']: pos for pos in open_positions}
        self.current_prices = current_prices or {}
    
    def validate(self, decision: Dict) -> Tuple[bool, List[str], Dict]:
        errors = []
        modified_decision = decision.copy()
        
        action = decision.get('action', '').lower()
        symbol = decision.get('symbol')
        size = decision.get('size')
        stop_loss = decision.get('stop_loss')
        confidence = decision.get('confidence')
        
        if action == 'hold':
            return True, [], modified_decision
        
        if action not in ['buy', 'sell', 'close', 'hold']:
            errors.append(f"Invalid action: {action}. Must be buy, sell, close, or hold.")
        
        if action == 'buy' and symbol:
            is_valid_conf, conf_value, conf_error = validate_confidence(confidence)
            if not is_valid_conf:
                errors.append(conf_error)
            else:
                current_price = self._get_current_price(symbol)
                if current_price:
                    quantity, notional, sizing_error = calculate_position_size(
                        self.total_account_value,
                        conf_value,
                        current_price,
                        symbol
                    )
                    if sizing_error:
                        errors.append(f"Position sizing rejected: {sizing_error}")
                    else:
                        modified_decision['size'] = quantity
                        modified_decision['computed_notional'] = notional
                        modified_decision['confidence'] = conf_value
        
        if action in ['buy', 'sell', 'close'] and symbol:
            if symbol not in config.TRADING_SYMBOLS:
                errors.append(f"Invalid symbol: {symbol}. Must be one of {config.TRADING_SYMBOLS}")
        
        has_position = symbol in self.position_map if symbol else False
        
        if action == 'buy' and has_position:
            errors.append(f"Cannot buy {symbol}: already have an open position. Close first or hold.")
        
        if action == 'sell' and has_position:
            modified_decision['action'] = 'close'
            action = 'close'
        
        if action == 'sell' and not has_position:
            errors.append(f"Cannot sell {symbol}: no position to sell and shorting is not allowed.")
        
        if action == 'close' and not has_position:
            errors.append(f"Cannot close {symbol}: no open position exists.")
        
        if action == 'buy' and size and symbol:
            current_price = self._get_current_price(symbol)
            if current_price:
                proposed_trade_value = size * current_price
                existing_exposure = self._calculate_existing_exposure()
                total_exposure = existing_exposure + proposed_trade_value
                max_exposure = self.total_account_value * config.MAX_POSITION_PERCENT
                
                if total_exposure > max_exposure:
                    errors.append(
                        f"Total exposure ${total_exposure:.2f} would exceed max allowed "
                        f"${max_exposure:.2f} (10% of account). "
                        f"Current exposure: ${existing_exposure:.2f}, "
                        f"Proposed trade: ${proposed_trade_value:.2f}"
                    )
        
        if action == 'buy' and config.REQUIRE_STOP_LOSS:
            if stop_loss is None:
                errors.append(f"Stop-loss is required for buy orders.")
            elif symbol:
                current_price = self._get_current_price(symbol)
                if current_price and stop_loss >= current_price:
                    errors.append(
                        f"Invalid stop-loss for buy: stop-loss ${stop_loss:.2f} must be "
                        f"below current price ${current_price:.2f}"
                    )
        
        if action == 'sell' and config.REQUIRE_STOP_LOSS:
            if stop_loss is None:
                errors.append(f"Stop-loss is required for sell orders.")
            elif symbol:
                current_price = self._get_current_price(symbol)
                if current_price and stop_loss <= current_price:
                    errors.append(
                        f"Invalid stop-loss for sell: stop-loss ${stop_loss:.2f} must be "
                        f"above current price ${current_price:.2f}"
                    )
        
        is_valid = len(errors) == 0
        return is_valid, errors, modified_decision
    
    def _get_current_price(self, symbol: str) -> Optional[float]:
        if symbol in self.current_prices:
            return self.current_prices[symbol]
        if symbol in self.position_map:
            return self.position_map[symbol].get('current_price')
        return None
    
    def _calculate_existing_exposure(self) -> float:
        total_exposure = 0.0
        for pos in self.open_positions:
            symbol = pos.get('symbol')
            size = pos.get('size', 0)
            current_price = pos.get('current_price') or self.current_prices.get(symbol, 0)
            if size and current_price:
                total_exposure += size * current_price
        return total_exposure
