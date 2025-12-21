import os
import sys

# Setup database access
sys.path.append(os.getcwd())
from database.db import create_session
from database.models import ArenaAccount, ArenaTrade, ArenaPosition

def audit_grok_pattern():
    session = create_session()
    agent_id = "grok_pattern"  # Ensure this matches the ID in your DB exactly

    print(f"\n{'='*60}")
    print(f"FORENSIC AUDIT: {agent_id}")
    print(f"{'='*60}")

    # 1. GET ACCOUNT BASICS
    account = session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
    if not account:
        print(f"❌ Agent '{agent_id}' not found.")
        return

    print(f"► STARTING BALANCE: ${account.starting_balance:,.2f}")

    # 2. RECONSTRUCT CASH & TRADES
    trades = session.query(ArenaTrade).filter_by(account_id=account.id).order_by(ArenaTrade.timestamp).all()

    calc_cash = account.starting_balance
    total_fees = 0.0

    # Win/Loss Stats
    closed_trades = 0
    wins = 0
    losses = 0
    total_win_amt = 0.0
    total_loss_amt = 0.0

    buy_count = 0
    sell_count = 0

    print(f"\n► TRADE HISTORY SUMMARY")
    for t in trades:
        if t.action == 'buy':
            buy_count += 1
            cost = t.size * t.entry_price
            calc_cash -= (cost + t.fee)
            total_fees += t.fee

        elif t.action in ['sell', 'close']:
            sell_count += 1
            closed_trades += 1
            revenue = t.size * t.exit_price
            net_proceeds = revenue - t.fee
            calc_cash += net_proceeds
            total_fees += t.fee

            # PnL Calculation (Net of fees?)
            # The DB stores PnL in t.pnl. Let's trust that for the stats.
            pnl = t.pnl if t.pnl else 0.0

            if pnl > 0:
                wins += 1
                total_win_amt += pnl
            else:
                losses += 1
                total_loss_amt += pnl

    # 3. VERIFY OPEN POSITIONS
    positions = session.query(ArenaPosition).filter_by(account_id=account.id).all()
    holdings_value = 0.0
    print(f"\n► OPEN POSITIONS")
    for p in positions:
        # Use current price to mark-to-market
        val = p.size * p.current_price
        holdings_value += val
        print(f"• {p.symbol}: {p.size:.4f} units @ ${p.current_price:.2f} = ${val:,.2f}")

    # 4. FINAL CALCULATIONS
    total_value = calc_cash + holdings_value
    actual_win_rate = (wins / closed_trades * 100) if closed_trades > 0 else 0
    avg_win = (total_win_amt / wins) if wins > 0 else 0
    avg_loss = (total_loss_amt / losses) if losses > 0 else 0

    print(f"\n{'='*60}")
    print(f"FINAL AUDIT RESULTS")
    print(f"{'='*60}")
    print(f"1. CASH BALANCE")
    print(f"   Calculated:   ${calc_cash:,.2f}")
    print(f"   Dashboard:    ${account.current_balance:,.2f}")
    print(f"   Match?        {'✅ YES' if abs(calc_cash - account.current_balance) < 0.1 else '❌ NO'}")

    print(f"\n2. TOTAL VALUE (Net Worth)")
    print(f"   Calculated:   ${total_value:,.2f}")

    print(f"\n3. ACTIVITY")
    print(f"   Buys: {buy_count} | Sells: {sell_count}")

    print(f"\n4. PERFORMANCE METRICS (The Truth)")
    print(f"   Win Rate:     {actual_win_rate:.1f}%")
    print(f"   Avg Win:      ${avg_win:,.2f}")
    print(f"   Avg Loss:     ${avg_loss:,.2f}")
    print(f"   Total Fees:   ${total_fees:,.2f}")

    print(f"\nANALYSIS:")
    if avg_win < abs(avg_loss):
        print("⚠️  WARNING: Your Average Loss is bigger than your Average Win.")
        print("    This explains why you can have a high win rate but still lose money.")
    else:
        print("✅  Risk/Reward looks healthy (Wins > Losses).")

if __name__ == "__main__":
    audit_grok_pattern()