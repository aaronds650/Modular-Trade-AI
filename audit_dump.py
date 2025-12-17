"""
24-Hour Deep Audit Script
Extracts trading logic data for analysis
"""
import os
import json
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from core.timezone_utils import format_mountain_time, get_mountain_time_str

def run_audit():
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        print("ERROR: DATABASE_URL not set")
        return
    
    engine = create_engine(database_url, pool_pre_ping=True)
    conn = engine.connect()
    
    audit_data = {
        'generated_at': get_mountain_time_str(),
        'audit_period': '24 hours',
        'sections': {}
    }
    
    try:
        # 1. RATIONALE LOG - Last 24 hours of decisions
        print("Extracting rationale logs...")
        rationale_results = conn.execute(text("""
            SELECT 
                at.timestamp,
                aa.agent_name,
                aa.strategy_name,
                at.action,
                at.symbol,
                at.rationale
            FROM arena_trades at
            JOIN arena_accounts aa ON at.account_id = aa.id
            WHERE at.timestamp > NOW() - INTERVAL '24 hours'
            ORDER BY at.timestamp DESC
        """)).fetchall()
        
        rationale_log = []
        for row in rationale_results:
            rationale_log.append({
                'timestamp': format_mountain_time(row[0]) if row[0] else None,
                'agent_name': f"{row[1]}_{row[2]}",
                'action': row[3].upper() if row[3] else 'N/A',
                'symbol': row[4] or 'N/A',
                'rationale': row[5] or 'No rationale'
            })
        audit_data['sections']['rationale_log'] = {
            'description': 'All decisions made in the last 24 hours',
            'count': len(rationale_log),
            'entries': rationale_log
        }
        
        # 2. MATH SNAPSHOT - Fetch live indicators for last 50 bars
        print("Extracting math snapshot (live market data)...")
        try:
            import ccxt
            import pandas as pd
            from core.indicators import TechnicalIndicators
            
            exchange = ccxt.kraken({'enableRateLimit': True})
            math_snapshot = {}
            
            for symbol in ['BTC/USDT', 'ETH/USDT', 'SOL/USDT']:
                try:
                    ohlcv = exchange.fetch_ohlcv(symbol, '5m', limit=50)
                    if ohlcv:
                        candles = [{'timestamp': c[0], 'open': c[1], 'high': c[2], 'low': c[3], 'close': c[4], 'volume': c[5]} for c in ohlcv]
                        
                        closes = [c['close'] for c in candles]
                        volumes = [c['volume'] for c in candles]
                        
                        import numpy as np
                        z_scores = []
                        slopes = []
                        vwap_distances = []
                        
                        for i in range(20, len(closes)):
                            window = closes[i-20:i+1]
                            mean = np.mean(window)
                            std = np.std(window) if np.std(window) > 0 else 1
                            z_score = (closes[i] - mean) / std
                            z_scores.append(z_score)
                            
                            x = np.arange(len(window))
                            slope = np.polyfit(x, window, 1)[0] / mean * 100
                            slopes.append(slope)
                            
                            typical_prices = [(candles[j]['high'] + candles[j]['low'] + candles[j]['close'])/3 for j in range(i-20, i+1)]
                            vols = [candles[j]['volume'] for j in range(i-20, i+1)]
                            vwap = sum(tp * v for tp, v in zip(typical_prices, vols)) / sum(vols) if sum(vols) > 0 else closes[i]
                            vwap_dist = (closes[i] - vwap) / vwap * 100 if vwap > 0 else 0
                            vwap_distances.append(vwap_dist)
                        
                        bars = []
                        for i, c in enumerate(candles[20:]):
                            bars.append({
                                'timestamp': datetime.fromtimestamp(c['timestamp']/1000).isoformat(),
                                'price': c['close'],
                                'z_score': round(z_scores[i], 4) if i < len(z_scores) else None,
                                'linear_slope': round(slopes[i], 4) if i < len(slopes) else None,
                                'vwap_distance_pct': round(vwap_distances[i], 4) if i < len(vwap_distances) else None
                            })
                        
                        math_snapshot[symbol] = {
                            'bars_count': len(bars),
                            'bars': bars
                        }
                except Exception as e:
                    math_snapshot[symbol] = {'error': str(e)}
            
            audit_data['sections']['math_snapshot'] = {
                'description': 'Last 30 bars with Z-Score, Linear Slope, VWAP Distance',
                'symbols': math_snapshot
            }
        except Exception as e:
            audit_data['sections']['math_snapshot'] = {'error': str(e)}
        
        # 3. SIZING AUDIT - Buy/Close actions with confidence, balance, size
        print("Extracting sizing audit...")
        sizing_results = conn.execute(text("""
            SELECT 
                at.timestamp,
                aa.agent_name,
                aa.strategy_name,
                at.action,
                at.symbol,
                at.confidence,
                at.computed_position_size,
                at.size,
                at.entry_price,
                (SELECT s.cash_balance FROM arena_snapshots s 
                 WHERE s.account_id = aa.id AND s.timestamp <= at.timestamp 
                 ORDER BY s.timestamp DESC LIMIT 1) as balance_at_trade
            FROM arena_trades at
            JOIN arena_accounts aa ON at.account_id = aa.id
            WHERE at.action IN ('buy', 'close', 'sell')
            AND at.timestamp > NOW() - INTERVAL '24 hours'
            ORDER BY at.timestamp DESC
        """)).fetchall()
        
        sizing_log = []
        for row in sizing_results:
            size = float(row[7]) if row[7] else 0
            price = float(row[8]) if row[8] else 0
            computed_size = float(row[6]) if row[6] else (size * price)
            
            sizing_log.append({
                'timestamp': format_mountain_time(row[0]) if row[0] else None,
                'agent_name': f"{row[1]}_{row[2]}",
                'action': row[3].upper() if row[3] else 'N/A',
                'symbol': row[4] or 'N/A',
                'confidence_score': float(row[5]) if row[5] else 0,
                'account_balance_at_trade': float(row[9]) if row[9] else None,
                'trade_size_usd': computed_size
            })
        
        audit_data['sections']['sizing_audit'] = {
            'description': 'Buy/Close trades with confidence scores and position sizing',
            'count': len(sizing_log),
            'entries': sizing_log
        }
        
        # 4. PERSISTENCE CHECK - Positions held > 4 hours
        print("Extracting persistence check...")
        persistence_results = conn.execute(text("""
            SELECT 
                aa.agent_name,
                aa.strategy_name,
                ap.symbol,
                ap.opened_at,
                EXTRACT(EPOCH FROM (NOW() - ap.opened_at))/3600 as hours_held,
                ap.size,
                ap.entry_price,
                ap.current_price,
                ap.unrealized_pnl
            FROM arena_positions ap
            JOIN arena_accounts aa ON ap.account_id = aa.id
            WHERE ap.opened_at < NOW() - INTERVAL '4 hours'
            ORDER BY ap.opened_at ASC
        """)).fetchall()
        
        stale_positions = []
        for row in persistence_results:
            stale_positions.append({
                'agent_name': f"{row[0]}_{row[1]}",
                'symbol': row[2],
                'opened_at': format_mountain_time(row[3]) if row[3] else None,
                'hours_held': round(float(row[4]), 2) if row[4] else 0,
                'size': float(row[5]) if row[5] else 0,
                'entry_price': float(row[6]) if row[6] else 0,
                'current_price': float(row[7]) if row[7] else 0,
                'unrealized_pnl': float(row[8]) if row[8] else 0
            })
        
        audit_data['sections']['persistence_check'] = {
            'description': 'Open positions held longer than 4 hours',
            'count': len(stale_positions),
            'alert': len(stale_positions) > 0,
            'entries': stale_positions
        }
        
        conn.close()
        
        # Write output
        output_file = 'audit_output.json'
        with open(output_file, 'w') as f:
            json.dump(audit_data, f, indent=2)
        
        print(f"\n{'='*60}")
        print("AUDIT COMPLETE")
        print(f"{'='*60}")
        print(f"Output saved to: {output_file}")
        print(f"\nSUMMARY:")
        print(f"  - Rationale entries (24h): {len(rationale_log)}")
        print(f"  - Sizing audit entries: {len(sizing_log)}")
        print(f"  - Stale positions (>4h): {len(stale_positions)}")
        print(f"\n{'='*60}")
        print("RAW JSON OUTPUT:")
        print(f"{'='*60}")
        print(json.dumps(audit_data, indent=2))
        
    except Exception as e:
        print(f"ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        conn.close()

if __name__ == '__main__':
    run_audit()
