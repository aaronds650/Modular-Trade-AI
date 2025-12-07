import os
from typing import List

TRADING_SYMBOLS: List[str] = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT']

CANDLE_TIMEFRAME: str = '5m'
CANDLE_LIMIT: int = 150

MAX_POSITION_PERCENT: float = 0.10
ALLOW_SHORTING: bool = False
REQUIRE_STOP_LOSS: bool = True

SCHEDULER_INTERVAL_MINUTES: int = 10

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
