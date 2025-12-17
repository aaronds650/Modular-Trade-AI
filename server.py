"""
Production server - runs Arena trading engine + Flask dashboard together.
Single entry point for deployment.
"""
import os
import signal
import sys
import atexit

from database import init_db
from main import start_trading_engine

_scheduler = None

def shutdown_handler(signum=None, frame=None):
    """Graceful shutdown of scheduler."""
    global _scheduler
    if _scheduler:
        print("\nShutting down trading scheduler...")
        _scheduler.shutdown(wait=False)
    sys.exit(0)

def create_app():
    """Create and configure the Flask application."""
    from flask import Flask, render_template
    from flask_cors import CORS
    from sqlalchemy import create_engine, text
    from datetime import datetime
    
    app = Flask(__name__)
    app.config['TEMPLATES_AUTO_RELOAD'] = False
    
    CORS(app, origins="*")
    
    def get_db_connection():
        database_url = os.getenv('DATABASE_URL')
        if not database_url:
            return None
        engine = create_engine(database_url, pool_pre_ping=True)
        return engine.connect()
    
    @app.route('/')
    def index():
        return 'Arena Mode running. <a href="/dashboard">View Dashboard</a>', 200
    
    @app.route('/health')
    def health():
        return 'OK', 200
    
    @app.route('/admin/reset_db_force')
    def admin_reset_db_force():
        conn = get_db_connection()
        if not conn:
            return "Database not configured", 500
        
        try:
            conn.execute(text("DELETE FROM arena_trades"))
            conn.execute(text("DELETE FROM arena_positions"))
            conn.execute(text("DELETE FROM arena_snapshots"))
            conn.execute(text("UPDATE arena_accounts SET current_balance = 10000.00, is_failed = FALSE, failed_at = NULL, failure_reason = NULL"))
            conn.commit()
            conn.close()
            return "LIVE DATABASE WIPED. ARENA RESET COMPLETE.", 200
        except Exception as e:
            conn.rollback()
            conn.close()
            return f"Error: {str(e)}", 500
    
    @app.route('/dashboard')
    def dashboard():
        conn = get_db_connection()
        if not conn:
            return "Database not configured", 500
        
        try:
            result = conn.execute(text("""
                SELECT 
                    MIN(timestamp) as first_snapshot,
                    MAX(timestamp) as last_snapshot,
                    COUNT(DISTINCT DATE_TRUNC('minute', timestamp)) as cycle_count
                FROM arena_snapshots
            """)).fetchone()
            
            error_count = conn.execute(text("""
                SELECT COUNT(*) FROM arena_trades 
                WHERE rationale LIKE 'Stop-loss%' 
                AND timestamp > NOW() - INTERVAL '3 hours'
            """)).fetchone()[0]
            
            runtime = {
                'status': 'RUNNING',
                'started': result[0].strftime('%Y-%m-%d %H:%M:%S UTC') if result[0] else 'N/A',
                'last_cycle': result[1].strftime('%Y-%m-%d %H:%M:%S UTC') if result[1] else 'N/A',
                'interval': 15,
                'cycles': result[2] or 0,
                'errors_3h': error_count or 0
            }
            
            leaderboard_results = conn.execute(text("""
                SELECT 
                    aa.agent_name,
                    aa.strategy_name,
                    s.total_return_pct,
                    s.max_drawdown_pct,
                    s.win_rate,
                    s.total_trades
                FROM arena_snapshots s
                JOIN arena_accounts aa ON s.account_id = aa.id
                WHERE s.timestamp = (SELECT MAX(timestamp) FROM arena_snapshots WHERE account_id = s.account_id)
                ORDER BY s.total_return_pct DESC
            """)).fetchall()
            
            leaderboard = []
            for i, row in enumerate(leaderboard_results):
                leaderboard.append({
                    'rank': i + 1,
                    'agent': row[0],
                    'strategy': row[1],
                    'return_pct': row[2] or 0,
                    'drawdown_pct': row[3] or 0,
                    'win_rate': row[4] or 0,
                    'trades': row[5] or 0
                })
            
            agent_results = conn.execute(text("""
                SELECT 
                    aa.agent_id,
                    aa.agent_name,
                    aa.strategy_name,
                    aa.starting_balance,
                    aa.current_balance,
                    aa.is_failed,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id) as total_trades,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id AND action = 'buy') as buys,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id AND action = 'close') as closes,
                    s.total_value,
                    s.total_return_pct
                FROM arena_accounts aa
                LEFT JOIN arena_snapshots s ON s.account_id = aa.id
                    AND s.timestamp = (SELECT MAX(timestamp) FROM arena_snapshots WHERE account_id = aa.id)
                ORDER BY s.total_return_pct DESC NULLS LAST
            """)).fetchall()
            
            cycle_count = conn.execute(text("""
                SELECT COUNT(DISTINCT DATE_TRUNC('minute', timestamp)) FROM arena_snapshots
            """)).fetchone()[0] or 1
            
            agents = []
            for row in agent_results:
                total_trades = row[6] or 0
                buys = row[7] or 0
                closes = row[8] or 0
                holds = cycle_count - total_trades
                
                agents.append({
                    'agent': row[1],
                    'strategy': row[2],
                    'cash_balance': row[4] or 0,
                    'total_value': row[9] or row[4] or 0,
                    'return_pct': row[10] or 0,
                    'total_trades': total_trades,
                    'buys': buys,
                    'closes': closes,
                    'holds': max(0, holds),
                    'failed': row[5] or False
                })
            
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
                ORDER BY at.timestamp DESC
                LIMIT 25
            """)).fetchall()
            
            rationales = []
            for row in rationale_results:
                rationales.append({
                    'timestamp': row[0].strftime('%Y-%m-%d %H:%M:%S') if row[0] else 'N/A',
                    'agent': row[1],
                    'strategy': row[2],
                    'action': row[3].upper() if row[3] else 'N/A',
                    'symbol': row[4] or 'N/A',
                    'rationale': row[5] or 'No rationale'
                })
            
            total_trades = conn.execute(text("SELECT COUNT(*) FROM arena_trades")).fetchone()[0] or 0
            with_rationale = conn.execute(text("""
                SELECT COUNT(*) FROM arena_trades 
                WHERE rationale IS NOT NULL AND rationale != '' AND rationale != 'No rationale provided'
            """)).fetchone()[0] or 0
            
            coverage = (with_rationale / total_trades * 100) if total_trades > 0 else 0
            leader = leaderboard[0] if leaderboard else None
            most_active = max(agents, key=lambda x: x['total_trades']) if agents else None
            most_conservative = min(agents, key=lambda x: x['total_trades']) if agents else None
            
            positions_results = conn.execute(text("""
                SELECT 
                    aa.agent_name,
                    aa.strategy_name,
                    ap.symbol,
                    ap.side,
                    ap.size,
                    ap.entry_price,
                    ap.current_price,
                    ap.unrealized_pnl,
                    ap.opened_at,
                    (SELECT at.confidence FROM arena_trades at 
                     WHERE at.account_id = ap.account_id 
                       AND at.symbol = ap.symbol 
                       AND at.action = 'buy'
                     ORDER BY at.timestamp DESC LIMIT 1) as confidence
                FROM arena_positions ap
                JOIN arena_accounts aa ON ap.account_id = aa.id
                ORDER BY ap.opened_at DESC
            """)).fetchall()
            
            positions = []
            for row in positions_results:
                entry_price = row[5] or 0
                current_price = row[6] or entry_price
                size = row[4] or 0
                notional = size * current_price
                unrealized_pnl = row[7] or 0
                entry_notional = size * entry_price if entry_price > 0 else 1
                pnl_pct = (unrealized_pnl / entry_notional * 100) if entry_notional > 0 else 0
                
                positions.append({
                    'agent': row[0],
                    'strategy': row[1],
                    'symbol': row[2],
                    'side': row[3].upper() if row[3] else 'N/A',
                    'quantity': size,
                    'entry_price': entry_price,
                    'current_price': current_price,
                    'notional': notional,
                    'unrealized_pnl': unrealized_pnl,
                    'pnl_pct': pnl_pct,
                    'confidence': row[9] or 0,
                    'opened_at': row[8].strftime('%Y-%m-%d %H:%M') if row[8] else 'N/A'
                })
            
            recent_trades_results = conn.execute(text("""
                SELECT 
                    at.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    at.symbol,
                    at.action,
                    at.size,
                    at.entry_price,
                    at.exit_price,
                    at.pnl,
                    at.confidence,
                    at.computed_position_size,
                    at.rationale
                FROM arena_trades at
                JOIN arena_accounts aa ON at.account_id = aa.id
                ORDER BY at.timestamp DESC
                LIMIT 20
            """)).fetchall()
            
            recent_trades = []
            for row in recent_trades_results:
                size = row[5] or 0
                price = row[7] if row[7] else (row[6] or 0)
                notional = row[10] or (size * price)
                rationale = row[11] or ''
                if len(rationale) > 120:
                    rationale = rationale[:117] + '...'
                
                recent_trades.append({
                    'timestamp': row[0].strftime('%Y-%m-%d %H:%M:%S') if row[0] else 'N/A',
                    'agent': row[1],
                    'strategy': row[2],
                    'symbol': row[3],
                    'action': row[4].upper() if row[4] else 'N/A',
                    'notional': notional,
                    'quantity': size,
                    'price': price,
                    'pnl': row[8] or 0,
                    'confidence': row[9] or 0,
                    'rationale': rationale
                })
            
            summary = {
                'leader': f"{leader['agent']}-{leader['strategy']}" if leader else 'N/A',
                'leader_return': leader['return_pct'] if leader else 0,
                'most_active': f"{most_active['agent']}-{most_active['strategy']}" if most_active else 'N/A',
                'most_active_trades': most_active['total_trades'] if most_active else 0,
                'most_conservative': f"{most_conservative['agent']}-{most_conservative['strategy']}" if most_conservative else 'N/A',
                'most_conservative_trades': most_conservative['total_trades'] if most_conservative else 0,
                'total_trades': total_trades,
                'rationale_coverage': coverage
            }
            
            return render_template(
                'dashboard.html',
                runtime=runtime,
                leaderboard=leaderboard,
                agents=agents,
                positions=positions,
                recent_trades=recent_trades,
                rationales=rationales,
                summary=summary,
                generated_at=datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            )
        finally:
            conn.close()
    
    @app.route('/api/state')
    def api_state():
        """Full state API for external dashboard - mirrors 100% of web dashboard data."""
        from flask import jsonify
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database not configured'}), 500
        
        try:
            # System Status / Runtime
            result = conn.execute(text("""
                SELECT 
                    MIN(timestamp) as first_snapshot,
                    MAX(timestamp) as last_snapshot,
                    COUNT(DISTINCT DATE_TRUNC('minute', timestamp)) as cycle_count
                FROM arena_snapshots
            """)).fetchone()
            
            error_count = conn.execute(text("""
                SELECT COUNT(*) FROM arena_trades 
                WHERE rationale LIKE 'Stop-loss%' 
                AND timestamp > NOW() - INTERVAL '3 hours'
            """)).fetchone()[0]
            
            system_status = {
                'status': 'RUNNING',
                'started': result[0].isoformat() if result[0] else None,
                'last_cycle': result[1].isoformat() if result[1] else None,
                'interval_minutes': 15,
                'cycles_completed': result[2] or 0,
                'stop_loss_triggers_3h': error_count or 0
            }
            
            # Leaderboard
            leaderboard_results = conn.execute(text("""
                SELECT 
                    aa.agent_name,
                    aa.strategy_name,
                    s.total_return_pct,
                    s.max_drawdown_pct,
                    s.win_rate,
                    s.total_trades,
                    s.sharpe_ratio
                FROM arena_snapshots s
                JOIN arena_accounts aa ON s.account_id = aa.id
                WHERE s.timestamp = (SELECT MAX(timestamp) FROM arena_snapshots WHERE account_id = s.account_id)
                ORDER BY s.total_return_pct DESC
            """)).fetchall()
            
            leaderboard = []
            for i, row in enumerate(leaderboard_results):
                leaderboard.append({
                    'rank': i + 1,
                    'agent': row[0],
                    'strategy': row[1],
                    'return_pct': float(row[2]) if row[2] else 0,
                    'max_drawdown_pct': float(row[3]) if row[3] else 0,
                    'win_rate': float(row[4]) if row[4] else 0,
                    'total_trades': row[5] or 0,
                    'sharpe_ratio': float(row[6]) if row[6] else None
                })
            
            # Per-Agent Performance
            cycle_count = conn.execute(text("""
                SELECT COUNT(DISTINCT DATE_TRUNC('minute', timestamp)) FROM arena_snapshots
            """)).fetchone()[0] or 1
            
            agent_results = conn.execute(text("""
                SELECT 
                    aa.agent_id,
                    aa.agent_name,
                    aa.strategy_name,
                    aa.starting_balance,
                    aa.current_balance,
                    aa.is_failed,
                    aa.failed_at,
                    aa.failure_reason,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id) as total_trades,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id AND action = 'buy') as buys,
                    (SELECT COUNT(*) FROM arena_trades WHERE account_id = aa.id AND action = 'close') as closes,
                    s.total_value,
                    s.total_return_pct,
                    s.cash_balance as snapshot_cash,
                    s.positions_value
                FROM arena_accounts aa
                LEFT JOIN arena_snapshots s ON s.account_id = aa.id
                    AND s.timestamp = (SELECT MAX(timestamp) FROM arena_snapshots WHERE account_id = aa.id)
                ORDER BY s.total_return_pct DESC NULLS LAST
            """)).fetchall()
            
            agents = []
            for row in agent_results:
                total_trades = row[8] or 0
                buys = row[9] or 0
                closes = row[10] or 0
                holds = cycle_count - total_trades
                
                agents.append({
                    'agent_id': row[0],
                    'agent': row[1],
                    'strategy': row[2],
                    'starting_balance': float(row[3]) if row[3] else 10000.0,
                    'cash_balance': float(row[4]) if row[4] else 0,
                    'total_value': float(row[11]) if row[11] else float(row[4]) if row[4] else 0,
                    'positions_value': float(row[14]) if row[14] else 0,
                    'return_pct': float(row[12]) if row[12] else 0,
                    'total_trades': total_trades,
                    'buys': buys,
                    'closes': closes,
                    'holds': max(0, holds),
                    'is_failed': row[5] or False,
                    'failed_at': row[6].isoformat() if row[6] else None,
                    'failure_reason': row[7]
                })
            
            # Open Positions with Original Thesis
            positions_results = conn.execute(text("""
                SELECT 
                    aa.agent_name,
                    aa.strategy_name,
                    ap.symbol,
                    ap.side,
                    ap.size,
                    ap.entry_price,
                    ap.current_price,
                    ap.unrealized_pnl,
                    ap.opened_at,
                    ap.stop_loss,
                    ap.take_profit,
                    (SELECT at.confidence FROM arena_trades at 
                     WHERE at.account_id = ap.account_id 
                       AND at.symbol = ap.symbol 
                       AND at.action = 'buy'
                     ORDER BY at.timestamp DESC LIMIT 1) as confidence,
                    (SELECT at.rationale FROM arena_trades at 
                     WHERE at.account_id = ap.account_id 
                       AND at.symbol = ap.symbol 
                       AND at.action = 'buy'
                     ORDER BY at.timestamp DESC LIMIT 1) as original_thesis
                FROM arena_positions ap
                JOIN arena_accounts aa ON ap.account_id = aa.id
                ORDER BY ap.opened_at DESC
            """)).fetchall()
            
            positions = []
            for row in positions_results:
                entry_price = float(row[5]) if row[5] else 0
                current_price = float(row[6]) if row[6] else entry_price
                size = float(row[4]) if row[4] else 0
                notional = size * current_price
                unrealized_pnl = float(row[7]) if row[7] else 0
                entry_notional = size * entry_price if entry_price > 0 else 1
                pnl_pct = (unrealized_pnl / entry_notional * 100) if entry_notional > 0 else 0
                
                positions.append({
                    'agent': row[0],
                    'strategy': row[1],
                    'symbol': row[2],
                    'side': row[3].upper() if row[3] else 'N/A',
                    'size': size,
                    'entry_price': entry_price,
                    'current_price': current_price,
                    'notional': notional,
                    'unrealized_pnl': unrealized_pnl,
                    'pnl_pct': pnl_pct,
                    'stop_loss': float(row[9]) if row[9] else None,
                    'take_profit': float(row[10]) if row[10] else None,
                    'confidence': float(row[11]) if row[11] else 0,
                    'original_thesis': row[12] or 'No thesis recorded',
                    'opened_at': row[8].isoformat() if row[8] else None
                })
            
            # Recent Trades with full rationale
            recent_trades_results = conn.execute(text("""
                SELECT 
                    at.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    at.symbol,
                    at.action,
                    at.size,
                    at.entry_price,
                    at.exit_price,
                    at.pnl,
                    at.confidence,
                    at.computed_position_size,
                    at.rationale
                FROM arena_trades at
                JOIN arena_accounts aa ON at.account_id = aa.id
                ORDER BY at.timestamp DESC
                LIMIT 50
            """)).fetchall()
            
            recent_trades = []
            for row in recent_trades_results:
                size = float(row[5]) if row[5] else 0
                price = float(row[7]) if row[7] else (float(row[6]) if row[6] else 0)
                notional = float(row[10]) if row[10] else (size * price)
                
                recent_trades.append({
                    'timestamp': row[0].isoformat() if row[0] else None,
                    'agent': row[1],
                    'strategy': row[2],
                    'symbol': row[3],
                    'action': row[4].upper() if row[4] else 'N/A',
                    'notional': notional,
                    'size': size,
                    'entry_price': float(row[6]) if row[6] else 0,
                    'exit_price': float(row[7]) if row[7] else None,
                    'pnl': float(row[8]) if row[8] else 0,
                    'confidence': float(row[9]) if row[9] else 0,
                    'rationale': row[11] or 'No rationale'
                })
            
            # Activity Logs / Rationale Feed (full history, last 100)
            rationale_results = conn.execute(text("""
                SELECT 
                    at.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    at.action,
                    at.symbol,
                    at.rationale,
                    at.confidence,
                    at.pnl
                FROM arena_trades at
                JOIN arena_accounts aa ON at.account_id = aa.id
                ORDER BY at.timestamp DESC
                LIMIT 100
            """)).fetchall()
            
            activity_logs = []
            for row in rationale_results:
                activity_logs.append({
                    'timestamp': row[0].isoformat() if row[0] else None,
                    'agent': row[1],
                    'strategy': row[2],
                    'action': row[3].upper() if row[3] else 'N/A',
                    'symbol': row[4] or 'N/A',
                    'rationale': row[5] or 'No rationale',
                    'confidence': float(row[6]) if row[6] else 0,
                    'pnl': float(row[7]) if row[7] else None
                })
            
            # Summary Statistics
            total_trades = conn.execute(text("SELECT COUNT(*) FROM arena_trades")).fetchone()[0] or 0
            with_rationale = conn.execute(text("""
                SELECT COUNT(*) FROM arena_trades 
                WHERE rationale IS NOT NULL AND rationale != '' AND rationale != 'No rationale provided'
            """)).fetchone()[0] or 0
            
            coverage = (with_rationale / total_trades * 100) if total_trades > 0 else 0
            leader = leaderboard[0] if leaderboard else None
            most_active = max(agents, key=lambda x: x['total_trades']) if agents else None
            most_conservative = min(agents, key=lambda x: x['total_trades']) if agents else None
            
            summary = {
                'leader': f"{leader['agent']}-{leader['strategy']}" if leader else None,
                'leader_return_pct': leader['return_pct'] if leader else 0,
                'most_active': f"{most_active['agent']}-{most_active['strategy']}" if most_active else None,
                'most_active_trades': most_active['total_trades'] if most_active else 0,
                'most_conservative': f"{most_conservative['agent']}-{most_conservative['strategy']}" if most_conservative else None,
                'most_conservative_trades': most_conservative['total_trades'] if most_conservative else 0,
                'total_trades': total_trades,
                'rationale_coverage_pct': coverage
            }
            
            # Fetch current market data with indicators
            market_data = {}
            try:
                import ccxt
                import pandas as pd
                from core.indicators import TechnicalIndicators
                from config import TRADING_SYMBOLS
                
                exchange = ccxt.kraken({'enableRateLimit': True})
                
                for symbol in TRADING_SYMBOLS:
                    try:
                        ohlcv = exchange.fetch_ohlcv(symbol, '5m', limit=150)
                        if ohlcv and len(ohlcv) > 0:
                            candles = [{'timestamp': c[0], 'open': c[1], 'high': c[2], 'low': c[3], 'close': c[4], 'volume': c[5]} for c in ohlcv]
                            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                            indicators = TechnicalIndicators.calculate_all(candles)
                            current_price = float(df['close'].iloc[-1])
                            
                            # 24h stats from candles
                            if len(df) >= 288:  # 24h of 5-min candles
                                price_24h_ago = float(df['close'].iloc[-288])
                                change_24h = ((current_price - price_24h_ago) / price_24h_ago) * 100
                                high_24h = float(df['high'].iloc[-288:].max())
                                low_24h = float(df['low'].iloc[-288:].min())
                                volume_24h = float(df['volume'].iloc[-288:].sum())
                            else:
                                price_24h_ago = float(df['close'].iloc[0])
                                change_24h = ((current_price - price_24h_ago) / price_24h_ago) * 100 if price_24h_ago > 0 else 0
                                high_24h = float(df['high'].max())
                                low_24h = float(df['low'].min())
                                volume_24h = float(df['volume'].sum())
                            
                            market_data[symbol] = {
                                'current_price': current_price,
                                'change_24h_pct': change_24h,
                                'high_24h': high_24h,
                                'low_24h': low_24h,
                                'volume_24h': volume_24h,
                                'indicators': {
                                    'z_score_price': indicators.get('z_score_price'),
                                    'z_score_volume': indicators.get('z_score_volume'),
                                    'linear_slope': indicators.get('linear_slope'),
                                    'vwap': indicators.get('vwap'),
                                    'vwap_distance': indicators.get('vwap_distance'),
                                    'adx': indicators.get('adx'),
                                    'rsi': indicators.get('rsi'),
                                    'macd': indicators.get('macd'),
                                    'macd_signal': indicators.get('macd_signal'),
                                    'macd_histogram': indicators.get('macd_histogram'),
                                    'sma_20': indicators.get('sma_20'),
                                    'sma_50': indicators.get('sma_50'),
                                    'ema_12': indicators.get('ema_12'),
                                    'ema_26': indicators.get('ema_26'),
                                    'bollinger_upper': indicators.get('bollinger_upper'),
                                    'bollinger_middle': indicators.get('bollinger_middle'),
                                    'bollinger_lower': indicators.get('bollinger_lower'),
                                    'atr': indicators.get('atr')
                                },
                                'regime': {
                                    'is_trending': indicators.get('adx', 0) > 25 if indicators.get('adx') else None,
                                    'volatility_squeeze': indicators.get('atr_pct', 0) < 1.5 if indicators.get('atr_pct') else None,
                                    'trend_direction': 'bullish' if indicators.get('linear_slope', 0) > 0 else 'bearish' if indicators.get('linear_slope', 0) < 0 else 'neutral'
                                }
                            }
                    except Exception as e:
                        market_data[symbol] = {'error': str(e)}
            except Exception as e:
                market_data = {'error': f'Failed to fetch market data: {str(e)}'}
            
            response = {
                'generated_at': datetime.utcnow().isoformat(),
                'system_status': system_status,
                'leaderboard': leaderboard,
                'agents': agents,
                'positions': positions,
                'recent_trades': recent_trades,
                'activity_logs': activity_logs,
                'summary': summary,
                'market_data': market_data
            }
            
            return jsonify(response)
        
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            conn.close()
    
    @app.after_request
    def add_header(response):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response
    
    return app


def start_engine_background():
    """Start trading engine in background thread."""
    global _scheduler
    print("\nInitializing database...")
    try:
        init_db()
        print("Database initialized successfully")
    except Exception as e:
        print(f"Warning: Database initialization error: {e}")
    
    print("\nStarting trading engine in background...")
    _scheduler = start_trading_engine(run_initial_cycle=True)
    if not _scheduler:
        print("Warning: Trading engine not started (no agents)")


def main():
    global _scheduler
    import threading
    
    print("=" * 60)
    print("AI Trading Engine + Dashboard Server")
    print("=" * 60)
    
    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)
    atexit.register(lambda: _scheduler.shutdown(wait=False) if _scheduler else None)
    
    print("\nStarting Flask dashboard server...")
    app = create_app()
    
    engine_thread = threading.Thread(target=start_engine_background, daemon=True)
    engine_thread.start()
    
    port = int(os.environ.get("PORT", 5000))
    print(f"Server running on http://0.0.0.0:{port}")
    print("Dashboard available at /dashboard")
    print("Database and trading engine initializing in background...")
    
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
