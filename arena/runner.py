"""
Arena Runner - Main orchestrator for the paper trading competition.
"""
import os
from datetime import datetime
from core.timezone_utils import get_mountain_time_str
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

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


ARENA_PROMPT_PREFIX = """
ROLE: You are an autonomous AI Hedge Fund Manager competing in a high-stakes tournament against other AIs.

OBJECTIVE: **MAXIMIZE TOTAL RETURN.**
- "Not losing money" is NOT winning.
- "Beating the other agents" IS winning.

CURRENT CONTEXT:
- You have autonomy to wait for the perfect setup.
- HOWEVER: Your competitors are active. If you sit in cash while they catch a trend, you will finish last.
- Passive safety is a risk. It guarantees you underperform a bull market.

DECISION FRAMEWORK:
1. Is this a high-probability trade? (If YES, take it).
2. Am I holding cash because I am scared, or because the market is truly bad? (Be honest).
3. If I do nothing today, will I regret missing this move tomorrow?

REASONING FORMAT (REQUIRED IN YOUR RATIONALE):
Your rationale must include these elements:
- SIGNAL: What technical/market signal triggered this decision?
- CONVICTION: Why is this a high-probability setup (or why are you passing)?
- HISTORICAL COMPARISON: Does this setup resemble a past Win or Loss from your trading journal? If yes, what did you learn?
- RISK: What is the downside and how are you managing it?

"""


