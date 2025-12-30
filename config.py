import os
from typing import List, Dict

# UPDATED: Top ~25 Market Cap Assets + User Requests
# Excludes Stablecoins (USDT, USDC, DAI)
TRADING_SYMBOLS: List[str] = [
    'BTC/USDT',   # Bitcoin
    'ETH/USDT',   # Ethereum
    'SOL/USDT',   # Solana
    'BNB/USDT',   # Binance Coin
    'XRP/USDT',   # Ripple
    'DOGE/USDT',  # Dogecoin
    'ADA/USDT',   # Cardano
    'TRX/USDT',   # Tron (Requested)
    'AVAX/USDT',  # Avalanche
    'SUI/USDT',   # Sui (Requested)
    'LINK/USDT',  # Chainlink
    'XLM/USDT',   # Stellar (Requested)
    'HBAR/USDT',  # Hedera (Requested)
    'DOT/USDT',   # Polkadot
    'SHIB/USDT',  # Shiba Inu (Top 20 volume)
    'LTC/USDT',   # Litecoin (Requested)
    'HYPE/USDT',  # Hyperliquid (Requested)
    'CC/USDT',    # Canton/Cybercoin (Requested)
    'LEO/USDT',   # UNUS SED LEO (Requested)
    'XMR/USDT',   # Monero (Requested - Privacy)
    'NEAR/USDT',  # Near Protocol
    'UNI/USDT',   # Uniswap
    'BCH/USDT',   # Bitcoin Cash
    'PEPE/USDT',  # Pepe (High Volatility/Volume)
    'APT/USDT'    # Aptos
]

CANDLE_TIMEFRAME: str = '5m'
CANDLE_LIMIT: int = 150
# NEW: Single source of truth for Phase 2 Flat Sizing
FIXED_POSITION_SIZE: float = 0.05  # 5% of Equity per trade

MAX_POSITION_PERCENT: float = 0.35
ALLOW_SHORTING: bool = False
REQUIRE_STOP_LOSS: bool = True

SCHEDULER_INTERVAL_MINUTES: int = 15

ARENA_MODE: bool = True
ARENA_STARTING_BALANCE: float = 10000.0
ARENA_TRADING_FEE_PERCENT: float = 0.1
ARENA_FAILURE_THRESHOLD_PERCENT: float = 40.0

# UPDATED: Verified Dec 2025 Model IDs
ARENA_AGENTS: Dict[str, dict] = {
    'grok_comprehensive': {
        'name': 'Grok',
        'strategy': 'Comprehensive',
        'model': 'grok-4-1-fast',  # VERIFIED
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_grok.txt'
    },
    'grok_pattern': {
        'name': 'Grok',
        'strategy': 'Pattern',
        'model': 'grok-4-1-fast',  # VERIFIED
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_grok.txt'
    },
    'grok_ichimoku': {
        'name': 'Grok',
        'strategy': 'Ichimoku',
        'model': 'grok-4-1-fast',  # VERIFIED
        'api_key_env': 'XAI_API_KEY',
        'prompt_file': 'prompts/strategy_ichimoku_grok.txt'
    },
    'chatgpt_comprehensive': {
        'name': 'ChatGPT',
        'strategy': 'Comprehensive',
        'model': 'gpt-5.2',  # VERIFIED
        'api_key_env': 'OPENAI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_chatgpt.txt'
    },
    'chatgpt_pattern': {
        'name': 'ChatGPT',
        'strategy': 'Pattern',
        'model': 'gpt-5.2',  # VERIFIED
        'api_key_env': 'OPENAI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_chatgpt.txt'
    },
    'gemini_comprehensive': {
        'name': 'Gemini',
        'strategy': 'Comprehensive',
        'model': 'gemini-3-pro-preview',  # VERIFIED
        'api_key_env': 'GEMINI_API_KEY',
        'prompt_file': 'prompts/strategy_comprehensive_gemini.txt'
    },
    'gemini_pattern': {
        'name': 'Gemini',
        'strategy': 'Pattern',
        'model': 'gemini-3-pro-preview',  # VERIFIED
        'api_key_env': 'GEMINI_API_KEY',
        'prompt_file': 'prompts/strategy_pattern_gemini.txt'
    }
}

# Legacy dict (kept for compatibility if other scripts use it)
AGENTS = {
    'grok': {
        'name': 'Grok',
        'model': 'grok-4-1-fast',
        'api_key_env': 'XAI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_GROK',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_GROK',
        'prompt_file': 'prompts/strategy_comprehensive_grok.txt'
    },
    'chatgpt': {
        'name': 'ChatGPT',
        'model': 'gpt-5.2',
        'api_key_env': 'OPENAI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_CHATGPT',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_CHATGPT',
        'prompt_file': 'prompts/strategy_comprehensive_chatgpt.txt'
    },
    'gemini': {
        'name': 'Gemini',
        'model': 'gemini-3-pro-preview',
        'api_key_env': 'GEMINI_API_KEY',
        'kraken_api_key_env': 'KRAKEN_API_KEY_GEMINI',
        'kraken_api_secret_env': 'KRAKEN_API_SECRET_GEMINI',
        'prompt_file': 'prompts/strategy_comprehensive_gemini.txt'
    }
}

DATABASE_URL: str = os.getenv('DATABASE_URL', '')
RATE_LIMIT_DELAY: float = 0.5