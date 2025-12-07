import os
import json
from datetime import datetime
from typing import Dict, Optional, Any

import config
from models.openai_api import OpenAIWrapper
from core.market_data import MarketDataFetcher
from core.indicators import TechnicalIndicators
from core.validator import TradeValidator
from core.executor import TradeExecutor
from database import get_session, Observation, Decision, Error


class ChatGPTAgent:
    def __init__(self):
        self.name = 'chatgpt'
        self.config = config.AGENTS['chatgpt']
        
        self.llm = OpenAIWrapper(model=self.config['model'])
        self.market_data = MarketDataFetcher(
            self.config['kraken_api_key_env'],
            self.config['kraken_api_secret_env']
        )
        self.executor = TradeExecutor(
            self.name,
            self.config['kraken_api_key_env'],
            self.config['kraken_api_secret_env']
        )
    
    def _load_strategy_prompt(self) -> str:
        prompt_file = self.config['prompt_file']
        try:
            if os.path.exists(prompt_file):
                with open(prompt_file, 'r') as f:
                    content = f.read().strip()
                    if content:
                        return content
        except Exception as e:
            print(f"Error loading prompt for {self.name}: {e}")
        
        return self._get_default_prompt()
    
    def _get_default_prompt(self) -> str:
        symbols_list = ', '.join(config.TRADING_SYMBOLS)
        return f"""You are a cryptocurrency trading agent. Analyze the market data and make trading decisions.

Respond ONLY with valid JSON in this exact format:
{{
    "action": "buy|sell|close|hold",
    "symbol": "BTC/USDT",
    "size": 0.05,
    "order_type": "market",
    "stop_loss": 50000.0,
    "take_profit": 55000.0,
    "rationale": "brief explanation of why this action was chosen"
}}

Rules:
- action must be one of: buy, sell, close, hold
- symbol must be one of: {symbols_list}
- size is the amount to trade (required for buy)
- stop_loss is required for buy/sell orders
- Always include a 'rationale' field in your JSON response with a human-readable explanation of your reasoning.
- For hold, return {{"action": "hold", "symbol": null, "size": null, "order_type": null, "stop_loss": null, "take_profit": null, "rationale": "reason for holding"}}
"""
    
    def run_cycle(self) -> Dict[str, Any]:
        print(f"\n[{self.name.upper()}] Starting trading cycle at {datetime.utcnow()}")
        
        try:
            observation = self._gather_observation()
            observation_id = self._log_observation(observation)
            
            system_prompt = self._load_strategy_prompt()
            user_message = self._format_observation(observation)
            
            print(f"[{self.name.upper()}] Calling LLM for decision...")
            decision = self.llm.generate(system_prompt, user_message)
            
            if decision is None:
                print(f"[{self.name.upper()}] LLM returned invalid response, defaulting to hold")
                decision = {'action': 'hold', 'rationale': 'No rationale provided'}
                self._log_error("LLM returned None or invalid JSON", {"observation_id": observation_id})
            
            if 'rationale' not in decision or not decision.get('rationale'):
                self._log_error("LLM response missing rationale field", {"observation_id": observation_id, "decision": decision})
                decision['rationale'] = 'No rationale provided'
            
            total_value = observation.get('total_account_value', 0)
            positions = observation.get('open_positions', [])
            current_prices = {
                symbol: data.get('current_price')
                for symbol, data in observation.get('symbols', {}).items()
                if data.get('current_price')
            }
            validator = TradeValidator(total_value, positions, current_prices)
            
            is_valid, errors, modified_decision = validator.validate(decision)
            decision_id = self._log_decision(observation_id, modified_decision, is_valid, errors)
            
            if not is_valid:
                print(f"[{self.name.upper()}] Decision validation failed: {errors}")
                return {
                    'agent': self.name,
                    'status': 'validation_failed',
                    'errors': errors,
                    'decision': modified_decision
                }
            
            if modified_decision.get('action') == 'hold':
                print(f"[{self.name.upper()}] Holding - no trade executed")
                return {
                    'agent': self.name,
                    'status': 'hold',
                    'decision': modified_decision
                }
            
            print(f"[{self.name.upper()}] Executing trade: {modified_decision}")
            result = self.executor.execute(modified_decision, decision_id)
            
            print(f"[{self.name.upper()}] Cycle complete: {result.get('status')}")
            return {
                'agent': self.name,
                'status': result.get('status'),
                'decision': modified_decision,
                'execution': result
            }
            
        except Exception as e:
            error_msg = f"Error in {self.name} cycle: {str(e)}"
            print(error_msg)
            self._log_error(str(e), {"traceback": str(e)})
            return {
                'agent': self.name,
                'status': 'error',
                'error': str(e)
            }
    
    def _gather_observation(self) -> Dict[str, Any]:
        observation = {
            'timestamp': datetime.utcnow().isoformat(),
            'symbols': {},
            'balance': self.market_data.fetch_balance(),
            'total_account_value': self.market_data.calculate_total_account_value(),
            'open_positions': self.market_data.fetch_open_positions()
        }
        
        for symbol in config.TRADING_SYMBOLS:
            candles = self.market_data.fetch_candles(symbol)
            indicators = TechnicalIndicators.calculate_all(candles)
            ticker = self.market_data.fetch_ticker(symbol)
            
            observation['symbols'][symbol] = {
                'candles': candles[-10:] if candles else [],
                'indicators': indicators,
                'current_price': ticker.get('last') if ticker else None
            }
        
        return observation
    
    def _format_observation(self, observation: Dict) -> str:
        lines = []
        lines.append(f"Timestamp: {observation['timestamp']}")
        lines.append(f"\nTotal Account Value: ${observation['total_account_value']:.2f}")
        
        balance = observation['balance']
        lines.append("\nBalances:")
        for currency in ['USDT', 'BTC', 'ETH', 'SOL']:
            total = balance['total'].get(currency, 0)
            if total > 0 or currency == 'USDT':
                lines.append(f"  {currency}: {total}")
        
        if observation['open_positions']:
            lines.append("\nOpen Positions:")
            for pos in observation['open_positions']:
                lines.append(f"  {pos['symbol']}: size={pos['size']}, current_price={pos['current_price']}")
        else:
            lines.append("\nOpen Positions: None")
        
        for symbol, data in observation['symbols'].items():
            lines.append(f"\n{symbol}:")
            lines.append(f"  Current Price: {data['current_price']}")
            lines.append(TechnicalIndicators.format_for_prompt(data['indicators']))
        
        return "\n".join(lines)
    
    def _log_observation(self, observation: Dict) -> int:
        try:
            with get_session() as session:
                obs = Observation(
                    agent_name=self.name,
                    timestamp=datetime.utcnow(),
                    symbol=','.join(config.TRADING_SYMBOLS),
                    candles_data=observation.get('symbols'),
                    indicators=None,
                    balance_usdt=observation['balance']['total'].get('USDT', 0),
                    total_account_value=observation['total_account_value'],
                    open_positions=observation['open_positions'],
                    raw_observation=json.dumps(observation)
                )
                session.add(obs)
                session.flush()
                return obs.id
        except Exception as e:
            print(f"Error logging observation: {e}")
            return 0
    
    def _log_decision(self, observation_id: int, decision: Dict, is_valid: bool, errors: list) -> int:
        try:
            with get_session() as session:
                dec = Decision(
                    observation_id=observation_id,
                    agent_name=self.name,
                    timestamp=datetime.utcnow(),
                    action=decision.get('action', 'unknown'),
                    symbol=decision.get('symbol'),
                    size=decision.get('size'),
                    order_type=decision.get('order_type'),
                    stop_loss=decision.get('stop_loss'),
                    take_profit=decision.get('take_profit'),
                    rationale=decision.get('rationale'),
                    raw_response=json.dumps(decision),
                    is_valid=1 if is_valid else 0,
                    validation_errors=json.dumps(errors) if errors else None
                )
                session.add(dec)
                session.flush()
                return dec.id
        except Exception as e:
            print(f"Error logging decision: {e}")
            return 0
    
    def _log_error(self, error_message: str, context: Dict = None):
        try:
            with get_session() as session:
                error = Error(
                    agent_name=self.name,
                    timestamp=datetime.utcnow(),
                    error_type='agent_error',
                    error_message=error_message,
                    context=context
                )
                session.add(error)
        except Exception as e:
            print(f"Error logging error: {e}")
