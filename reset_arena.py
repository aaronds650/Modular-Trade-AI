#!/usr/bin/env python3
"""
Arena Reset Script
Wipes all trading history and resets agent accounts to $10,000
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database.db import get_session
from database.models import ArenaAccount, ArenaPosition, ArenaTrade, ArenaSnapshot

def reset_arena():
    print("=" * 60)
    print("ARENA RESET SCRIPT")
    print("=" * 60)
    
    with get_session() as session:
        print("\n[1/4] Wiping trade history...")
        trades_deleted = session.query(ArenaTrade).delete()
        print(f"  Deleted {trades_deleted} trades")
        
        print("\n[2/4] Wiping positions...")
        positions_deleted = session.query(ArenaPosition).delete()
        print(f"  Deleted {positions_deleted} positions")
        
        print("\n[3/4] Wiping performance snapshots...")
        snapshots_deleted = session.query(ArenaSnapshot).delete()
        print(f"  Deleted {snapshots_deleted} snapshots")
        
        print("\n[4/4] Resetting agent accounts to $10,000...")
        accounts = session.query(ArenaAccount).all()
        for account in accounts:
            account.current_balance = 10000.0
            account.is_failed = False
            account.failed_at = None
            account.failure_reason = None
            print(f"  Reset: {account.agent_id} -> $10,000.00")
        
        print("\n" + "=" * 60)
        print("RESET COMPLETE - Changes committed to database")
        print("=" * 60)
    
    with get_session() as session:
        print("\n[VERIFICATION]")
        trades_count = session.query(ArenaTrade).count()
        positions_count = session.query(ArenaPosition).count()
        snapshots_count = session.query(ArenaSnapshot).count()
        
        print(f"  Trades count: {trades_count}")
        print(f"  Positions count: {positions_count}")
        print(f"  Snapshots count: {snapshots_count}")
        
        print("\n  Agent Balances:")
        accounts = session.query(ArenaAccount).all()
        for account in accounts:
            status = "ACTIVE" if not account.is_failed else "FAILED"
            print(f"    {account.agent_id}: ${account.current_balance:,.2f} [{status}]")
        
        print("\n" + "=" * 60)
        print("Arena is ready for a fresh start!")
        print("=" * 60)

if __name__ == "__main__":
    reset_arena()