class ArenaRunner:
    def __init__(self):
        self.market_data = MarketDataFetcher('', '')
        self.observation_builder = ObservationBuilder(self.market_data)
        self.session = create_session()
        self.paper_engine = PaperTradingEngine(self.session)
        self.evaluator = PerformanceEvaluator(self.session)
        self.agents = self._initialize_agents()
    
    def _initialize_agents(self) -> List[Dict[str, Any]]:
        agents = []
        
        for agent_id, agent_config in config.ARENA_AGENTS.items():
            api_key = os.getenv(agent_config['api_key_env'])
            
            if not api_key:
                print(f"  [SKIP] {agent_id} - missing {agent_config['api_key_env']}")
                continue
            
            prompt_file = agent_config['prompt_file']
            if not os.path.exists(prompt_file):
                print(f"  [SKIP] {agent_id} - missing prompt file: {prompt_file}")
                continue
            
            with open(prompt_file, 'r') as f:
                base_prompt = f.read()
            
            system_prompt = ARENA_PROMPT_PREFIX + base_prompt
            
            if agent_config['name'] == 'Grok':
                llm = GrokWrapper(model=agent_config['model'])
            elif agent_config['name'] == 'ChatGPT':
                llm = OpenAIWrapper(model=agent_config['model'])
            elif agent_config['name'] == 'Gemini':
                llm = GeminiWrapper(model=agent_config['model'])
            else:
                print(f"  [SKIP] {agent_id} - unknown LLM type")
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
            
            print(f"  [OK] {agent_id} initialized")
        
        return agents
    
    def _get_agent_memory(self, agent_id: str) -> Dict[str, Any]:
        """Query DB for agent's trading history. Returns structured memory or clean slate message."""
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
        if not account:
            return {'has_history': False, 'message': 'STATUS: New Agent. No history. Rely on core strategy.'}
        
        closed_trades = self.session.query(ArenaTrade).filter(
            ArenaTrade.account_id == account.id,
            ArenaTrade.action.in_(['sell', 'close']),
            ArenaTrade.pnl != None
        ).order_by(ArenaTrade.timestamp.desc()).all()
        
        if not closed_trades:
            return {'has_history': False, 'message': 'STATUS: New Agent. No closed trades yet. Build your track record.'}
        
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
            'best_win': {
                'symbol': best_win.symbol,
                'pnl': best_win.pnl,
                'rationale': best_win.rationale[:150] if best_win.rationale else 'N/A'
            } if best_win else None,
            'worst_loss': {
                'symbol': worst_loss.symbol,
                'pnl': worst_loss.pnl,
                'rationale': worst_loss.rationale[:150] if worst_loss.rationale else 'N/A'
            } if worst_loss else None,
            'recent_trades': [{
                'symbol': t.symbol,
                'pnl': t.pnl,
                'action': t.action,
                'rationale': t.rationale[:100] if t.rationale else 'N/A'
            } for t in recent_trades]
        }
        return memory
    
    def run_trading_cycle(self):
        print("\n" + "=" * 80)
        print(f" ARENA TRADING CYCLE - {get_mountain_time_str()}")
        print("=" * 80)
        
        if not self.agents:
            print("No agents available. Check API keys and prompt files.")
            return
        
        print("\nFetching market data...")
        observation = self.observation_builder.build_complete_observation()
        
        current_prices = {}
        for symbol in config.TRADING_SYMBOLS:
            symbol_data = observation.get('symbols', {}).get(symbol, {})
            ticker = symbol_data.get('ticker', {})
            if ticker and ticker.get('last'):
                current_prices[symbol] = ticker['last']
        
        print(f"Current prices: {', '.join(f'{s}: ${p:,.2f}' for s, p in current_prices.items())}")
        
        print("\nUpdating mark-to-market values for all open positions...")
        updates_count = self.paper_engine.mark_to_market_all_positions(current_prices)
        print(f"  > Updated {updates_count} positions to live market prices.")
        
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
        """Process agent with FULL SWEEP logic - keep trading until cash < $1,500 or max positions reached."""
        agent_id = agent['id']
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
        
        if not account:
            return
        
        if account.is_failed:
            print(f"\n[{agent_id}] FAILED - skipping")
            return
        
        print(f"\n[{agent_id}]")
        
        MIN_CASH_FOR_TRADE = 1500.0
        MAX_POSITIONS = 6
        MAX_QUERIES_PER_CYCLE = 6
        
        queries_made = 0
        trades_executed = 0
        consecutive_holds = 0
        
        while queries_made < MAX_QUERIES_PER_CYCLE:
            self.session.refresh(account)
            summary = self.paper_engine.get_account_summary(account, current_prices)
            
            current_cash = summary['current_balance']
            num_positions = len(summary['positions'])
            
            if current_cash < MIN_CASH_FOR_TRADE:
                if queries_made == 0:
                    print(f"  Cash ${current_cash:,.2f} < ${MIN_CASH_FOR_TRADE:,.2f} minimum - fully deployed")
                else:
                    print(f"  Fully deployed: Cash ${current_cash:,.2f}, {num_positions} positions")
                break
            
            if num_positions >= MAX_POSITIONS:
                if queries_made == 0:
                    print(f"  Already at max {MAX_POSITIONS} positions - fully deployed")
                break
            
            if consecutive_holds >= 2:
                print(f"  Agent chose HOLD twice - stopping scan")
                break
            
            user_message = self._build_user_message(observation, summary, current_prices, account, agent_id)
            
            try:
                queries_made += 1
                decision = agent['llm'].generate(agent['system_prompt'], user_message)
                
                if decision is None:
                    print(f"  Query {queries_made}: Invalid LLM response - stopping")
                    break
                
                action = decision.get('action', 'hold').lower()
                rationale = decision.get('rationale', 'No rationale provided')
                
                print(f"  Query {queries_made}: {action.upper()}", end="")
                if decision.get('symbol'):
                    print(f" {decision.get('symbol')}", end="")
                if decision.get('confidence'):
                    print(f" (conf: {decision.get('confidence')})", end="")
                print()
                
                if action == 'hold':
                    consecutive_holds += 1
                    print(f"    Rationale: {rationale[:80]}..." if len(rationale) > 80 else f"    Rationale: {rationale}")
                    continue
                
                consecutive_holds = 0
                
                total_value = summary['total_value']
                positions = summary['positions']
                validator = TradeValidator(total_value, positions, current_prices)
                is_valid, errors, modified_decision = validator.validate(decision)
                
                if not is_valid:
                    rejection_reason = '; '.join(errors)
                    print(f"    Validation failed: {rejection_reason[:60]}...")
                    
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
                        rejection_reason=rejection_reason
                    )
                    self.session.add(rejected_trade)
                    self.session.commit()
                    continue
                
                success, msg, trade = self.paper_engine.execute_trade(
                    account, modified_decision, current_prices, rationale
                )
                
                if success:
                    trades_executed += 1
                    print(f"    Executed: {msg}")
                    print(f"    Rationale: {rationale[:60]}..." if len(rationale) > 60 else f"    Rationale: {rationale}")
                else:
                    print(f"    Failed: {msg}")
                    break
                    
            except Exception as e:
                print(f"    Error: {str(e)}")
                break
        
        if trades_executed > 0:
            print(f"  Summary: {trades_executed} trade(s) executed this cycle")
    
    def _build_position_context(self, account: ArenaAccount, current_prices: Dict[str, float]) -> str:
        """Build context string about current positions with original rationale."""
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        
        if not positions:
            return "CONTEXT: You are currently CASH. Look for new entries."
        
        context_lines = []
        for pos in positions:
            current_price = current_prices.get(pos.symbol, pos.current_price or pos.entry_price)
            unrealized_pnl = (current_price - pos.entry_price) * pos.size if pos.entry_price else 0
            
            entry_trade = self.session.query(ArenaTrade).filter(
                ArenaTrade.account_id == account.id,
                ArenaTrade.symbol == pos.symbol,
                ArenaTrade.action == 'buy'
            ).order_by(ArenaTrade.timestamp.desc()).first()
            
            original_rationale = entry_trade.rationale if entry_trade else "No original rationale recorded"
            
            time_held_minutes = 0
            if pos.opened_at:
                time_held_minutes = int((datetime.utcnow() - pos.opened_at).total_seconds() / 60)
            
            context_lines.append(f"CONTEXT: You currently hold {pos.symbol}.")
            context_lines.append(f"  Entry Price: ${pos.entry_price:,.2f} | Current: ${current_price:,.2f} | PnL: ${unrealized_pnl:,.2f}")
            context_lines.append(f"  Time Held: {time_held_minutes} min")
            context_lines.append(f"  ORIGINAL THESIS: {original_rationale}")
            context_lines.append("  TASK: Compare current market conditions to your original thesis. Has the thesis failed? If not, HOLD.")
            context_lines.append("")
        
        return "\n".join(context_lines)
    
    def _build_user_message(self, observation: Dict[str, Any], account_summary: Dict[str, Any], current_prices: Dict[str, float], account: ArenaAccount = None, agent_id: str = None) -> str:
        lines = []
        
        if agent_id:
            memory = self._get_agent_memory(agent_id)
            lines.append("=" * 60)
            lines.append("YOUR TRADING JOURNAL (MEMORY)")
            lines.append("=" * 60)
            
            if not memory.get('has_history'):
                lines.append(memory.get('message', 'STATUS: New Agent. No history. Rely on core strategy.'))
                lines.append("ACTION: You are free to trade aggressively to build your track record.")
            else:
                lines.append(f"Record: {memory['wins']}W / {memory['losses']}L ({memory['win_rate']:.1f}% win rate)")
                lines.append("")
                
                if memory.get('worst_loss'):
                    wl = memory['worst_loss']
                    lines.append(f"WORST LOSS: {wl['symbol']} | PnL: ${wl['pnl']:,.2f}")
                    lines.append(f"  Why it failed: {wl['rationale']}")
                    lines.append("")
                
                if memory.get('best_win'):
                    bw = memory['best_win']
                    lines.append(f"BEST WIN: {bw['symbol']} | PnL: ${bw['pnl']:,.2f}")
                    lines.append(f"  Why it worked: {bw['rationale']}")
                    lines.append("")
                
                if memory.get('recent_trades'):
                    lines.append("RECENT CLOSED TRADES:")
                    for t in memory['recent_trades']:
                        pnl_str = f"${t['pnl']:+,.2f}" if t['pnl'] else "$0.00"
                        lines.append(f"  {t['symbol']}: {pnl_str}")
                
                lines.append("")
                lines.append("INSTRUCTION: Before trading, check if this setup resembles any past wins or losses above.")
            
            lines.append("")
        
        if account:
            position_context = self._build_position_context(account, current_prices)
            lines.append(position_context)
            lines.append("")
        
        lines.append("=" * 60)
        lines.append("ARENA TRADING - YOUR ACCOUNT STATUS")
        lines.append("=" * 60)
        lines.append(f"Starting Balance: ${account_summary['starting_balance']:,.2f}")
        lines.append(f"Current Balance (Cash): ${account_summary['current_balance']:,.2f}")
        lines.append(f"Positions Value: ${account_summary['positions_value']:,.2f}")
        lines.append(f"Total Account Value: ${account_summary['total_value']:,.2f}")
        lines.append(f"Total Return: {account_summary['total_return_pct']:+.2f}%")
        
        if account_summary['positions']:
            lines.append("\nOpen Positions:")
            for pos in account_summary['positions']:
                lines.append(f"  {pos['symbol']}: {pos['size']:.6f} @ ${pos['entry_price']:,.2f}")
                lines.append(f"    Current: ${pos['current_price']:,.2f} | PnL: ${pos['unrealized_pnl']:,.2f}")
                if pos['stop_loss']:
                    lines.append(f"    SL: ${pos['stop_loss']:,.2f} | TP: ${pos.get('take_profit', 'N/A')}")
        else:
            lines.append("\nOpen Positions: None")
        
        for symbol in config.TRADING_SYMBOLS:
            formatted = self.observation_builder.format_for_llm(observation, symbol)
            lines.append(formatted)
        
        lines.append("\n" + "=" * 60)
        lines.append("Respond with your trading decision in JSON format.")
        lines.append("=" * 60)
        
        return "\n".join(lines)
    
    def get_status(self) -> Dict[str, Any]:
        current_prices = {}
        for symbol in config.TRADING_SYMBOLS:
            try:
                ticker = self.market_data.fetch_ticker(symbol)
                if ticker:
                    current_prices[symbol] = ticker.get('last', 0)
            except:
                pass
        
        leaderboard = self.evaluator.get_leaderboard(current_prices)
        winner = self.evaluator.get_winner(current_prices)
        
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'total_agents': len(self.agents),
            'leaderboard': leaderboard,
            'current_leader': winner,
            'prices': current_prices
        }
