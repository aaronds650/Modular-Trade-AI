import os
import time
import ccxt
from typing import Dict, Optional, Any
from datetime import datetime

import config
from database import get_session, Execution


class TradeExecutor:
    def __init__(self, agent_name: str, api_key_env: str, api_secret_env: str):
        self.agent_name = agent_name
        api_key = os.getenv(api_key_env)
        api_secret = os.getenv(api_secret_env)
        
        self.exchange = ccxt.kraken({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
        })
        self.rate_limit_delay = config.RATE_LIMIT_DELAY
    
    def _rate_limit(self):
        time.sleep(self.rate_limit_delay)
    
    def execute(self, decision: Dict, decision_id: int) -> Dict[str, Any]:
        action = decision.get('action', '').lower()
        symbol = decision.get('symbol')
        size = decision.get('size')
        
        if action == 'hold':
            return {
                'status': 'skipped',
                'message': 'Hold action - no trade executed'
            }
        
        if action == 'buy':
            return self._execute_buy(symbol, size, decision_id)
        elif action in ['sell', 'close']:
            return self._execute_sell(symbol, size, decision_id)
        else:
            return {
                'status': 'error',
                'message': f'Unknown action: {action}'
            }
    
    def _execute_buy(self, symbol: str, size: float, decision_id: int) -> Dict[str, Any]:
        try:
            self._rate_limit()
            order = self.exchange.create_market_buy_order(symbol, size)
            
            result = {
                'status': 'filled',
                'order_id': order.get('id'),
                'symbol': symbol,
                'side': 'buy',
                'size': size,
                'price': order.get('average') or order.get('price'),
                'raw_response': order
            }
            
            self._log_execution(decision_id, result)
            return result
            
        except Exception as e:
            error_result = {
                'status': 'error',
                'symbol': symbol,
                'side': 'buy',
                'size': size,
                'error_message': str(e)
            }
            self._log_execution(decision_id, error_result)
            return error_result
    
    def _execute_sell(self, symbol: str, size: float, decision_id: int) -> Dict[str, Any]:
        try:
            if size is None:
                self._rate_limit()
                balance = self.exchange.fetch_balance()
                base_currency = symbol.split('/')[0]
                size = balance.get('free', {}).get(base_currency, 0)
            
            if size <= 0:
                return {
                    'status': 'error',
                    'message': f'No {symbol} balance to sell'
                }
            
            self._rate_limit()
            order = self.exchange.create_market_sell_order(symbol, size)
            
            result = {
                'status': 'filled',
                'order_id': order.get('id'),
                'symbol': symbol,
                'side': 'sell',
                'size': size,
                'price': order.get('average') or order.get('price'),
                'raw_response': order
            }
            
            self._log_execution(decision_id, result)
            return result
            
        except Exception as e:
            error_result = {
                'status': 'error',
                'symbol': symbol,
                'side': 'sell',
                'size': size,
                'error_message': str(e)
            }
            self._log_execution(decision_id, error_result)
            return error_result
    
    def _log_execution(self, decision_id: int, result: Dict):
        try:
            with get_session() as session:
                execution = Execution(
                    decision_id=decision_id,
                    agent_name=self.agent_name,
                    timestamp=datetime.utcnow(),
                    order_id=result.get('order_id'),
                    symbol=result.get('symbol', ''),
                    side=result.get('side', ''),
                    size=result.get('size', 0),
                    price=result.get('price'),
                    status=result.get('status', 'unknown'),
                    error_message=result.get('error_message'),
                    raw_response=result.get('raw_response')
                )
                session.add(execution)
        except Exception as e:
            print(f"Error logging execution: {e}")
