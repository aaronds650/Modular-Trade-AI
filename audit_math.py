import os
import sys
from sqlalchemy import func

# Ensure we can import from the project root
sys.path.append(os.getcwd())

from database.db import create_session
from database.models import ArenaAccount, ArenaTrade, ArenaPosition

def audit_agent(session, agent_id):
    print(f"\n{'='*60}")
    print(f"AUDITING AGENT: {agent_id}")
    print(f"{'='*60}")

    # 1. FETCH ACCOUNT STATE
    account = session.query(ArenaAccount).filter_by(agent_id=agent_id).first()
    if not account:
        print("Agent not found.")
        return

    print(f"► REPORTED STATE:")
    print(f"  Starting Balance: ${account.starting_balance:,.2f}")
    print(f"  Current Cash:     ${account.current_balance:,.2f}")
    # Calculate reported equity (Cash + what the DB thinks positions are worth)
    positions = session.query(ArenaPosition).filter_by(account_id=account.id).all()
    reported_pos_value = sum(p.size * (p.current_price or p.entry_price) for p in positions)
    reported_total_equity = account.current_balance + reported_pos_value
    print(f"  Position Value:   ${reported_pos_value:,.2f}")
    print(f"  TOTAL EQUITY:     ${reported_total_equity:,.2f}")

    # 2. THE WALLET CHECK (Reconstruct Cash from History)
    print(f"\n► FORENSIC CASH RECONSTRUCTION:")
    trades = session.query(ArenaTrade).filter_by(account_id=account.id).all()

    calc_cash = account.starting_balance
    total_fees = 0.0
    realized_pnl = 0.0

    buy_count = 0
    sell_count = 0

    for t in trades:
        # Deduct fees for every transaction
        calc_cash -= t.fee
        total_fees += t.fee

        if t.action == 'buy':
            cost = t.size * t.entry_price
            calc_cash -= cost
            buy_count += 1
        elif t.action == 'sell' or t.action == 'close':
            revenue = t.size * t.exit_price
            calc_cash += revenue
            realized_pnl += t.pnl
            sell_count += 1

    print(f"  Starting Cash:    ${account.starting_balance:,.2f}")
    print(f"  - Net Buys (Out): ({buy_count} trades)")
    print(f"  + Net Sells (In): ({sell_count} trades)")
    print(f"  - Total Fees:    -${total_fees:,.2f}")
    print(f"  ---------------------------")
    print(f"  CALCULATED CASH:  ${calc_cash:,.2f}")
    print(f"  ACTUAL CASH:      ${account.current_balance:,.2f}")

    cash_diff = abs(calc_cash - account.current_balance)
    if cash_diff < 0.05:
        print("  [✓] CASH INTEGRITY PASSED")
    else:
        print(f"  [X] CASH MISMATCH DETECTED (Diff: ${cash_diff:,.2f})")

    # 3. THE SCOREBOARD CHECK (Does Equity Match?)
    print(f"\n► PnL RECONSTRUCTION:")
    # Calculate Unrealized PnL manually
    unrealized_pnl = 0.0
    for p in positions:
        price = p.current_price or p.entry_price
        val = (price - p.entry_price) * p.size
        unrealized_pnl += val

    theoretical_equity = account.starting_balance + realized_pnl + unrealized_pnl - total_fees

    print(f"  Start Balance:    ${account.starting_balance:,.2f}")
    print(f"  + Realized PnL:   ${realized_pnl:,.2f}")
    print(f"  + Unrealized PnL: ${unrealized_pnl:,.2f}")
    print(f"  - Total Fees:    -${total_fees:,.2f}")
    print(f"  ---------------------------")
    print(f"  THEORETICAL EQ:   ${theoretical_equity:,.2f}")
    print(f"  REPORTED EQ:      ${reported_total_equity:,.2f}")

    eq_diff = abs(theoretical_equity - reported_total_equity)
    if eq_diff < 0.05:
        print("  [✓] EQUITY INTEGRITY PASSED")
    else:
        print(f"  [X] EQUITY MISMATCH (Diff: ${eq_diff:,.2f})")

# RUN AUDIT
if __name__ == "__main__":
    session = create_session()
    # Audit Grok (The Heavy Trader)
    audit_agent(session, "grok_comprehensive")
    # Audit Gemini (The Clean Trader)
    audit_agent(session, "gemini_pattern")
    session.close()
    