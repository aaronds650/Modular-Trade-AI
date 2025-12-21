"""
Paper Trading Engine for Arena Mode.
Manages virtual accounts, positions, and trade execution without real exchange.
"""
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session

from database.models import ArenaAccount, ArenaPosition, ArenaTrade, ArenaSnapshot
import config

class PaperTradingEngine:
    def __init__(self, db_session: Session):
        self.session = db_session
        self.fee_percent = config.ARENA_TRADING_FEE_PERCENT / 100
        self.starting_balance = config.ARENA_STARTING_BALANCE
    
    def get_or_create_account(self, agent_id: str, agent_name: str, strategy_name: str) -> ArenaAccount:
        account = self.session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
        
        if not account:
            account = ArenaAccount(
                agent_id=agent_id,
                agent_name=agent_name,
                strategy_name=strategy_name,
                starting_balance=self.starting_balance,
                current_balance=self.starting_balance
            )
            self.session.add(account)
            self.session.commit()
            print(f"  Created arena account for {agent_id} with ${self.starting_balance:,.2f}")
        
        return account
    
    def mark_to_market_all_positions(self, current_prices: Dict[str, float]) -> int:
        """Update all open positions with current market prices before any agent processing."""
        all_positions = self.session.query(ArenaPosition).all()
        updates_count = 0
        
        for pos in all_positions:
            if pos.symbol in current_prices:
                new_price = current_prices[pos.symbol]
                pos.current_price = new_price
                if pos.side == 'long':
                    pos.unrealized_pnl = (new_price - pos.entry_price) * pos.size
                else:
                    pos.unrealized_pnl = (pos.entry_price - new_price) * pos.size
                updates_count += 1
        
        self.session.commit()
        return updates_count

    def get_account_summary(self, account: ArenaAccount, current_prices: Dict[str, float]) -> Dict[str, Any]:
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        
        positions_value = 0.0
        position_list = []
        
        for pos in positions:
            current_price = current_prices.get(pos.symbol, pos.entry_price)
            pos.current_price = current_price
            
            if pos.side == 'long':
                pos.unrealized_pnl = (current_price - pos.entry_price) * pos.size
            else:
                pos.unrealized_pnl = (pos.entry_price - current_price) * pos.size
            
            positions_value += pos.size * current_price
            position_list.append({
                'symbol': pos.symbol,
                'side': pos.side,
                'size': pos.size,
                'entry_price': pos.entry_price,
                'current_price': current_price,
                'unrealized_pnl': pos.unrealized_pnl,
                'stop_loss': pos.stop_loss,
                'take_profit': pos.take_profit
            })
        
        self.session.commit()
        
        total_value = account.current_balance + positions_value
        total_return_pct = ((total_value - account.starting_balance) / account.starting_balance) * 100
        
        return {
            'agent_id': account.agent_id,
            'agent_name': account.agent_name,
            'strategy': account.strategy_name,
            'starting_balance': account.starting_balance,
            'current_balance': account.current_balance,
            'positions_value': positions_value,
            'total_value': total_value,
            'total_return_pct': total_return_pct,
            'is_failed': account.is_failed,
            'positions': position_list
        }
    
    def execute_trade(
        self,
        account: ArenaAccount,
        decision: Dict[str, Any],
        current_prices: Dict[str, float],
        rationale: str
    ) -> Tuple[bool, str, Optional[ArenaTrade]]:
        action = decision.get('action', 'hold').lower()
        symbol = decision.get('symbol')
        size = decision.get('size', 0)
        stop_loss = decision.get('stop_loss')
        take_profit = decision.get('take_profit')
        confidence = decision.get('confidence')
        computed_notional = decision.get('computed_notional')
        
        if action == 'hold':
            try:
                hold_trade = ArenaTrade(
                    account_id=account.id,
                    agent_id=account.agent_id,
                    agent_name=account.agent_name,
                    strategy_name=account.strategy_name,
                    symbol=symbol or 'N/A',
                    action='hold',
                    side='hold',
                    size=0,
                    entry_price=0,
                    fee=0.0,
                    pnl=0.0,
                    rationale=rationale or 'No rationale provided',
                    confidence=confidence or 0.0
                )
                self.session.add(hold_trade)
                self.session.commit()
            except Exception as e:
                self.session.rollback()
                print(f"  Warning: Failed to record hold decision: {e}")
            return True, "Holding - no action taken", None
        
        if account.is_failed:
            return False, f"Account {account.agent_id} has failed and cannot trade", None
        
        if action in ['buy', 'sell'] and not symbol:
            return False, "Symbol required for buy/sell", None
        
        current_price = current_prices.get(symbol, 0) if symbol else 0
        
        if action == 'buy':
            return self._execute_buy(account, symbol, size, current_price, stop_loss, take_profit, rationale, confidence, computed_notional)
        elif action == 'sell':
            return self._execute_sell(account, symbol, size, current_price, stop_loss, take_profit, rationale, confidence, computed_notional)
        elif action == 'close':
            return self._execute_close(account, symbol, current_price, rationale, confidence)
        else:
            return False, f"Unknown action: {action}", None
    
    def _execute_buy(
        self,
        account: ArenaAccount,
        symbol: str,
        size: float,
        price: float,
        stop_loss: Optional[float],
        take_profit: Optional[float],
        rationale: str,
        confidence: Optional[float] = None,
        computed_notional: Optional[float] = None
    ) -> Tuple[bool, str, Optional[ArenaTrade]]:
        cost = size * price
        fee = cost * self.fee_percent
        total_cost = cost + fee
        
        if total_cost > account.current_balance:
            max_size = (account.current_balance * 0.99) / (price * (1 + self.fee_percent))
            return False, f"Insufficient balance. Need ${total_cost:,.2f}, have ${account.current_balance:,.2f}. Max size: {max_size:.6f}", None
        
        existing_position = self.session.query(ArenaPosition).filter_by(
            account_id=account.id, symbol=symbol
        ).first()
        
        balance_before = account.current_balance
        account.current_balance -= total_cost
        
        if existing_position:
            total_size = existing_position.size + size
            existing_position.entry_price = (
                (existing_position.entry_price * existing_position.size + price * size) / total_size
            )
            existing_position.size = total_size
            if stop_loss:
                existing_position.stop_loss = stop_loss
            if take_profit:
                existing_position.take_profit = take_profit
        else:
            new_position = ArenaPosition(
                account_id=account.id,
                symbol=symbol,
                side='long',
                size=size,
                entry_price=price,
                current_price=price,
                stop_loss=stop_loss,
                take_profit=take_profit
            )
            self.session.add(new_position)
        
        trade = ArenaTrade(
            account_id=account.id,
            agent_id=account.agent_id,
            agent_name=account.agent_name,
            strategy_name=account.strategy_name,
            action='buy',
            symbol=symbol,
            side='long',
            size=size,
            entry_price=price,
            fee=fee,
            pnl=-fee,
            balance_before=balance_before,
            balance_after=account.current_balance,
            rationale=rationale,
            confidence=confidence,
            computed_position_size=computed_notional
        )
        self.session.add(trade)
        self.session.commit()
        
        notional_str = f" (${computed_notional:,.2f})" if computed_notional else ""
        return True, f"BUY {size:.6f} {symbol} @ ${price:,.2f}{notional_str} (fee: ${fee:.2f})", trade
    
    def _execute_sell(
        self,
        account: ArenaAccount,
        symbol: str,
        size: float,
        price: float,
        stop_loss: Optional[float],
        take_profit: Optional[float],
        rationale: str,
        confidence: Optional[float] = None,
        computed_notional: Optional[float] = None
    ) -> Tuple[bool, str, Optional[ArenaTrade]]:
        position = self.session.query(ArenaPosition).filter_by(
            account_id=account.id, symbol=symbol
        ).first()
        
        if not position:
            return False, f"No position in {symbol} to sell", None
        
        sell_size = min(size, position.size) if size > 0 else position.size
        
        final_size = sell_size
        final_entry_price = position.entry_price
        
        proceeds = final_size * price
        fee = proceeds * self.fee_percent
        net_proceeds = proceeds - fee
        
        pnl = (price - final_entry_price) * final_size - fee
        
        balance_before = account.current_balance
        account.current_balance += net_proceeds
        
        trade = ArenaTrade(
            account_id=account.id,
            agent_id=account.agent_id,
            agent_name=account.agent_name,
            strategy_name=account.strategy_name,
            action='sell',
            symbol=symbol,
            side='long',
            size=final_size,
            entry_price=final_entry_price,
            exit_price=price,
            fee=fee,
            pnl=pnl,
            balance_before=balance_before,
            balance_after=account.current_balance,
            rationale=rationale,
            confidence=confidence,
            computed_position_size=computed_notional
        )
        self.session.add(trade)
        
        if sell_size >= position.size:
            self.session.delete(position)
        else:
            position.size -= sell_size
        
        self.session.commit()
        
        return True, f"SELL {sell_size:.6f} {symbol} @ ${price:,.2f} (PnL: ${pnl:,.2f})", trade
    
    def _execute_close(
        self,
        account: ArenaAccount,
        symbol: str,
        price: float,
        rationale: str,
        confidence: Optional[float] = None
    ) -> Tuple[bool, str, Optional[ArenaTrade]]:
        if symbol:
            positions = self.session.query(ArenaPosition).filter_by(
                account_id=account.id, symbol=symbol
            ).all()
        else:
            positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        
        if not positions:
            return True, "No positions to close", None
        
        total_pnl = 0.0
        last_trade = None
        
        for position in positions:
            pos_price = price if symbol else position.current_price or position.entry_price
            
            final_size = position.size
            final_entry_price = position.entry_price
            final_symbol = position.symbol
            final_side = position.side
            
            proceeds = final_size * pos_price
            fee = proceeds * self.fee_percent
            net_proceeds = proceeds - fee
            
            pnl = (pos_price - final_entry_price) * final_size - fee
            total_pnl += pnl
            
            balance_before = account.current_balance
            account.current_balance += net_proceeds
            
            trade = ArenaTrade(
                account_id=account.id,
                agent_id=account.agent_id,
                agent_name=account.agent_name,
                strategy_name=account.strategy_name,
                action='close',
                symbol=final_symbol,
                side=final_side,
                size=final_size,
                entry_price=final_entry_price,
                exit_price=pos_price,
                fee=fee,
                pnl=pnl,
                balance_before=balance_before,
                balance_after=account.current_balance,
                rationale=rationale,
                confidence=confidence
            )
            self.session.add(trade)
            last_trade = trade
            
            self.session.delete(position)
        
        self.session.commit()
        
        return True, f"Closed {len(positions)} position(s), total PnL: ${total_pnl:,.2f}", last_trade
    
    def check_stop_loss_take_profit(
        self,
        account: ArenaAccount,
        current_prices: Dict[str, float]
    ) -> List[ArenaTrade]:
        """Check for automatic exits: stop-loss, take-profit, and 3% hard stop."""
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        triggered_trades = []
        
        HARD_STOP_PERCENT = 0.03
        
        for position in positions:
            current_price = current_prices.get(position.symbol)
            if not current_price:
                continue
            
            triggered = False
            reason = ""
            
            loss_percent = (position.entry_price - current_price) / position.entry_price
            if loss_percent >= HARD_STOP_PERCENT:
                triggered = True
                reason = f"3% HARD STOP triggered (loss: {loss_percent*100:.1f}%) at ${current_price:,.2f}"
            elif position.stop_loss and current_price <= position.stop_loss:
                triggered = True
                reason = f"Stop-loss triggered at ${current_price:,.2f}"
            elif position.take_profit and current_price >= position.take_profit:
                triggered = True
                reason = f"Take-profit triggered at ${current_price:,.2f}"
            
            if triggered:
                success, msg, trade = self._execute_close(
                    account, position.symbol, current_price, reason
                )
                if trade:
                    triggered_trades.append(trade)
                    print(f"  [{account.agent_id}] {reason}: {msg}")
        
        return triggered_trades
    
    def check_failure_condition(self, account: ArenaAccount, current_prices: Dict[str, float]) -> bool:
        if account.is_failed:
            return True
        
        summary = self.get_account_summary(account, current_prices)
        loss_pct = -summary['total_return_pct']
        
        if loss_pct >= config.ARENA_FAILURE_THRESHOLD_PERCENT:
            account.is_failed = True
            account.failed_at = datetime.utcnow()
            account.failure_reason = f"Lost {loss_pct:.1f}% of starting capital (threshold: {config.ARENA_FAILURE_THRESHOLD_PERCENT}%)"
            self.session.commit()
            print(f"  [FAILED] {account.agent_id}: {account.failure_reason}")
            return True
        
        return False
