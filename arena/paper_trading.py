"""
Paper Trading Engine - The Execution Hand
UPDATED: Phase 2 (Risk Enforcement)
"""
import uuid
import config  # Import the Single Source of Truth for Sizing
from datetime import datetime
from typing import Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from database.models import ArenaAccount, ArenaTrade, ArenaPosition

class PaperTradingEngine:
    def __init__(self, session: Session):
        self.session = session

    def get_or_create_account(self, agent_id: str, agent_name: str, strategy_name: str) -> ArenaAccount:
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
        if not account:
            account = ArenaAccount(
                agent_id=agent_id,
                agent_name=agent_name,
                strategy_name=strategy_name,
                current_balance=config.ARENA_STARTING_BALANCE,
                start_balance=config.ARENA_STARTING_BALANCE,
                total_value=config.ARENA_STARTING_BALANCE,
                is_active=True
            )
            self.session.add(account)
            self.session.commit()
        return account

    def get_account_summary(self, account: ArenaAccount, current_prices: Dict[str, float]) -> Dict[str, Any]:
        """Calculates Equity, PnL, and Position details."""
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()

        positions_value = 0.0
        pos_list = []

        for pos in positions:
            current_price = current_prices.get(pos.symbol, pos.entry_price)
            market_value = pos.size * current_price
            positions_value += market_value

            unrealized_pnl = (current_price - pos.entry_price) * pos.size
            unrealized_pct = (unrealized_pnl / (pos.entry_price * pos.size)) * 100 if pos.entry_price else 0

            pos_list.append({
                'symbol': pos.symbol,
                'size': pos.size,
                'entry_price': pos.entry_price,
                'current_price': current_price,
                'market_value': market_value,
                'unrealized_pnl': unrealized_pnl,
                'unrealized_pct': unrealized_pct
            })

        total_value = account.current_balance + positions_value
        total_return_pct = ((total_value - account.start_balance) / account.start_balance) * 100

        return {
            'agent_id': account.agent_id,
            'current_balance': account.current_balance, # Cash
            'positions_value': positions_value,         # Invested
            'total_value': total_value,                 # Equity
            'total_return_pct': total_return_pct,
            'positions': pos_list
        }

    def execute_trade(self, account: ArenaAccount, decision: Dict[str, Any], current_prices: Dict[str, float], rationale: str) -> Tuple[bool, str, Optional[ArenaTrade]]:
        """
        Executes a trade with Phase 2 Strict Sizing.
        """
        action = decision.get('action', 'hold').lower()
        symbol = decision.get('symbol')

        if not symbol or symbol not in current_prices:
            return False, f"Symbol {symbol} not available or no price data", None

        price = current_prices[symbol]

        if action == 'buy':
            return self._execute_buy(account, symbol, price, rationale, decision)
        elif action == 'sell':
            return self._execute_sell(account, symbol, price, rationale)
        elif action == 'close':
            return self._execute_sell(account, symbol, price, rationale) # Close is same as sell logic for now

        return False, "Invalid action", None

    def _execute_buy(self, account: ArenaAccount, symbol: str, price: float, rationale: str, decision: Dict) -> Tuple[bool, str, Optional[ArenaTrade]]:
        # Check if already holding
        existing_pos = self.session.query(ArenaPosition).filter_by(account_id=account.id, symbol=symbol).first()
        if existing_pos:
            return False, f"Already holding {symbol}", None

        # --- PHASE 2: FIXED SIZING ENFORCEMENT ---
        # 1. Calculate Total Equity (Cash + Market Value of Positions)
        # We need a quick equity calc here (or pass it in, but calculating is safer)
        # For speed, we approximate Equity = Cash + Cost Basis of other positions (close enough for sizing)
        # Better: Recalculate correctly
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        invested_value = sum(
            p.size * current_prices.get(p.symbol, p.entry_price)
            for p in positions
        )
        # Using cost basis for stability
        total_equity = account.current_balance + invested_value

        # 2. Calculate Allocation Target
        target_allocation_usd = total_equity * config.FIXED_POSITION_SIZE

        # 3. Cap at Available Cash (Cannot borrow)
        trade_usd_size = min(target_allocation_usd, account.current_balance)

        # 4. Minimum Trade Floor ($10) to avoid dust
        if trade_usd_size < 10.0:
            return False, f"Calculated size ${trade_usd_size:.2f} too small (Min $10)", None

        # 5. Calculate Quantity
        quantity = trade_usd_size / price

        # 6. Apply Fee
        fee = trade_usd_size * config.ARENA_TRADING_FEE_PERCENT / 100
        cost_basis = trade_usd_size 

        # Update Account
        account.current_balance -= cost_basis # Fee is usually deducted from received asset or added to cost. 
        # Simplified: We deduct cash for the asset. Fee is tracked separately but effectively reduces cash.
        # Actually, let's deduct fee from cash too.
        account.current_balance -= fee

        # Create Position
        pos = ArenaPosition(
            account_id=account.id,
            symbol=symbol,
            size=quantity,
            entry_price=price,
            current_price=price
        )
        self.session.add(pos)

        # Create Trade Record
        trade = ArenaTrade(
            account_id=account.id,
            agent_id=account.agent_id,
            agent_name=account.agent_name,
            strategy_name=account.strategy_name,
            action='buy',
            symbol=symbol,
            side='long',
            size=quantity,
            entry_price=price,
            fee=fee,
            balance_before=account.current_balance + cost_basis + fee,
            balance_after=account.current_balance,
            rationale=rationale,
            confidence=decision.get('confidence', 0.0),
            stop_loss_price=decision.get('stop_loss_price'),     # Phase 2
            take_profit_price=decision.get('take_profit_price')  # Phase 2
        )
        self.session.add(trade)
        self.session.commit()

        return True, f"Bought {quantity:.4f} {symbol} @ ${price:.2f} (${trade_usd_size:.2f})", trade

    def _execute_sell(self, account: ArenaAccount, symbol: str, price: float, rationale: str) -> Tuple[bool, str, Optional[ArenaTrade]]:
        pos = self.session.query(ArenaPosition).filter_by(account_id=account.id, symbol=symbol).first()
        if not pos:
            return False, f"No position in {symbol} to sell", None

        # Calculate Exit Values
        gross_proceeds = pos.size * price
        fee = gross_proceeds * config.ARENA_TRADING_FEE_PERCENT / 100
        net_proceeds = gross_proceeds - fee

        # Calculate PnL
        cost_basis = pos.size * pos.entry_price
        pnl = net_proceeds - cost_basis # Includes fee impact

        # Update Account
        account.current_balance += net_proceeds

        # Create Trade Record
        trade = ArenaTrade(
            account_id=account.id,
            agent_id=account.agent_id,
            agent_name=account.agent_name,
            strategy_name=account.strategy_name,
            action='sell',
            symbol=symbol,
            side='long',
            size=pos.size,
            entry_price=pos.entry_price,
            exit_price=price,
            fee=fee,
            pnl=pnl,
            balance_before=account.current_balance - net_proceeds,
            balance_after=account.current_balance,
            rationale=rationale,
            confidence=0.0 # Exit usually doesn't have confidence score in same way
        )
        self.session.add(trade)

        # Remove Position
        self.session.delete(pos)
        self.session.commit()

        return True, f"Sold {symbol} for ${pnl:+.2f} PnL", trade

    def mark_to_market_all_positions(self, current_prices: Dict[str, float]) -> int:
        """Updates current_price on all open positions."""
        positions = self.session.query(ArenaPosition).all()
        count = 0
        for pos in positions:
            if pos.symbol in current_prices:
                pos.current_price = current_prices[pos.symbol]
                count += 1
        self.session.commit()
        return count

    def check_stop_loss_take_profit(self, account: ArenaAccount, current_prices: Dict[str, float]):
        """
        Auto-closes positions if SL or TP is hit.
        Retrieves SL/TP from the *entry trade* logic.
        """
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()

        for pos in positions:
            price = current_prices.get(pos.symbol)
            if not price: continue

            # Find the original BUY trade to get SL/TP params
            entry_trade = self.session.query(ArenaTrade).filter(
                ArenaTrade.account_id == account.id,
                ArenaTrade.symbol == pos.symbol,
                ArenaTrade.action == 'buy'
            ).order_by(ArenaTrade.timestamp.desc()).first()

            if not entry_trade: continue

            # CHECK STOP LOSS
            if entry_trade.stop_loss_price and price <= entry_trade.stop_loss_price:
                self.execute_trade(account, {'action': 'sell', 'symbol': pos.symbol}, current_prices, f"STOP LOSS TRIGGERED at ${price}")
                print(f"[{account.agent_name}] STOP LOSS hit on {pos.symbol}")

            # CHECK TAKE PROFIT
            elif entry_trade.take_profit_price and price >= entry_trade.take_profit_price:
                self.execute_trade(account, {'action': 'sell', 'symbol': pos.symbol}, current_prices, f"TAKE PROFIT TRIGGERED at ${price}")
                print(f"[{account.agent_name}] TAKE PROFIT hit on {pos.symbol}")

    def check_failure_condition(self, account: ArenaAccount, current_prices: Dict[str, float]):
        # Calculate Drawdown
        summary = self.get_account_summary(account, current_prices)
        total_value = summary['total_value']

        drawdown_pct = ((config.ARENA_STARTING_BALANCE - total_value) / config.ARENA_STARTING_BALANCE) * 100

        if drawdown_pct >= config.ARENA_FAILURE_THRESHOLD_PERCENT:
            account.is_failed = True
            account.failure_reason = f"Max Drawdown Exceeded: -{drawdown_pct:.1f}%"
            self.session.commit()