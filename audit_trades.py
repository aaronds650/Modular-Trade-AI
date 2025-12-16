#!/usr/bin/env python3
"""
Forensic Audit Script for Arena Trading History
Outputs all trades and open positions in pipe-separated format
"""
import os
from sqlalchemy import create_engine, text

def run_audit():
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        print("ERROR: DATABASE_URL not set")
        return
    
    engine = create_engine(database_url)
    
    with engine.connect() as conn:
        print("=" * 120)
        print("FORENSIC AUDIT: ALL EXECUTED TRADES")
        print("=" * 120)
        print()
        print("TIMESTAMP | AGENT | STRATEGY | SYMBOL | ACTION | SIZE_NOTIONAL | CONFIDENCE | PNL | RATIONALE")
        print("-" * 120)
        
        trades = conn.execute(text("""
            SELECT 
                at.timestamp,
                aa.agent_name,
                aa.strategy_name,
                at.symbol,
                at.action,
                COALESCE(at.computed_position_size, at.size * COALESCE(at.exit_price, at.entry_price)) as size_notional,
                at.confidence,
                at.pnl,
                at.rationale
            FROM arena_trades at
            JOIN arena_accounts aa ON at.account_id = aa.id
            ORDER BY at.timestamp ASC
        """)).fetchall()
        
        for row in trades:
            timestamp = row[0].strftime('%Y-%m-%d %H:%M:%S') if row[0] else 'N/A'
            agent = row[1] or 'N/A'
            strategy = row[2] or 'N/A'
            symbol = row[3] or 'N/A'
            action = row[4].upper() if row[4] else 'N/A'
            size_notional = f"${row[5]:.2f}" if row[5] else '$0.00'
            confidence = f"{row[6]*100:.0f}%" if row[6] else 'N/A'
            pnl = f"${row[7]:.2f}" if row[7] else '$0.00'
            rationale = row[8] or 'No rationale'
            
            print(f"{timestamp} | {agent} | {strategy} | {symbol} | {action} | {size_notional} | {confidence} | {pnl} | {rationale}")
        
        print()
        print(f"Total trades: {len(trades)}")
        
        print()
        print("=" * 120)
        print("OPEN POSITIONS: ENTRY PRICE vs CURRENT PRICE")
        print("=" * 120)
        print()
        print("AGENT | STRATEGY | SYMBOL | SIDE | QUANTITY | ENTRY_PRICE | CURRENT_PRICE | UNREALIZED_PNL | OPENED_AT")
        print("-" * 120)
        
        positions = conn.execute(text("""
            SELECT 
                aa.agent_name,
                aa.strategy_name,
                ap.symbol,
                ap.side,
                ap.size,
                ap.entry_price,
                ap.current_price,
                ap.unrealized_pnl,
                ap.opened_at
            FROM arena_positions ap
            JOIN arena_accounts aa ON ap.account_id = aa.id
            ORDER BY aa.agent_name, aa.strategy_name, ap.opened_at
        """)).fetchall()
        
        if positions:
            for row in positions:
                agent = row[0] or 'N/A'
                strategy = row[1] or 'N/A'
                symbol = row[2] or 'N/A'
                side = row[3].upper() if row[3] else 'N/A'
                quantity = f"{row[4]:.6f}" if row[4] else '0'
                entry_price = f"${row[5]:.2f}" if row[5] else '$0.00'
                current_price = f"${row[6]:.2f}" if row[6] else '$0.00'
                unrealized_pnl = f"${row[7]:.2f}" if row[7] else '$0.00'
                opened_at = row[8].strftime('%Y-%m-%d %H:%M:%S') if row[8] else 'N/A'
                
                print(f"{agent} | {strategy} | {symbol} | {side} | {quantity} | {entry_price} | {current_price} | {unrealized_pnl} | {opened_at}")
            
            print()
            print(f"Total open positions: {len(positions)}")
        else:
            print("No open positions")
        
        print()
        print("=" * 120)
        print("AUDIT COMPLETE")
        print("=" * 120)

if __name__ == "__main__":
    run_audit()
