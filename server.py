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
    from sqlalchemy import create_engine, text
    from datetime import datetime
    
    app = Flask(__name__)
    app.config['TEMPLATES_AUTO_RELOAD'] = False
    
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
                rationales=rationales,
                summary=summary,
                generated_at=datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            )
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
    import time
    time.sleep(2)
    print("\nStarting trading engine in background...")
    _scheduler = start_trading_engine(run_initial_cycle=True)
    if not _scheduler:
        print("Warning: Trading engine not started (no agents)")


def main():
    global _scheduler
    
    print("=" * 60)
    print("AI Trading Engine + Dashboard Server")
    print("=" * 60)
    
    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)
    atexit.register(lambda: _scheduler.shutdown(wait=False) if _scheduler else None)
    
    print("\nInitializing database...")
    try:
        init_db()
        print("Database initialized successfully")
    except Exception as e:
        print(f"Warning: Database initialization error: {e}")
    
    import threading
    engine_thread = threading.Thread(target=start_engine_background, daemon=True)
    engine_thread.start()
    
    print("\nStarting Flask dashboard server...")
    app = create_app()
    
    port = int(os.environ.get("PORT", 5000))
    print(f"Server running on http://0.0.0.0:{port}")
    print("Dashboard available at /dashboard")
    print("Trading engine starting in background...")
    
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
