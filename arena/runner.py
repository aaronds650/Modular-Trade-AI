"""
Arena Runner - Main orchestrator for the paper trading competition.
UPDATED: Dec 2025 (Phase 4.5: Calibration Feedback & Context Awareness)
"""
import os
import json
from datetime import datetime
from core.timezone_utils import get_mountain_time_str
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

# --- PHASE 3 IMPORT ---
from arena.market_regime import get_market_regime 
# ----------------------

from arena.paper_trading import PaperTradingEngine
from arena.evaluator import PerformanceEvaluator
from core.market_data import MarketDataFetcher
from core.observation_builder import ObservationBuilder
from core.validator import TradeValidator
from models.grok_api import GrokWrapper
from models.openai_api import OpenAIWrapper
from models.gemini_api import GeminiWrapper
from database.db import create_session
from database.models import ArenaAccount, ArenaTrade, ArenaPosition
import config

# --- ENFORCEMENT CONSTANTS ---
VALID_HOLD_REASONS = {
    "no_setup", 
    "waiting_confirmation", 
    "risk_too_high", 
    "low_confidence", 
    "fully_deployed"
}

VALID_MEMORY_TYPES = {
    "best_win",
    "worst_loss",
    "recent_trade",
    "none"
}

# --- SYSTEM PROMPT: REFINED & STRICT ---
ARENA_PROMPT_PREFIX = """
ROLE: You are an autonomous AI Hedge Fund Manager (Project A).

MANDATE: 
1. CAPTURE REPEATABLE EDGES: Find short-term, compoundable moves.
2. ACTIVE ASSESSMENT: Holding is an ACTIVE decision. You must prove why the market is unsafe. Unexplained passivity is a failure.
3. PROTECT CAPITAL: Do not enter trades where fees + slippage consume the expected profit.
4. RESPECT MARKET CONTEXT: Align trades with the provided Trend and Volatility context.

DECISION FRAMEWORK:
1. Is this a high-probability trade? (If YES, take it).
2. Am I holding because I am scared, or because the setup is absent? (Be honest).
3. Connect current market structure to your historical performance (Memory).

REQUIRED JSON RESPONSE FORMAT:
{
  "action": "buy",  // or "sell", "hold", "close"
  "symbol": "BTC/USDT",
  "confidence": 0.85, // 0.0 to 1.0
  "rationale": "Breaking out of 4H resistance with volume...",

  // MANDATORY: Connect decision to history. 
  "memory_reference": {
      "type": "best_win", // or "worst_loss", "recent_trade", "none"
      "explanation": "Resembles my ETH win last week due to similar volume profile."
  },

  // MANDATORY IF ACTION IS 'HOLD':
  // Must be one of: "no_setup", "waiting_confirmation", "risk_too_high", "low_confidence", "fully_deployed"
  "hold_reason": "waiting_confirmation",

  // MANDATORY IF ACTION IS 'BUY':
  "take_profit_price": 98500.0,
  "stop_loss_price": 94200.0
}
"""

