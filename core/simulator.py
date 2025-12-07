import os
import json
import random
from datetime import datetime
from typing import Dict, List, Any

import config


class TradingSimulator:
    def __init__(self):
        self.simulated_prices = {
            'BTC/USDT': 97500.0,
            'ETH/USDT': 3650.0,
            'SOL/USDT': 225.0
        }
        self.simulated_balance = {
            'USDT': 10000.0,
            'BTC': 0.0,
            'ETH': 0.0,
            'SOL': 0.0
        }
        self.open_positions = []
    
    def generate_mock_observation(self) -> Dict[str, Any]:
        for symbol in config.TRADING_SYMBOLS:
            change = random.uniform(-0.02, 0.02)
            base = symbol.split('/')[0]
            if symbol in self.simulated_prices:
                self.simulated_prices[symbol] *= (1 + change)
        
        observation = {
            'timestamp': datetime.utcnow().isoformat(),
            'symbols': {},
            'balance': {
                'total': self.simulated_balance.copy(),
                'free': self.simulated_balance.copy(),
                'used': {k: 0.0 for k in self.simulated_balance}
            },
            'total_account_value': self._calculate_total_value(),
            'open_positions': self.open_positions.copy()
        }
        
        for symbol in config.TRADING_SYMBOLS:
            price = self.simulated_prices.get(symbol, 1000.0)
            observation['symbols'][symbol] = {
                'current_price': price,
                'indicators': self._generate_mock_indicators(price)
            }
        
        return observation
    
    def _calculate_total_value(self) -> float:
        total = self.simulated_balance.get('USDT', 0)
        for symbol, price in self.simulated_prices.items():
            base = symbol.split('/')[0]
            total += self.simulated_balance.get(base, 0) * price
        return total
    
    def _generate_mock_indicators(self, price: float) -> Dict:
        return {
            'sma_50': price * random.uniform(0.97, 1.03),
            'sma_200': price * random.uniform(0.95, 1.05),
            'rsi_14': random.uniform(30, 70),
            'macd': {
                'macd': random.uniform(-100, 100),
                'signal': random.uniform(-100, 100),
                'histogram': random.uniform(-50, 50)
            }
        }
    
    def generate_simulated_decision(self, agent_name: str, observation: Dict) -> Dict:
        actions = ['hold', 'hold', 'hold', 'buy', 'sell', 'close']
        action = random.choice(actions)
        
        if action == 'hold':
            return {
                'action': 'hold',
                'symbol': None,
                'size': None,
                'order_type': None,
                'stop_loss': None,
                'take_profit': None,
                'rationale': f"[SIMULATION] {agent_name} analyzed market conditions and found no clear setup. RSI neutral, price consolidating."
            }
        
        symbol = random.choice(config.TRADING_SYMBOLS)
        price = observation['symbols'][symbol]['current_price']
        
        if action == 'buy':
            size = round(random.uniform(0.01, 0.05), 4)
            stop_loss = round(price * 0.97, 2)
            take_profit = round(price * 1.06, 2)
            return {
                'action': 'buy',
                'symbol': symbol,
                'size': size,
                'order_type': 'market',
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'rationale': f"[SIMULATION] {agent_name} identified bullish momentum. Price breaking above SMA50, RSI rising from oversold. R:R ratio 2:1."
            }
        elif action == 'sell':
            return {
                'action': 'sell',
                'symbol': symbol,
                'size': None,
                'order_type': 'market',
                'stop_loss': round(price * 1.03, 2),
                'take_profit': round(price * 0.94, 2),
                'rationale': f"[SIMULATION] {agent_name} detected bearish divergence. MACD crossing below signal, volume declining."
            }
        else:
            return {
                'action': 'close',
                'symbol': symbol,
                'size': None,
                'order_type': 'market',
                'stop_loss': None,
                'take_profit': None,
                'rationale': f"[SIMULATION] {agent_name} closing position. Take profit target reached or pattern invalidated."
            }
    
    def format_observation_for_display(self, observation: Dict) -> str:
        lines = []
        lines.append(f"Timestamp: {observation['timestamp']}")
        lines.append(f"Total Account Value: ${observation['total_account_value']:.2f}")
        lines.append("")
        lines.append("Balances:")
        for currency, amount in observation['balance']['total'].items():
            if amount > 0 or currency == 'USDT':
                lines.append(f"  {currency}: {amount:.4f}")
        lines.append("")
        for symbol, data in observation['symbols'].items():
            lines.append(f"{symbol}:")
            lines.append(f"  Price: ${data['current_price']:.2f}")
            ind = data['indicators']
            lines.append(f"  SMA50: ${ind['sma_50']:.2f} | SMA200: ${ind['sma_200']:.2f}")
            lines.append(f"  RSI(14): {ind['rsi_14']:.1f}")
            lines.append(f"  MACD: {ind['macd']['macd']:.2f} | Signal: {ind['macd']['signal']:.2f}")
        return "\n".join(lines)


def run_simulation_cycle():
    print("\n" + "=" * 60)
    print("SIMULATION MODE - No API keys configured")
    print("=" * 60)
    print("Running simulated trading cycle to demonstrate agent behavior...\n")
    
    simulator = TradingSimulator()
    
    agents_config = [
        ('Grok', 'prompts/strategy_comprehensive_grok.txt'),
        ('ChatGPT', 'prompts/strategy_comprehensive_chatgpt.txt'),
        ('Gemini', 'prompts/strategy_comprehensive_gemini.txt')
    ]
    
    observation = simulator.generate_mock_observation()
    
    print("-" * 60)
    print("MARKET OBSERVATION (Simulated)")
    print("-" * 60)
    print(simulator.format_observation_for_display(observation))
    print("")
    
    for agent_name, prompt_file in agents_config:
        print("-" * 60)
        print(f"AGENT: {agent_name}")
        print("-" * 60)
        
        if os.path.exists(prompt_file):
            print(f"Strategy file: {prompt_file}")
        else:
            print(f"Strategy file: (using default prompt)")
        
        decision = simulator.generate_simulated_decision(agent_name, observation)
        
        print(f"\nDecision:")
        print(f"  Action: {decision['action'].upper()}")
        if decision['symbol']:
            print(f"  Symbol: {decision['symbol']}")
        if decision['size']:
            print(f"  Size: {decision['size']}")
        if decision['stop_loss']:
            print(f"  Stop Loss: ${decision['stop_loss']:.2f}")
        if decision['take_profit']:
            print(f"  Take Profit: ${decision['take_profit']:.2f}")
        print(f"\nRationale: {decision['rationale']}")
        print("")
    
    print("=" * 60)
    print("SIMULATION COMPLETE")
    print("=" * 60)
    print("\nTo enable live trading, configure the following API keys:")
    print("  - OPENAI_API_KEY (for ChatGPT)")
    print("  - GEMINI_API_KEY (for Gemini)")
    print("  - XAI_API_KEY (for Grok)")
    print("  - KRAKEN_API_KEY_<AGENT> and KRAKEN_API_SECRET_<AGENT>")
    print("\nRestart the trading engine after configuring keys.")
