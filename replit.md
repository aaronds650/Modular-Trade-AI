# AI Trading Engine

## Overview
A modular Python backend system for autonomous cryptocurrency trading using multiple LLM agents (Grok, ChatGPT, Gemini) with Kraken API integration. Features Arena Mode for paper trading competitions between AI agents.

## Project Structure
```
/agents           - Trading agent implementations
  grok_agent.py   - Grok-powered trading agent
  chatgpt_agent.py - ChatGPT-powered trading agent  
  gemini_agent.py - Gemini-powered trading agent
/arena            - Arena Mode (Paper Trading Competition)
  runner.py       - Main orchestrator for arena competition
  paper_trading.py - Virtual trading engine with fees and position tracking
  evaluator.py    - Performance metrics and leaderboard
/core             - Core trading functionality
  market_data.py  - Kraken API layer for market data + order flow
  indicators.py   - Technical indicators (SMA, RSI, MACD, Bollinger, ATR, Ichimoku)
  observation_builder.py - Combines all data sources into LLM-ready format
  coingecko.py    - CoinGecko API for market structure + on-chain metrics
  news_sentiment.py - RSS news fetching with LLM sentiment analysis
  social_sentiment.py - Reddit + Fear & Greed index sentiment
  validator.py    - Trade validation and risk rules
  executor.py     - Trade execution via Kraken
  scheduler.py    - APScheduler for 10-min cycles
/models           - LLM API wrappers
  openai_api.py   - OpenAI GPT wrapper
  gemini_api.py   - Google Gemini wrapper
  grok_api.py     - xAI Grok wrapper
/database         - Database models and connections
  models.py       - SQLAlchemy models (includes Arena tables)
  db.py           - Database session management
/prompts          - Strategy prompt files (user-defined)
  strategy_comprehensive_*.txt - Full analysis strategies
  strategy_pattern_*.txt - Pattern recognition strategies
  strategy_ichimoku_grok.txt - Ichimoku-focused strategy
config.py         - Configuration settings
main.py           - Application entry point
```

## Arena Mode (Default)
Paper trading competition between 7 AI agents:
- **Grok**: Comprehensive, Pattern, Ichimoku strategies (grok-3-mini)
- **ChatGPT**: Comprehensive, Pattern strategies (gpt-4o)
- **Gemini**: Comprehensive, Pattern strategies (gemini-2.0-flash)

### Arena Settings
- Starting Balance: $10,000 per agent
- Trading Fee: 0.1%
- Failure Threshold: 40% loss
- Cycle Interval: 15 minutes

### Performance Metrics
- Total Return %
- Max Drawdown %
- Win Rate
- Sharpe Ratio (after multiple cycles)
- Risk-Adjusted Return

### Arena Database Tables
- arena_accounts - Virtual accounts for each agent
- arena_positions - Open positions
- arena_trades - Trade history with rationale
- arena_snapshots - Performance snapshots for metrics

## Configuration

### Trading Symbols (Kraken-Validated)
- BTC/USDT, ETH/USDT, SOL/USDT, XRP/USDT, BNB/USDT
- ADA/USDT, DOGE/USDT, DOT/USDT, AVAX/USDT, LINK/USDT
- No stablecoins - agents may trade any of these based on conviction and signals
- Note: TRX, MATIC, SHIB, LTC removed (not available on Kraken)

### Risk Parameters
- Max 10% of account value per trade
- One position per symbol at a time
- Stop-loss required for buy/sell orders
- No shorting allowed

### Scheduling
- Runs every 10 minutes
- Executes immediately on startup

### Observation Data Sources
- **Market Structure**: BTC dominance, total market cap, top gainers/losers (CoinGecko)
- **On-Chain Metrics**: Price changes, ATH data, market cap rank
- **News Sentiment**: CoinDesk, CoinTelegraph, The Block RSS with LLM summarization
- **Social Sentiment**: Reddit hot posts, Fear & Greed index
- **Order Flow**: Order book depth, bid/ask imbalance, recent trades analysis
- **Technical Indicators**: SMA, EMA, RSI, MACD, Bollinger Bands, ATR, full Ichimoku
- **Price History**: 150 candles per symbol (5-minute timeframe)

## Required Environment Variables

### Kraken API Keys (per agent)
- KRAKEN_API_KEY_GROK, KRAKEN_API_SECRET_GROK
- KRAKEN_API_KEY_CHATGPT, KRAKEN_API_SECRET_CHATGPT
- KRAKEN_API_KEY_GEMINI, KRAKEN_API_SECRET_GEMINI

### LLM API Keys
- OPENAI_API_KEY
- GEMINI_API_KEY
- XAI_API_KEY

## Database Tables
- observations - Market data snapshots
- decisions - Agent trading decisions
- executions - Trade execution records
- balances - Account balance snapshots
- errors - Error logs

## Running the Application
```bash
python main.py
```

## Strategy Prompts
Add your trading strategy prompts to the files in `/prompts/` directory. Each agent loads its prompt from its respective file at runtime.

## LLM Response Format
Agents expect JSON responses in this format:
```json
{
  "action": "buy|sell|close|hold",
  "symbol": "BTC/USDT",
  "size": 0.05,
  "order_type": "market",
  "stop_loss": 50000.0,
  "take_profit": 55000.0,
  "rationale": "brief explanation of why this action was chosen"
}
```

The `rationale` field is required and stored in the database for audit purposes. If missing from LLM output, it defaults to "No rationale provided" and an error is logged.

## Symbol Configuration
Trading symbols are defined in `config.py` under `TRADING_SYMBOLS`. Agents dynamically read this list, so adding new symbols there will automatically make them available to all agents and validators.
