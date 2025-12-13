#!/usr/bin/env python3
"""
Simulation test script to verify the expanded observation pipeline.
Runs a full trading cycle without executing actual trades.
"""
import json
import sys
from datetime import datetime

import config
from core.market_data import MarketDataFetcher
from core.observation_builder import ObservationBuilder
from core.validator import TradeValidator
from models.grok_api import GrokWrapper
from models.openai_api import OpenAIWrapper
from models.gemini_api import GeminiWrapper


def print_section(title: str):
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)


def get_default_prompt():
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
- Always include a 'rationale' field with a human-readable explanation.
- For hold, return {{"action": "hold", "symbol": null, "size": null, "order_type": null, "stop_loss": null, "take_profit": null, "rationale": "reason for holding"}}
"""


def run_simulation():
    warnings = []
    errors = []
    
    print_section("SIMULATION START")
    print(f"Timestamp: {datetime.utcnow().isoformat()}")
    print(f"Trading Symbols: {config.TRADING_SYMBOLS}")
    
    print_section("PHASE 1: GATHERING OBSERVATION DATA")
    print("Initializing market data fetcher (using public API, no auth required for market data)...")
    
    try:
        market_data = MarketDataFetcher('', '')
        observation_builder = ObservationBuilder(market_data)
        
        print("Building complete observation...")
        observation = observation_builder.build_complete_observation()
        
        observation['balance'] = {'total': {'USDT': 10000, 'BTC': 0, 'ETH': 0, 'SOL': 0}, 'free': {'USDT': 10000}}
        observation['total_account_value'] = 10000
        observation['open_positions'] = []
        
        for symbol, data in observation.get('symbols', {}).items():
            ticker = data.get('ticker', {})
            data['current_price'] = ticker.get('last') if ticker else None
        
    except Exception as e:
        errors.append(f"Failed to build observation: {str(e)}")
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        return
    
    print_section("PHASE 2: FULL OBSERVATION JSON FOR BTC/USDT")
    
    btc_observation = {
        'timestamp': observation.get('timestamp'),
        'market_structure': observation.get('market_structure', {}),
        'on_chain_metrics': observation.get('on_chain_metrics', {}),
        'news_sentiment': observation.get('news_sentiment', {}),
        'social_sentiment': observation.get('social_sentiment', {}),
        'symbol_data': observation.get('symbols', {}).get('BTC/USDT', {})
    }
    
    market_structure = observation.get('market_structure', {})
    if not market_structure:
        warnings.append("Market structure data is empty")
    elif not market_structure.get('btc_dominance'):
        warnings.append("BTC dominance is missing from market structure")
    
    on_chain = observation.get('on_chain_metrics', {})
    if not on_chain:
        warnings.append("On-chain metrics are empty")
    elif not on_chain.get('bitcoin'):
        warnings.append("Bitcoin on-chain metrics are missing")
    
    news = observation.get('news_sentiment', {})
    if not news or not news.get('articles'):
        warnings.append("News sentiment articles are empty")
    
    social = observation.get('social_sentiment', {})
    if not social:
        warnings.append("Social sentiment is empty")
    elif not social.get('fear_greed_index'):
        warnings.append("Fear & Greed index is missing")
    
    btc_data = observation.get('symbols', {}).get('BTC/USDT', {})
    if not btc_data:
        errors.append("BTC/USDT symbol data is completely missing")
    else:
        if not btc_data.get('ticker'):
            warnings.append("BTC/USDT ticker data is missing")
        
        candles = btc_data.get('candles', {})
        if not candles.get('data'):
            warnings.append("BTC/USDT candle data is missing")
        elif candles.get('count', 0) < 150:
            warnings.append(f"BTC/USDT only has {candles.get('count')} candles (expected 150)")
        
        indicators = btc_data.get('indicators', {})
        if not indicators:
            warnings.append("BTC/USDT technical indicators are missing")
        else:
            if not indicators.get('ichimoku'):
                warnings.append("Ichimoku indicators are missing")
            if indicators.get('rsi_14') is None:
                warnings.append("RSI indicator is missing")
            if indicators.get('macd') is None:
                warnings.append("MACD indicator is missing")
            if indicators.get('bb_upper') is None:
                warnings.append("Bollinger Bands are missing")
        
        order_flow = btc_data.get('order_flow', {})
        if not order_flow:
            warnings.append("BTC/USDT order flow data is missing")
        else:
            if not order_flow.get('order_book'):
                warnings.append("Order book data is missing")
            if not order_flow.get('recent_trades'):
                warnings.append("Recent trades data is missing")
    
    print(json.dumps(btc_observation, indent=2, default=str))
    
    print_section("PHASE 3: LLM-FORMATTED OBSERVATION FOR BTC/USDT")
    formatted_observation = observation_builder.format_for_llm(observation, 'BTC/USDT')
    print(formatted_observation)
    
    print_section("PHASE 4: AGENT DECISIONS")
    
    system_prompt = get_default_prompt()
    
    lines = []
    lines.append(f"Total Account Value: $10000.00 (SIMULATED)")
    lines.append("\nBalances (SIMULATED):")
    lines.append("  USDT: 10000")
    lines.append("  BTC: 0")
    lines.append("  ETH: 0")
    lines.append("  SOL: 0")
    lines.append("\nOpen Positions: None")
    
    for symbol in config.TRADING_SYMBOLS:
        formatted = observation_builder.format_for_llm(observation, symbol)
        lines.append(formatted)
    
    user_message = "\n".join(lines)
    
    agents_config = [
        ('Grok', GrokWrapper, 'grok-beta', 'XAI_API_KEY'),
        ('ChatGPT', OpenAIWrapper, 'gpt-4o', 'OPENAI_API_KEY'),
        ('Gemini', GeminiWrapper, 'gemini-1.5-pro', 'GEMINI_API_KEY')
    ]
    
    total_value = 10000
    positions = []
    current_prices = {
        symbol: observation.get('symbols', {}).get(symbol, {}).get('current_price')
        for symbol in config.TRADING_SYMBOLS
    }
    validator = TradeValidator(total_value, positions, current_prices)
    
    for agent_name, wrapper_class, model, api_key_env in agents_config:
        print(f"\n{'─' * 40}")
        print(f"AGENT: {agent_name}")
        print(f"{'─' * 40}")
        
        import os
        if not os.getenv(api_key_env):
            warnings.append(f"{agent_name}: API key {api_key_env} not set")
            print(f"WARNING: {api_key_env} not set - skipping {agent_name}")
            continue
        
        try:
            llm = wrapper_class(model=model)
            print(f"Calling {agent_name} LLM...")
            decision = llm.generate(system_prompt, user_message)
            
            if decision is None:
                errors.append(f"{agent_name}: LLM returned None or invalid JSON")
                print(f"ERROR: {agent_name} returned invalid response")
                decision = {'action': 'hold', 'rationale': 'No rationale provided'}
            
            if 'rationale' not in decision or not decision.get('rationale'):
                warnings.append(f"{agent_name}: Response missing rationale field")
                decision['rationale'] = 'No rationale provided'
            
            print(f"\nRaw Decision:")
            print(json.dumps(decision, indent=2))
            
            is_valid, val_errors, modified_decision = validator.validate(decision)
            
            print(f"\nValidation Result: {'PASSED' if is_valid else 'FAILED'}")
            if val_errors:
                for err in val_errors:
                    errors.append(f"{agent_name} validation: {err}")
                    print(f"  - {err}")
            
            print(f"\nFinal Decision:")
            print(f"  Action: {modified_decision.get('action')}")
            print(f"  Symbol: {modified_decision.get('symbol')}")
            print(f"  Size: {modified_decision.get('size')}")
            print(f"  Order Type: {modified_decision.get('order_type')}")
            print(f"  Stop Loss: {modified_decision.get('stop_loss')}")
            print(f"  Take Profit: {modified_decision.get('take_profit')}")
            print(f"\n  RATIONALE: {modified_decision.get('rationale')}")
            
        except Exception as e:
            errors.append(f"{agent_name}: Error during execution - {str(e)}")
            print(f"ERROR: {agent_name} failed - {str(e)}")
            import traceback
            traceback.print_exc()
    
    print_section("PHASE 5: SUMMARY")
    
    print("\n--- WARNINGS ---")
    if warnings:
        for i, w in enumerate(warnings, 1):
            print(f"  {i}. {w}")
    else:
        print("  None")
    
    print("\n--- ERRORS ---")
    if errors:
        for i, e in enumerate(errors, 1):
            print(f"  {i}. {e}")
    else:
        print("  None")
    
    print("\n--- DATA COMPLETENESS CHECK ---")
    checks = [
        ('Market Structure', bool(observation.get('market_structure'))),
        ('On-Chain Metrics', bool(observation.get('on_chain_metrics'))),
        ('News Sentiment', bool(observation.get('news_sentiment', {}).get('articles'))),
        ('Social Sentiment', bool(observation.get('social_sentiment'))),
        ('BTC/USDT Ticker', bool(btc_data.get('ticker'))),
        ('BTC/USDT Candles', bool(btc_data.get('candles', {}).get('data'))),
        ('BTC/USDT Indicators', bool(btc_data.get('indicators'))),
        ('BTC/USDT Ichimoku', bool(btc_data.get('indicators', {}).get('ichimoku'))),
        ('BTC/USDT Order Book', bool(btc_data.get('order_flow', {}).get('order_book'))),
        ('BTC/USDT Recent Trades', bool(btc_data.get('order_flow', {}).get('recent_trades'))),
    ]
    
    for check_name, passed in checks:
        status = "✓ POPULATED" if passed else "✗ MISSING"
        print(f"  {check_name}: {status}")
    
    print("\n" + "=" * 80)
    print(" SIMULATION COMPLETE")
    print("=" * 80)


if __name__ == '__main__':
    run_simulation()
