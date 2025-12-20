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

### Full Deployment Mandate (Active)
- **Minimum Trade:** 15% of equity (~$1,500)
- **Maximum Trade:** 35% of equity (~$3,500)
- **Target:** Hold 3-6 positions simultaneously
- **Full Sweep:** Agents query up to 6 times per cycle until cash < $1,500
- **Exit Rules:** Slope turns negative, Z-Score > 0, or 3% hard stop
- **RSI > 70 is NOT a sell signal** (momentum in crypto)

### Risk Parameters
- Max 35% of account value per trade
- One position per symbol at a time
- Stop-loss required for buy/sell orders
- 3% hard stop enforced at engine level
- No shorting allowed

### Scheduling
- Runs every 15 minutes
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

## API Endpoints

### `/api/state` - Full State JSON API
Returns 100% of the dashboard data as JSON for external applications (React dashboard, mobile app, etc).

**Response Structure:**
```json
{
  "generated_at": "2025-12-16T20:36:49.127278",
  "system_status": {
    "status": "RUNNING",
    "started": "2025-12-16T09:01:48Z",
    "last_cycle": "2025-12-16T20:36:49Z",
    "interval_minutes": 15,
    "cycles_completed": 5,
    "stop_loss_triggers_3h": 0
  },
  "leaderboard": [{
    "rank": 1, "agent": "Grok", "strategy": "Ichimoku",
    "return_pct": 0.05, "max_drawdown_pct": 0.004,
    "win_rate": 50.0, "total_trades": 2, "sharpe_ratio": -132.36
  }],
  "agents": [{
    "agent_id": "grok_ichimoku", "agent": "Grok", "strategy": "Ichimoku",
    "starting_balance": 10000.0, "cash_balance": 9800.0,
    "total_value": 10005.28, "positions_value": 205.28,
    "return_pct": 0.05, "total_trades": 2, "buys": 1, "closes": 1, "holds": 3,
    "is_failed": false, "failed_at": null, "failure_reason": null
  }],
  "positions": [{
    "agent": "Grok", "strategy": "Ichimoku", "symbol": "BTC/USDT",
    "side": "LONG", "size": 0.001, "entry_price": 100000.0,
    "current_price": 100500.0, "notional": 100.50,
    "unrealized_pnl": 0.50, "pnl_pct": 0.5,
    "stop_loss": 99000.0, "take_profit": 105000.0,
    "confidence": 0.75, "original_thesis": "Z-Score -2.1 shows oversold...",
    "opened_at": "2025-12-16T10:00:00Z"
  }],
  "recent_trades": [{
    "timestamp": "2025-12-16T09:15:00Z",
    "agent": "Grok", "strategy": "Ichimoku", "symbol": "BTC/USDT",
    "action": "BUY", "notional": 100.0, "size": 0.001,
    "entry_price": 100000.0, "exit_price": null,
    "pnl": 0, "confidence": 0.75, "rationale": "Z-Score -2.1..."
  }],
  "activity_logs": [{
    "timestamp": "2025-12-16T09:15:00Z",
    "agent": "Grok", "strategy": "Ichimoku",
    "action": "BUY", "symbol": "BTC/USDT",
    "rationale": "Full rationale text...",
    "confidence": 0.75, "pnl": null
  }],
  "summary": {
    "leader": "Grok-Ichimoku", "leader_return_pct": 0.05,
    "most_active": "ChatGPT-Comprehensive", "most_active_trades": 5,
    "most_conservative": "Gemini-Pattern", "most_conservative_trades": 1,
    "total_trades": 15, "rationale_coverage_pct": 100.0
  },
  "market_data": {
    "BTC/USDT": {
      "current_price": 100500.0,
      "change_24h_pct": 2.5,
      "high_24h": 101000.0,
      "low_24h": 99000.0,
      "volume_24h": 1500000000.0,
      "indicators": {
        "z_score_price": -0.5, "z_score_volume": 1.2,
        "linear_slope": 0.03, "vwap": 100200.0, "vwap_distance": 0.003,
        "adx": 25.5, "rsi": 45.0,
        "macd": 50.0, "macd_signal": 45.0, "macd_histogram": 5.0,
        "sma_20": 100000.0, "sma_50": 99500.0,
        "ema_12": 100300.0, "ema_26": 100100.0,
        "bollinger_upper": 102000.0, "bollinger_middle": 100000.0, "bollinger_lower": 98000.0,
        "atr": 500.0
      },
      "regime": {
        "is_trending": true,
        "volatility_squeeze": false,
        "trend_direction": "bullish"
      }
    }
  }
}
```

### `/admin/reset_db_force` - Reset Arena (Development Only)
Wipes all arena data and resets agent balances to $10,000. Use for development testing only.

### `/dashboard` - Web Dashboard
HTML dashboard showing real-time leaderboard, positions, trades, and rationale feed.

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
