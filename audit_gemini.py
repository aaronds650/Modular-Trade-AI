import os
import sys

# Setup access to the database
sys.path.append(os.getcwd())
from database.db import create_session
from database.models import ArenaAccount, ArenaTrade, ArenaPosition

def audit_gemini_comprehensive():
    session = create_session()
    agent_id = "gemini_comprehensive"

    print(f"\n{'='*50}")
    print(f"FORENSIC AUDIT: {agent_id}")
    print(f"{'='*50}")

    # 1. GET THE STARTING POINT
    account = session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
    if not account:
        print("Agent not found!")
        return

    print(f"► STARTING BALANCE: ${account.starting_balance:,.2f}")

    # 2. RECONSTRUCT CASH FROM TRADE LOGS
    trades = session.query(ArenaTrade).filter_by(account_id=account.id).order_by(ArenaTrade.timestamp).all()

    calculated_cash = account.starting_balance
    total_fees_paid = 0.0

    print("\n► TRADE LEDGER (Reconstructing Cash):")
    print(f"{'TYPE':<8} | {'SYMBOL':<8} | {'AMT':<12} | {'FEE':<8} | {'RUNNING CASH'}")
    print("-" * 65)

    for t in trades:
        prev_cash = calculated_cash

        if t.action == 'buy':
            # Money OUT: Cost of trade + Fee
            cost = (t.size * t.entry_price)
            total_out = cost + t.fee
            calculated_cash -= total_out
            total_fees_paid += t.fee
            print(f"BUY      | {t.symbol:<8} | -${cost:,.2f}   | -${t.fee:.2f}  | ${calculated_cash:,.2f}")

        elif t.action in ['sell', 'close']:
            # Money IN: Revenue from sale - Fee
            revenue = (t.size * t.exit_price)
            total_in = revenue - t.fee
            calculated_cash += total_in
            total_fees_paid += t.fee
            print(f"SELL     | {t.symbol:<8} | +${revenue:,.2f}   | -${t.fee:.2f}  | ${calculated_cash:,.2f}")

    print("-" * 65)
    print(f"CALCULATED CASH:  ${calculated_cash:,.2f}")
    print(f"DASHBOARD CASH:   ${account.current_balance:,.2f}")

    cash_match = abs(calculated_cash - account.current_balance) < 0.05
    print(f"STATUS:           {'✅ MATCH' if cash_match else '❌ MISMATCH'}")

    # 3. CALCULATE TOTAL ACCOUNT VALUE
    # Value = Calculated Cash + Current Value of Holdings
    print("\n► OPEN POSITIONS (Current Value):")
    positions = session.query(ArenaPosition).filter_by(account_id=account.id).all()
    holdings_value = 0.0

    for p in positions:
        # Use current_price if available, otherwise fallback to entry (which would mean the bug is present)
        price_to_use = p.current_price if p.current_price else p.entry_price
        val = p.size * price_to_use
        holdings_value += val

        # Check if price is frozen
        is_frozen = (p.current_price == p.entry_price)
        status_icon = "❄️ FROZEN" if is_frozen else "✅ LIVE"

        print(f"• {p.symbol:<6}: {p.size:.4f} units @ ${price_to_use:,.2f} = ${val:,.2f} ({status_icon})")

    total_equity = calculated_cash + holdings_value

    print(f"\n{'='*50}")
    print(f"FINAL AUDIT RESULTS")
    print(f"{'='*50}")
    print(f"EXPECTED TOTAL VALUE: ${total_equity:,.2f}")
    print(f"(Includes ${total_fees_paid:,.2f} in fees paid)")

    session.close()

if __name__ == "__main__":
    audit_gemini_comprehensive()