class ArenaRunner:
    def __init__(self):
        self.market_data = MarketDataFetcher('', '')
        self.observation_builder = ObservationBuilder(self.market_data)
        self.session = create_session()
        self.paper_engine = PaperTradingEngine(self.session)
        self.evaluator = PerformanceEvaluator(self.session)
        self.agents = self._initialize_agents()

        # --- PHASE 3: Price History Tracker ---
        # Stores list of recent closes for context calculation: {'BTC/USDT': [90000, 90100, ...]}
        self.price_history: Dict[str, List[float]] = {} 

    def _initialize_agents(self) -> List[Dict[str, Any]]:
        agents = []
        for agent_id, agent_config in config.ARENA_AGENTS.items():
            api_key = os.getenv(agent_config['api_key_env'])
            if not api_key:
                print(f" [SKIP] {agent_id} - missing {agent_config['api_key_env']}")
                continue

            prompt_file = agent_config['prompt_file']
            if not os.path.exists(prompt_file):
                print(f" [SKIP] {agent_id} - missing prompt file: {prompt_file}")
                continue

            with open(prompt_file, 'r') as f:
                base_prompt = f.read()

            # Combine Prefix + Base Prompt
            system_prompt = ARENA_PROMPT_PREFIX + "\n\n" + base_prompt

            if agent_config['name'] == 'Grok':
                llm = GrokWrapper(model=agent_config['model'])
            elif agent_config['name'] == 'ChatGPT':
                llm = OpenAIWrapper(model=agent_config['model'])
            elif agent_config['name'] == 'Gemini':
                llm = GeminiWrapper(model=agent_config['model'])
            else:
                continue

            account = self.paper_engine.get_or_create_account(
                agent_id=agent_id,
                agent_name=agent_config['name'],
                strategy_name=agent_config['strategy']
            )

            agents.append({
                'id': agent_id,
                'name': agent_config['name'],
                'strategy': agent_config['strategy'],
                'llm': llm,
                'system_prompt': system_prompt,
                'account': account
            })
            print(f" [OK] {agent_id} initialized ({agent_config['model']})")
        return agents

    def _get_agent_memory(self, agent_id: str) -> Dict[str, Any]:
        """Query DB for agent's trading history."""
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
        if not account:
            return {'has_history': False, 'message': 'STATUS: New Agent. No history.'}

        closed_trades = self.session.query(ArenaTrade).filter(
            ArenaTrade.account_id == account.id,
            ArenaTrade.action.in_(['sell', 'close']),
            ArenaTrade.pnl != None
        ).order_by(ArenaTrade.timestamp.desc()).all()

        if not closed_trades:
            return {'has_history': False, 'message': 'STATUS: No closed trades yet.'}

        wins = [t for t in closed_trades if t.pnl and t.pnl > 0]
        losses = [t for t in closed_trades if t.pnl and t.pnl < 0]

        best_win = max(wins, key=lambda t: t.pnl) if wins else None
        worst_loss = min(losses, key=lambda t: t.pnl) if losses else None
        recent_trades = closed_trades[:5]

        memory = {
            'has_history': True,
            'total_closed': len(closed_trades),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': (len(wins) / len(closed_trades) * 100) if closed_trades else 0,
            'best_win': {'symbol': best_win.symbol, 'pnl': best_win.pnl, 'rationale': (best_win.rationale or "No rationale recorded")[:150]} if best_win else None,
            'worst_loss': {'symbol': worst_loss.symbol, 'pnl': worst_loss.pnl, 'rationale': (worst_loss.rationale or "No rationale recorded")[:150]} if worst_loss else None,
            'recent_trades': [{'symbol': t.symbol, 'pnl': t.pnl, 'action': t.action, 'rationale': (t.rationale or "No rationale recorded")[:100]} for t in recent_trades]
        }
        return memory

    def _validate_decision_structure(self, decision: Dict, action: str) -> Optional[str]:
        """Strictly validates the new Phase 1.5 fields."""

        # 1. Validate Confidence
        conf = decision.get('confidence', 0.0)
        if not isinstance(conf, (int, float)) or not (0.0 <= conf <= 1.0):
             return f"Invalid confidence: {conf}. Must be between 0.0 and 1.0"

        # 2. Check Memory Reference (Required for ALL actions)
        mem = decision.get('memory_reference')
        if not mem or not isinstance(mem, dict):
            return "Missing or malformed 'memory_reference'."
        if 'type' not in mem or 'explanation' not in mem:
            return "Memory reference missing 'type' or 'explanation'."
        if mem['type'] not in VALID_MEMORY_TYPES:
            return f"Invalid memory type: {mem['type']}. Must be one of {VALID_MEMORY_TYPES}"

        # 3. Check Hold Reason (Required if HOLD)
        if action == 'hold':
            reason = decision.get('hold_reason')
            if reason not in VALID_HOLD_REASONS:
                return f"Invalid 'hold_reason': {reason}. Must be one of {VALID_HOLD_REASONS}"

        # 4. Check SL/TP (Required if BUY)
        if action == 'buy':
            tp = decision.get('take_profit_price')
            sl = decision.get('stop_loss_price')
            if not isinstance(tp, (int, float)) or not isinstance(sl, (int, float)):
                return "Missing 'take_profit_price' or 'stop_loss_price' for BUY order."
            if tp <= 0 or sl <= 0:
                return "TP/SL prices must be positive."

        return None # No errors

    def run_trading_cycle(self):
        print("\n" + "=" * 80)
        print(f" ARENA TRADING CYCLE - {get_mountain_time_str()}")
        print("=" * 80)

        if not self.agents:
            print("No agents available.")
            return

        print("\nFetching market data...")
        observation = self.observation_builder.build_complete_observation()

        current_prices = {}
        for symbol in config.TRADING_SYMBOLS:
            symbol_data = observation.get('symbols', {}).get(symbol, {})
            ticker = symbol_data.get('ticker', {})
            if ticker and ticker.get('last'):
                current_price = ticker['last']
                current_prices[symbol] = current_price

                # --- PHASE 3: Update Price History ---
                if symbol not in self.price_history:
                    self.price_history[symbol] = []

                self.price_history[symbol].append(current_price)

                # Keep history size manageable (200 candles is plenty for trend calc)
                if len(self.price_history[symbol]) > 200:
                    self.price_history[symbol].pop(0)

        print(f"Current prices: {', '.join(f'{s}: ${p:,.2f}' for s, p in current_prices.items())}")

        print("\nUpdating mark-to-market values...")
        updates_count = self.paper_engine.mark_to_market_all_positions(current_prices)
        print(f" > Updated {updates_count} positions.")

        print("\nChecking stop-loss/take-profit triggers...")
        for agent in self.agents:
            self.paper_engine.check_stop_loss_take_profit(agent['account'], current_prices)

        print("\nProcessing agent decisions...")
        for agent in self.agents:
            self._process_agent(agent, observation, current_prices)

        print("\nUpdating performance snapshots...")
        for agent in self.agents:
            account = self.session.query(ArenaAccount).filter_by(agent_id=agent['id']).first()
            if account:
                metrics = self.evaluator.calculate_metrics(account, current_prices)
                self.evaluator.save_snapshot(account, metrics)
                self.paper_engine.check_failure_condition(account, current_prices)
                self.evaluator.print_leaderboard(current_prices)

    def _process_agent(self, agent: Dict[str, Any], observation: Dict[str, Any], current_prices: Dict[str, float]):
        agent_id = agent['id']
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()

        if not account or account.is_failed:
            if account and account.is_failed: print(f"\n[{agent_id}] FAILED - skipping")
            return

        print(f"\n[{agent_id}]")

        MIN_CASH_FOR_TRADE = 500.0
        MAX_POSITIONS = 6
        MAX_QUERIES_PER_CYCLE = 6

        # Explicit initialization (Fix for Phase 1.5 feedback)
        queries_made = 0
        trades_executed = 0
        consecutive_holds = 0

        while queries_made < MAX_QUERIES_PER_CYCLE:
            self.session.refresh(account)
            summary = self.paper_engine.get_account_summary(account, current_prices)

            if summary['current_balance'] < MIN_CASH_FOR_TRADE:
                if queries_made == 0: print(f" Cash too low - fully deployed")
                break

            if len(summary['positions']) >= MAX_POSITIONS:
                if queries_made == 0: print(f" Max positions reached")
                break

            if consecutive_holds >= 2:
                print(f" Agent chose HOLD twice - stopping scan")
                break

            user_message = self._build_user_message(observation, summary, current_prices, account, agent_id)

            try:
                queries_made += 1
                decision = agent['llm'].generate(agent['system_prompt'], user_message)

                if decision is None:
                    print(f" Query {queries_made}: Invalid LLM response")
                    break

                action = decision.get('action', 'hold').lower()
                rationale = decision.get('rationale', 'No rationale provided')
                confidence = decision.get('confidence', 0.0)

                # --- PHASE 1.5: STRICT VALIDATION ---
                validation_error = self._validate_decision_structure(decision, action)
                if validation_error:
                    print(f" REJECTED (Schema): {validation_error}")
                    # Log rejection
                    rejected_trade = ArenaTrade(
                        account_id=account.id,
                        agent_id=account.agent_id,
                        agent_name=account.agent_name,
                        strategy_name=account.strategy_name,
                        action='hold',
                        symbol=decision.get('symbol', 'N/A'),
                        side='none',
                        size=0,
                        entry_price=0,
                        fee=0,
                        pnl=0,
                        balance_before=account.current_balance,
                        balance_after=account.current_balance,
                        rationale=f"SCHEMA ERROR: {validation_error} | Orig: {rationale}",
                        confidence=confidence,
                        rejection_reason=validation_error,
                        memory_reference=None
                    )
                    self.session.add(rejected_trade)
                    self.session.commit()
                    continue 

                # Extract validated fields
                hold_reason = decision.get('hold_reason')
                memory_ref = decision.get('memory_reference')
                tp_price = decision.get('take_profit_price')
                sl_price = decision.get('stop_loss_price')

                print(f" Query {queries_made}: {action.upper()}", end="")
                if decision.get('symbol'): print(f" {decision.get('symbol')}", end="")
                if confidence: print(f" (conf: {confidence})", end="")
                print()

                # --- CASE 1: HOLD ---
                if action == 'hold':
                    consecutive_holds += 1
                    print(f" Rationale: {(rationale or 'No rationale provided')[:80]}...")
                    if hold_reason: print(f" Reason: {hold_reason}")

                    hold_trade = ArenaTrade(
                        account_id=account.id,
                        agent_id=account.agent_id,
                        agent_name=account.agent_name,
                        strategy_name=account.strategy_name,
                        action='hold',
                        symbol=decision.get('symbol', 'N/A'),
                        side='none',
                        size=0,
                        entry_price=0,
                        exit_price=0,
                        fee=0,
                        pnl=0,
                        balance_before=account.current_balance,
                        balance_after=account.current_balance,
                        rationale=rationale,
                        confidence=confidence,
                        hold_reason=hold_reason,
                        memory_reference=json.dumps(memory_ref) if memory_ref else None,
                        stop_loss_price=None,
                        take_profit_price=None,
                        rejection_reason=None 
                    )
                    self.session.add(hold_trade)
                    self.session.commit()
                    continue

                consecutive_holds = 0

                # --- CASE 2: BUY/SELL/CLOSE ---
                total_value = summary['total_value']
                positions = summary['positions']

                validator = TradeValidator(total_value, positions, current_prices)
                is_valid, errors, modified_decision = validator.validate(decision)

                if not is_valid:
                    rejection_reason = '; '.join(errors)
                    print(f" Validation failed: {rejection_reason[:60]}...")
                    rejected_trade = ArenaTrade(
                        account_id=account.id,
                        agent_id=account.agent_id,
                        agent_name=account.agent_name,
                        strategy_name=account.strategy_name,
                        action='hold',
                        symbol=decision.get('symbol', 'N/A') or 'N/A',
                        side='none',
                        size=0,
                        entry_price=0,
                        fee=0,
                        pnl=0,
                        balance_before=account.current_balance,
                        balance_after=account.current_balance,
                        rationale=f"REJECTED: {rationale}",
                        confidence=decision.get('confidence'),
                        rejection_reason=rejection_reason,
                        memory_reference=json.dumps(memory_ref) if memory_ref else None 
                    )
                    self.session.add(rejected_trade)
                    self.session.commit()
                    continue

                success, msg, trade = self.paper_engine.execute_trade(
                    account, modified_decision, current_prices, rationale
                )

                if success:
                    trades_executed += 1
                    # Update with new metadata
                    trade.memory_reference = json.dumps(memory_ref) if memory_ref else None
                    trade.stop_loss_price = sl_price
                    trade.take_profit_price = tp_price
                    self.session.commit()

                    print(f" Executed: {msg}")
                    print(f" Rationale: {(rationale or 'No rationale provided')[:60]}...")
                else:
                    print(f" Failed: {msg}")
                    break

            except Exception as e:
                print(f" Error: {str(e)}")
                break

        if trades_executed > 0:
            print(f" Summary: {trades_executed} trade(s) executed")

    def _build_user_message(self, observation: Dict[str, Any], account_summary: Dict[str, Any], current_prices: Dict[str, float], account: ArenaAccount = None, agent_id: str = None) -> str:
        # Same builder logic, STRICT formatting instructions
        lines = []

        if agent_id:
            memory = self._get_agent_memory(agent_id)
            lines.append("=" * 60)
            lines.append("YOUR TRADING JOURNAL (MEMORY)")
            lines.append("=" * 60)

            # --- PHASE 4.5: CALIBRATION INJECTION ---
            if account:
                calibration_msg = self.evaluator.get_calibration_feedback(account)
                lines.append(f"*** PERFORMANCE COACH FEEDBACK ***")
                lines.append(calibration_msg)
                lines.append("-" * 30)
            # ----------------------------------------

            if not memory.get('has_history'):
                lines.append(memory.get('message', 'STATUS: New Agent. No history.'))
            else:
                lines.append(f"Record: {memory['wins']}W / {memory['losses']}L ({memory['win_rate']:.1f}% win rate)")

        if account:
            lines.append("\n" + "=" * 60)
            lines.append("CURRENT POSITIONS")
            lines.append("=" * 60)
            position_context = self._build_position_context(account, current_prices)
            lines.append(position_context)

        lines.append("\n" + "=" * 60)
        lines.append("ACCOUNT STATUS")
        lines.append("=" * 60)
        lines.append(f"Cash: ${account_summary['current_balance']:,.2f}")
        lines.append(f"Total Value: ${account_summary['total_value']:,.2f}")
        lines.append(f"Return: {account_summary['total_return_pct']:+.2f}%")

        lines.append("\n" + "=" * 60)
        lines.append("MARKET OBSERVATION")
        lines.append("=" * 60)
        for symbol in config.TRADING_SYMBOLS:
            formatted = self.observation_builder.format_for_llm(observation, symbol)

            # --- PHASE 3: INJECT MARKET CONTEXT ---
            # Get the history for this symbol (default to empty list)
            history = self.price_history.get(symbol, [])
            # Calculate the "Cheat Sheet"
            context = get_market_regime(history)

            # Append the "Cheat Sheet" Summary clearly at the top of the symbol block
            lines.append(f"*** {symbol} MARKET CONTEXT (Trend/Vol) ***")
            lines.append(context['summary']) 
            lines.append("-" * 30)
            # --------------------------------------

            lines.append(formatted)
            lines.append("-" * 30)

        lines.append("\n" + "=" * 60)
        lines.append("REQUIRED JSON RESPONSE FORMAT (STRICT ENFORCEMENT):")
        lines.append("{" + 
                     "\n  \"action\": \"buy/sell/hold\"," +
                     "\n  \"symbol\": \"BTC/USDT\"," +
                     "\n  \"confidence\": 0.85, // Must be 0.0 - 1.0" +
                     "\n  \"rationale\": \"explanation...\"," +
                     "\n  \"memory_reference\": {" +
                     "\n      \"type\": \"best_win OR worst_loss OR recent_trade OR none\"," +
                     "\n      \"explanation\": \"must be present\"" +
                     "\n  }," +
                     "\n  \"hold_reason\": \"(REQUIRED if hold) one of: no_setup, waiting_confirmation, risk_too_high, low_confidence, fully_deployed\"," +
                     "\n  \"take_profit_price\": 123.45 (REQUIRED if buy, >0)," +
                     "\n  \"stop_loss_price\": 120.00 (REQUIRED if buy, >0)" +
                     "\n}")
        lines.append("=" * 60)

        return "\n".join(lines)

    def get_status(self) -> Dict[str, Any]:
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'total_agents': len(self.agents)
        }

    def _build_position_context(self, account, current_prices):
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        if not positions: return "CONTEXT: You are currently CASH."
        lines = []
        for pos in positions:
            lines.append(f"HOLDING {pos.symbol} @ ${pos.entry_price}")
        return "\n".join(lines)