"""
Performance Evaluator for Arena Mode.
Calculates metrics, rankings, and determines winners.
UPDATED: Dec 2025 (Phase 4.5: Calibration Feedback)
"""
from datetime import datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
import math

from database.models import ArenaAccount, ArenaPosition, ArenaTrade, ArenaSnapshot
import config


class PerformanceEvaluator:
    def __init__(self, db_session: Session):
        self.session = db_session

    def calculate_metrics(
        self,
        account: ArenaAccount,
        current_prices: Dict[str, float]
    ) -> Dict[str, Any]:
        positions = self.session.query(ArenaPosition).filter_by(account_id=account.id).all()
        trades = self.session.query(ArenaTrade).filter_by(account_id=account.id).all()
        snapshots = self.session.query(ArenaSnapshot).filter_by(account_id=account.id).order_by(ArenaSnapshot.timestamp).all()

        positions_value = 0.0
        for pos in positions:
            price = current_prices.get(pos.symbol, pos.entry_price)
            positions_value += pos.size * price

        total_value = account.current_balance + positions_value
        total_return_pct = ((total_value - account.starting_balance) / account.starting_balance) * 100

        max_drawdown_pct = self._calculate_max_drawdown(snapshots, total_value)

        sharpe_ratio = self._calculate_sharpe_ratio(snapshots, total_value)

        total_trades = len(trades)
        closed_trades = [t for t in trades if t.action in ('sell', 'close')]
        total_closed = len(closed_trades)
        winning_trades = len([t for t in closed_trades if t.pnl > 0])
        losing_trades = len([t for t in closed_trades if t.pnl < 0])
        win_rate = (winning_trades / total_closed * 100) if total_closed > 0 else 0

        total_pnl = sum(t.pnl for t in trades)

        risk_adjusted_return = total_return_pct / max(max_drawdown_pct, 1.0) if max_drawdown_pct > 0 else total_return_pct

        return {
            'agent_id': account.agent_id,
            'agent_name': account.agent_name,
            'strategy': account.strategy_name,
            'starting_balance': account.starting_balance,
            'current_balance': account.current_balance,
            'positions_value': positions_value,
            'total_value': total_value,
            'total_return_pct': total_return_pct,
            'max_drawdown_pct': max_drawdown_pct,
            'sharpe_ratio': sharpe_ratio,
            'risk_adjusted_return': risk_adjusted_return,
            'total_trades': total_trades,
            'winning_trades': winning_trades,
            'losing_trades': losing_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'is_failed': account.is_failed,
            'created_at': account.created_at
        }

    def _calculate_max_drawdown(self, snapshots: List[ArenaSnapshot], current_value: float) -> float:
        if not snapshots:
            return 0.0

        peak = snapshots[0].total_value if snapshots else current_value
        max_drawdown = 0.0

        for snapshot in snapshots:
            if snapshot.total_value > peak:
                peak = snapshot.total_value
            drawdown = (peak - snapshot.total_value) / peak * 100
            max_drawdown = max(max_drawdown, drawdown)

        if current_value < peak:
            current_drawdown = (peak - current_value) / peak * 100
            max_drawdown = max(max_drawdown, current_drawdown)

        return max_drawdown

    def _calculate_sharpe_ratio(self, snapshots: List[ArenaSnapshot], current_value: float) -> Optional[float]:
        if len(snapshots) < 2:
            return None

        returns = []
        for i in range(1, len(snapshots)):
            prev_value = snapshots[i-1].total_value
            curr_value = snapshots[i].total_value
            period_return = (curr_value - prev_value) / prev_value
            returns.append(period_return)

        if not returns:
            return None

        mean_return = sum(returns) / len(returns)
        variance = sum((r - mean_return) ** 2 for r in returns) / len(returns)
        std_dev = math.sqrt(variance) if variance > 0 else 0

        if std_dev == 0:
            return None

        risk_free_rate = 0.0
        sharpe = (mean_return - risk_free_rate) / std_dev

        annualization_factor = math.sqrt(4 * 24 * 365)

        return sharpe * annualization_factor

    def save_snapshot(self, account: ArenaAccount, metrics: Dict[str, Any]):
        snapshot = ArenaSnapshot(
            account_id=account.id,
            total_value=metrics['total_value'],
            cash_balance=metrics['current_balance'],
            positions_value=metrics['positions_value'],
            total_return_pct=metrics['total_return_pct'],
            max_drawdown_pct=metrics['max_drawdown_pct'],
            sharpe_ratio=metrics.get('sharpe_ratio'),
            win_rate=metrics['win_rate'],
            total_trades=metrics['total_trades'],
            winning_trades=metrics['winning_trades'],
            losing_trades=metrics['losing_trades']
        )
        self.session.add(snapshot)
        self.session.commit()

    def get_leaderboard(self, current_prices: Dict[str, float]) -> List[Dict[str, Any]]:
        accounts = self.session.query(ArenaAccount).all()

        rankings = []
        for account in accounts:
            metrics = self.calculate_metrics(account, current_prices)
            rankings.append(metrics)

        rankings.sort(key=lambda x: (
            not x['is_failed'],
            x['total_return_pct'],
            -x['max_drawdown_pct'],
            x['risk_adjusted_return']
        ), reverse=True)

        for i, entry in enumerate(rankings):
            entry['rank'] = i + 1

        return rankings

    def get_winner(self, current_prices: Dict[str, float]) -> Optional[Dict[str, Any]]:
        leaderboard = self.get_leaderboard(current_prices)

        if not leaderboard:
            return None

        active_agents = [a for a in leaderboard if not a['is_failed']]

        if active_agents:
            return active_agents[0]

        return leaderboard[0]

    def print_leaderboard(self, current_prices: Dict[str, float]):
        leaderboard = self.get_leaderboard(current_prices)

        print("\n" + "=" * 80)
        print(" ARENA LEADERBOARD")
        print("=" * 80)
        print(f"{'Rank':<5} {'Agent':<25} {'Return %':<12} {'Drawdown %':<12} {'Win Rate':<10} {'Trades':<8} {'Status'}")
        print("-" * 80)

        for entry in leaderboard:
            status = "FAILED" if entry['is_failed'] else "Active"
            agent_label = f"{entry['agent_name']}-{entry['strategy']}"
            print(f"{entry['rank']:<5} {agent_label:<25} {entry['total_return_pct']:>+10.2f}% {entry['max_drawdown_pct']:>10.2f}% {entry['win_rate']:>8.1f}% {entry['total_trades']:>6} {status}")

        print("=" * 80)

        winner = self.get_winner(current_prices)
        if winner:
            print(f" CURRENT LEADER: {winner['agent_name']}-{winner['strategy']} with {winner['total_return_pct']:+.2f}% return")
        print("=" * 80 + "\n")

    def get_calibration_feedback(self, account) -> str:
        """
        Phase 4.5: Generates a 'Truth Serum' string for the agent.
        Tells them if they are Delusional (Overconfident) or Timid (Underconfident).
        """
        # Fetch closed trades with confidence scores
        trades = self.session.query(ArenaTrade).filter(
            ArenaTrade.account_id == account.id,
            ArenaTrade.action.in_(['sell', 'close']),
            ArenaTrade.confidence.isnot(None),
            ArenaTrade.pnl.isnot(None)
        ).all()

        if not trades or len(trades) < 5:
            return "CALIBRATION: Insufficient data to analyze your confidence yet."

        # Bucketing Logic
        high_conf_trades = [t for t in trades if t.confidence >= 0.8]
        low_conf_trades = [t for t in trades if t.confidence < 0.6]

        feedback = []

        # 1. Check for Delusion (High Confidence, Low Win Rate)
        if len(high_conf_trades) >= 3:
            wins = len([t for t in high_conf_trades if t.pnl > 0])
            win_rate = wins / len(high_conf_trades)
            if win_rate < 0.5:
                feedback.append(
                    f"CRITICAL WARNING: You are OVERCONFIDENT. "
                    f"In trades where you expressed High Confidence (>80%), your win rate is only {win_rate*100:.1f}%. "
                    f"You must become more selective or lower your confidence scores."
                )

        # 2. Check for Timidity (Low Confidence, High Win Rate)
        if len(low_conf_trades) >= 3:
            wins = len([t for t in low_conf_trades if t.pnl > 0])
            win_rate = wins / len(low_conf_trades)
            if win_rate > 0.6:
                feedback.append(
                    f"OPPORTUNITY: You are UNDERCONFIDENT. "
                    f"In trades marked Low Confidence (<60%), you actually win {win_rate*100:.1f}% of the time. "
                    f"You are identifying good setups but failing to back them with conviction."
                )

        if not feedback:
            return "CALIBRATION: Your confidence levels appear balanced for now."

        return "\n".join(feedback)