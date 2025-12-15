import os
from typing import List, Dict

TRADING_SYMBOLS: List[str] = [
    'BTC/USDT',   # Bitcoin
    'ETH/USDT',   # Ethereum
    'XRP/USDT',   # Ripple
    'BNB/USDT',   # Binance Coin
    'SOL/USDT',   # Solana
    'DOGE/USDT',  # Dogecoin
    'ADA/USDT',   # Cardano
    'AVAX/USDT',  # Avalanche
    'LINK/USDT',  # Chainlink
    'DOT/USDT',   # Polkadot
    'TRX/USDT',   # Tron
    'MATIC/USDT', # Polygon
    'LTC/USDT',   # Litecoin
    'SHIB/USDT',  # Shiba Inu
]

CANDLE_TIMEFRAME: str = '5m'
CANDLE_LIMIT: int = 150

MAX_POSITION_PERCENT: float = 0.10
ALLOW_SHORTING: bool = False
REQUIRE_STOP_LOSS: bool = True

SCHEDULER_INTERVAL_MINUTES: int = 15

ARENA_MODE: bool = True
ARENA_STARTING_BALANCE: float = 10000.0
ARENA_TRADING_FEE_PERCENT: float = 0.1
ARENA_FAILURE_THRESHOLD_PERCENT: float = 40.0

ARENA_AGENTS: Dict[str, dict] = {
    'grok_comprehensive': {
        'name': 'Grok',
        'strategy': 'Comprehensive',
        'model': 'grok-3-mini',
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_grok.txt'
    },
    'grok_pattern': {
        'name': 'Grok',
        'strategy': 'Pattern',
        'model': 'grok-3-mini',
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_grok.txt'
    },
    'grok_ichimoku': {
        'name': 'Grok',
        'strategy': 'Ichimoku',
        'model': 'grok-3-mini',
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_ichimoku_grok.txt'
    },
    'chatgpt_comprehensive': {
        'name': 'ChatGPT',
        'strategy': 'Comprehensive',
        'model': 'gpt-4o',
        'api_key_env': 'OPENAI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_chatgpt.txt'
    },
    'chatgpt_pattern': {
        'name': 'ChatGPT',
        'strategy': 'Pattern',
        'model': 'gpt-4o',
        'api_key_env': 'OPENAI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_chatgpt.txt'
    },
    'gemini_comprehensive': {
        'name': 'Gemini',
        'strategy': 'Comprehensive',
        'model': 'gemini-2.0-flash',
        'api_key_env': 'GEMINI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_gemini.txt'
    },
    'gemini_pattern': {
        'name': 'Gemini',
        'strategy': 'Pattern',
        'model': 'gemini-2.0-flash',
        'api_key_env': 'GEMINI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_gemini.txt'
    }
}

AGENTS = {
    'grok': {
        'name': 'Grok',
        'model': 'grok-beta',
        'api_key_env': 'XAI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_GROK',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_GROK',
        'prompt_file': 'prompts/strategy_comprehensive_grok.txt'
    },
    'chatgpt': {
        'name': 'ChatGPT',
        'model': 'gpt-4o',
        'api_key_env': 'OPENAI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_CHATGPT',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_CHATGPT',
        'prompt_file': 'prompts/strategy_comprehensive_chatgpt.txt'
    },
    'gemini': {
        'name': 'Gemini',
        'model': 'gemini-1.5-pro',
        'api_key_env': 'GEMINI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_GEMINI',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_GEMINI',
        'prompt_file': 'prompts/strategy_comprehensive_gemini.txt'
    }
}

DATABASE_URL: str = os.getenv('DATABASE_URL', '')

RATE_LIMIT_DELAY: float = 0.5
