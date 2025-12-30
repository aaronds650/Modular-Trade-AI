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
    from core.timezone_utils import format_mountain_time, get_mountain_time_str
    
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
                'started': format_mountain_time(result[0]) if result[0] else 'N/A',
                'last_cycle': format_mountain_time(result[1]) if result[1] else 'N/A',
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
                    'opened_at': format_mountain_time(row[8]) if row[8] else 'N/A'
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
                    'timestamp': format_mountain_time(row[0]) if row[0] else 'N/A',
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
                generated_at=get_mountain_time_str()
            )
        finally:
            conn.close()
    
    @app.route('/api/state')
    def api_state():
        """Full state API for external dashboard - strict data contract with 5 keys."""
        from flask import jsonify
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database not configured'}), 500
        
        STRATEGY_IDS = [
            'Grok_Comprehensive', 'Grok_Pattern', 'Grok_Ichimoku',
            'OpenAI_Comprehensive', 'OpenAI_Pattern',
            'Gemini_Comprehensive', 'Gemini_Pattern'
        ]
        
        def map_to_strategy_id(agent_name, strategy_name):
            agent_map = {'Grok': 'Grok', 'ChatGPT': 'OpenAI', 'Gemini': 'Gemini'}
            mapped_agent = agent_map.get(agent_name, agent_name)
            return f"{mapped_agent}_{strategy_name}"
        
        try:
            # Get cycle count for holds calculation (same as internal dashboard)
            cycle_count = conn.execute(text("""
                SELECT COUNT(DISTINCT DATE_TRUNC('minute', timestamp)) FROM arena_snapshots
            """)).fetchone()[0] or 1
            
            # 1. LEADERBOARD - All 7 strategies with required fields
            account_results = conn.execute(text("""
                SELECT 
                    aa.id,
                    aa.agent_name,
                    aa.strategy_name,
                    aa.starting_balance,
                    aa.current_balance,
                    COALESCE(s.total_value, aa.current_balance) as total_value,
                    COALESCE(s.total_return_pct, 0) as return_pct
                FROM arena_accounts aa
                LEFT JOIN arena_snapshots s ON s.account_id = aa.id 
                    AND s.timestamp = (SELECT MAX(timestamp) FROM arena_snapshots WHERE account_id = aa.id)
            """)).fetchall()
            
            trade_counts = conn.execute(text("""
                SELECT 
                    account_id,
                    COUNT(*) as total_trades,
                    SUM(CASE WHEN action = 'buy' THEN 1 ELSE 0 END) as buys,
                    SUM(CASE WHEN action IN ('sell', 'close') THEN 1 ELSE 0 END) as sells,
                    SUM(CASE WHEN action IN ('sell', 'close') AND pnl > 0 THEN 1 ELSE 0 END) as winning_trades,
                    SUM(CASE WHEN action IN ('sell', 'close') THEN 1 ELSE 0 END) as closed_trades
                FROM arena_trades
                WHERE action != 'hold'
                GROUP BY account_id
            """)).fetchall()
            trade_count_map = {row[0]: {
                'trades': row[1], 
                'buys': row[2], 
                'sells': row[3],
                'winning_trades': row[4] or 0,
                'closed_trades': row[5] or 0
            } for row in trade_counts}
            
            leaderboard_map = {}
            for row in account_results:
                account_id = row[0]
                strategy_id = map_to_strategy_id(row[1], row[2])
                counts = trade_count_map.get(account_id, {'trades': 0, 'buys': 0, 'sells': 0, 'winning_trades': 0, 'closed_trades': 0})
                total_trades = counts['trades'] or 0
                closed_trades = counts['closed_trades'] or 0
                winning_trades = counts['winning_trades'] or 0
                win_rate = (winning_trades / closed_trades * 100) if closed_trades > 0 else 0.0
                holds = max(0, cycle_count - total_trades)
                leaderboard_map[strategy_id] = {
                    'strategy_id': strategy_id,
                    'cash_balance': float(row[4]) if row[4] else 10000.0,
                    'total_value': float(row[5]) if row[5] else 10000.0,
                    'return_pct': float(row[6]) if row[6] else 0.0,
                    'trades': total_trades,
                    'buys': counts['buys'] or 0,
                    'sells': counts['sells'] or 0,
                    'holds': holds,
                    'win_rate': round(win_rate, 1)
                }
            
            leaderboard = []
            for sid in STRATEGY_IDS:
                if sid in leaderboard_map:
                    leaderboard.append(leaderboard_map[sid])
                else:
                    leaderboard.append({
                        'strategy_id': sid,
                        'cash_balance': 10000.0,
                        'total_value': 10000.0,
                        'return_pct': 0.0,
                        'trades': 0,
                        'buys': 0,
                        'sells': 0,
                        'holds': 0,
                        'win_rate': 0.0
                    })
            
            leaderboard.sort(key=lambda x: x['return_pct'], reverse=True)
            
            # 2. LIVE_POSITIONS - Open positions with required fields
            positions_results = conn.execute(text("""
                SELECT 
                    aa.agent_name,
                    aa.strategy_name,
                    ap.symbol,
                    ap.size,
                    ap.entry_price,
                    ap.current_price,
                    ap.unrealized_pnl,
                    (SELECT at.rationale FROM arena_trades at 
                     WHERE at.account_id = ap.account_id 
                       AND at.symbol = ap.symbol 
                       AND at.action = 'buy'
                     ORDER BY at.timestamp DESC LIMIT 1) as original_thesis
                FROM arena_positions ap
                JOIN arena_accounts aa ON ap.account_id = aa.id
                ORDER BY ap.opened_at DESC
            """)).fetchall()
            
            live_positions = []
            for row in positions_results:
                strategy_id = map_to_strategy_id(row[0], row[1])
                entry_price = float(row[4]) if row[4] else 0
                current_price = float(row[5]) if row[5] else entry_price
                pnl = float(row[6]) if row[6] else 0
                
                live_positions.append({
                    'strategy_id': strategy_id,
                    'asset': row[2],
                    'qty': float(row[3]) if row[3] else 0,
                    'entry_price': entry_price,
                    'current_price': current_price,
                    'pnl': pnl,
                    'original_thesis': row[7] or 'No thesis recorded'
                })
            
            # 3. TRADE_HISTORY - 50 most recent closed trades
            trade_history_results = conn.execute(text("""
                SELECT 
                    at.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    at.symbol,
                    at.action,
                    COALESCE(at.exit_price, at.entry_price) as price,
                    at.size,
                    at.pnl
                FROM arena_trades at
                JOIN arena_accounts aa ON at.account_id = aa.id
                WHERE at.action IN ('sell', 'close', 'buy')
                ORDER BY at.timestamp DESC
                LIMIT 50
            """)).fetchall()
            
            trade_history = []
            for row in trade_history_results:
                strategy_id = map_to_strategy_id(row[1], row[2])
                trade_history.append({
                    'timestamp': format_mountain_time(row[0]) if row[0] else None,
                    'strategy_id': strategy_id,
                    'asset': row[3],
                    'action': row[4].upper() if row[4] else 'N/A',
                    'price': float(row[5]) if row[5] else 0,
                    'size': float(row[6]) if row[6] else 0,
                    'pnl': float(row[7]) if row[7] else 0
                })
            
            # 4. DECISION_LOG - Recent AI thoughts/rationale
            decision_results = conn.execute(text("""
                SELECT 
                    at.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    at.rationale
                FROM arena_trades at
                JOIN arena_accounts aa ON at.account_id = aa.id
                WHERE at.rationale IS NOT NULL AND at.rationale != ''
                ORDER BY at.timestamp DESC
                LIMIT 100
            """)).fetchall()
            
            decision_log = []
            for row in decision_results:
                strategy_id = map_to_strategy_id(row[1], row[2])
                decision_log.append({
                    'timestamp': format_mountain_time(row[0]) if row[0] else None,
                    'strategy_id': strategy_id,
                    'rationale': row[3] or 'No rationale'
                })
            
            # 5. PNL_HISTORY - Time-series for chart
            pnl_results = conn.execute(text("""
                SELECT 
                    s.timestamp,
                    aa.agent_name,
                    aa.strategy_name,
                    s.total_value
                FROM arena_snapshots s
                JOIN arena_accounts aa ON s.account_id = aa.id
                ORDER BY s.timestamp ASC
            """)).fetchall()
            
            pnl_by_timestamp = {}
            for row in pnl_results:
                ts = format_mountain_time(row[0]) if row[0] else None
                if ts not in pnl_by_timestamp:
                    pnl_by_timestamp[ts] = {'timestamp': ts}
                    for sid in STRATEGY_IDS:
                        pnl_by_timestamp[ts][sid] = 10000.0
                
                strategy_id = map_to_strategy_id(row[1], row[2])
                pnl_by_timestamp[ts][strategy_id] = float(row[3]) if row[3] else 10000.0
            
            pnl_history = list(pnl_by_timestamp.values())
            
            # Return strict 5-key response matching frontend data contract
            response = {
                'leaderboard': leaderboard,
                'live_positions': live_positions,
                'trade_history': trade_history,
                'decision_log': decision_log,
                'pnl_history': pnl_history
            }
            
            return jsonify(response)
        
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            conn.close()
    
    @app.route('/debug/audit/<agent_id>')
    def debug_audit(agent_id):
        conn = get_db_connection()
        if not conn:
            return "Database not configured", 500
        try:
            account = conn.execute(text("""
                SELECT id, agent_name, strategy_name, starting_balance, current_balance
                FROM arena_accounts WHERE agent_id = :agent_id
            """), {'agent_id': agent_id}).fetchone()
            
            if not account:
                return f"<h2>Agent '{agent_id}' not found</h2>"
            
            account_id = account[0]
            
            positions = conn.execute(text("""
                SELECT symbol, size, entry_price, current_price
                FROM arena_positions WHERE account_id = :account_id
            """), {'account_id': account_id}).fetchall()
            
            positions_value = sum(float(p[1]) * float(p[3] or p[2]) for p in positions)
            total_value = float(account[4]) + positions_value
            
            trades = conn.execute(text("""
                SELECT action, pnl, size, entry_price, exit_price
                FROM arena_trades WHERE account_id = :account_id
            """), {'account_id': account_id}).fetchall()
            
            closed_trades = [t for t in trades if t[0] in ('sell', 'close')]
            total_closed = len(closed_trades)
            winning = [t for t in closed_trades if (t[1] or 0) > 0]
            losing = [t for t in closed_trades if (t[1] or 0) < 0]
            
            win_rate = (len(winning) / total_closed * 100) if total_closed > 0 else 0
            avg_win = sum(t[1] for t in winning) / len(winning) if winning else 0
            avg_loss = sum(t[1] for t in losing) / len(losing) if losing else 0
            
            html = f"""
            <html><head><title>Audit: {agent_id}</title></head>
            <body style="font-family: monospace; padding: 20px;">
            <h2>AUDIT REPORT: {agent_id}</h2>
            <h3>{account[1]} - {account[2]}</h3>
            <hr>
            <b>ACCOUNT STATE</b><br>
            Starting Balance: ${float(account[3]):,.2f}<br>
            Current Cash: ${float(account[4]):,.2f}<br>
            Positions Value: ${positions_value:,.2f}<br>
            <b>Total Value: ${total_value:,.2f}</b><br>
            Return: {((total_value - float(account[3])) / float(account[3]) * 100):+.2f}%<br>
            <hr>
            <b>TRADE STATISTICS</b><br>
            Total Trades (all): {len(trades)}<br>
            Closed Trades: {total_closed}<br>
            Winning Trades: {len(winning)}<br>
            Losing Trades: {len(losing)}<br>
            <b>Win Rate: {win_rate:.1f}%</b><br>
            <hr>
            <b>PNL ANALYSIS</b><br>
            Average Win: ${avg_win:,.2f}<br>
            Average Loss: ${avg_loss:,.2f}<br>
            <hr>
            <b>OPEN POSITIONS ({len(positions)})</b><br>
            """
            for p in positions:
                html += f"  {p[0]}: {float(p[1]):.6f} @ ${float(p[2]):,.2f} (now ${float(p[3] or p[2]):,.2f})<br>"
            
            html += f"""
            <hr>
            <b>CLOSED TRADE DETAILS</b><br>
            """
            for t in closed_trades:
                html += f"  {t[0].upper()}: PnL ${float(t[1] or 0):,.2f}<br>"
            
            html += "</body></html>"
            return html
            
        except Exception as e:
            return f"<h2>Error: {str(e)}</h2>"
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


app = create_app()

_engine_started = False

def post_fork(server, worker):
    """Gunicorn post_fork hook - start trading engine after fork."""
    global _engine_started
    if not _engine_started:
        _engine_started = True
        import threading
        engine_thread = threading.Thread(target=start_engine_background, daemon=True)
        engine_thread.start()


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
    
    engine_thread = threading.Thread(target=start_engine_background, daemon=True)
    engine_thread.start()
    
    port = int(os.environ.get("PORT", 5000))
    print(f"Server running on http://0.0.0.0:{port}")
    print("Dashboard available at /dashboard")
    print("Database and trading engine initializing in background...")
    
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
