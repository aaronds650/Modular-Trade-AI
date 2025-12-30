"""
Phase 4: Confidence Calibration Auditor
Run this offline to check if Agents' confidence matches reality.
Updates:
- Filters out noise (Buckets with < 5 trades hidden)
- Adds clear legends for interpretation
"""
import pandas as pd
from sqlalchemy.orm import Session
from database.db import create_session
from database.models import ArenaTrade

def audit_confidence():
    session = create_session()

    # 1. Fetch all closed trades with a confidence score
    trades = session.query(ArenaTrade).filter(
        ArenaTrade.action.in_(['sell', 'close']),
        ArenaTrade.confidence.isnot(None),
        ArenaTrade.pnl.isnot(None)
    ).all()

    if not trades:
        print("No closed trades with confidence scores found yet.")
        return

    # 2. Flatten data for Pandas
    data = []
    for t in trades:
        data.append({
            'agent': t.agent_name,
            'confidence': t.confidence,
            'pnl': t.pnl,
            'win': 1 if t.pnl > 0 else 0
        })

    df = pd.DataFrame(data)

    # 3. Create "Confidence Buckets" (10% increments)
    # 0.0 -> 0.5, 0.5 -> 0.6, etc.
    bins = [0, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    labels = ['0-50%', '50-60%', '60-70%', '70-80%', '80-90%', '90-100%']
    df['bucket'] = pd.cut(df['confidence'], bins=bins, labels=labels)

    print("\n" + "="*50)
    print(" CONFIDENCE CALIBRATION MATRIX")
    print("="*50)
    print(f"Total Trades Analyzed: {len(df)}")

    # 4. Group by Agent and Bucket
    report = df.groupby(['agent', 'bucket'], observed=False).agg(
        trades=('win', 'count'),
        actual_win_rate=('win', 'mean'),
        avg_pnl=('pnl', 'mean')
    )

    # 5. FILTER: Hide noisy buckets (GPT Recommendation)
    # We only show buckets with at least 5 trades to avoid "Small Sample Lie"
    report = report[report['trades'] >= 5]

    if report.empty:
        print("\n[WAITING FOR DATA] No buckets have reached the minimum sample size (5 trades).")
        print("Keep the simulation running.")
    else:
        # Formatting for readability
        report['actual_win_rate'] = (report['actual_win_rate'] * 100).map('{:.1f}%'.format)
        report['avg_pnl'] = report['avg_pnl'].map('${:,.2f}'.format)

        print(report)

        print("\n" + "-"*50)
        print("INTERPRETATION GUIDE:")
        print(" [?] DELUSIONAL:    Confidence is HIGH (80%+), but Win Rate is LOW (<50%).")
        print(" [?] HUMBLE:        Confidence is LOW (60%), but Win Rate is HIGH (80%+).")
        print(" [!] ACTIONABLE:    Only buckets with >20 trades should influence sizing.")
        print("-"*50)

if __name__ == "__main__":
    audit_confidence()