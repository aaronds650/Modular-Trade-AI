"""
Arena Mode Dashboard - Read-only monitoring UI
Does not affect trading logic or scheduling.
"""
import os
from datetime import datetime, timedelta
from flask import Flask, render_template
from sqlalchemy import create_engine, text
from core.timezone_utils import format_mountain_time, get_mountain_time_str

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True

def get_db_connection():
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        return None
    engine = create_engine(database_url, pool_pre_ping=True)
    return engine.connect()

@app.route('/dashboard')
def dashboard():
    conn = get_db_connection()
    if not conn:
        return "Database not configured", 500
    
    try:
        runtime_status = get_runtime_status(conn)
        leaderboard = get_leaderboard(conn)
        agent_performance = get_agent_performance(conn)
        rationale_feed = get_rationale_feed(conn)
        summary = generate_summary(conn, leaderboard, agent_performance)
        
        return render_template(
            'dashboard.html',
            runtime=runtime_status,
            leaderboard=leaderboard,
            agents=agent_performance,
            rationales=rationale_feed,
            summary=summary,
            generated_at=get_mountain_time_str()
        )
    finally:
        conn.close()

def get_runtime_status(conn):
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
    
    return {
        'status': 'RUNNING',
        'started': format_mountain_time(result[0]) if result[0] else 'N/A',
        'last_cycle': format_mountain_time(result[1]) if result[1] else 'N/A',
        'interval': 15,
        'cycles': result[2] or 0,
        'errors_3h': error_count or 0
    }

def get_leaderboard(conn):
    results = conn.execute(text("""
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
    for i, row in enumerate(results):
        leaderboard.append({
            'rank': i + 1,
            'agent': row[0],
            'strategy': row[1],
            'return_pct': row[2] or 0,
            'drawdown_pct': row[3] or 0,
            'win_rate': row[4] or 0,
            'trades': row[5] or 0
        })
    return leaderboard

def get_agent_performance(conn):
    results = conn.execute(text("""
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
    for row in results:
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
    return agents

def get_rationale_feed(conn):
    results = conn.execute(text("""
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
    
    feed = []
    for row in results:
        feed.append({
            'timestamp': row[0].strftime('%Y-%m-%d %H:%M:%S') if row[0] else 'N/A',
            'agent': row[1],
            'strategy': row[2],
            'action': row[3].upper() if row[3] else 'N/A',
            'symbol': row[4] or 'N/A',
            'rationale': row[5] or 'No rationale'
        })
    return feed

def generate_summary(conn, leaderboard, agents):
    total_trades = conn.execute(text("SELECT COUNT(*) FROM arena_trades")).fetchone()[0] or 0
    with_rationale = conn.execute(text("""
        SELECT COUNT(*) FROM arena_trades 
        WHERE rationale IS NOT NULL AND rationale != '' AND rationale != 'No rationale provided'
    """)).fetchone()[0] or 0
    
    coverage = (with_rationale / total_trades * 100) if total_trades > 0 else 0
    
    leader = leaderboard[0] if leaderboard else None
    
    most_active = max(agents, key=lambda x: x['total_trades']) if agents else None
    most_conservative = min(agents, key=lambda x: x['total_trades']) if agents else None
    
    return {
        'leader': f"{leader['agent']}-{leader['strategy']}" if leader else 'N/A',
        'leader_return': leader['return_pct'] if leader else 0,
        'most_active': f"{most_active['agent']}-{most_active['strategy']}" if most_active else 'N/A',
        'most_active_trades': most_active['total_trades'] if most_active else 0,
        'most_conservative': f"{most_conservative['agent']}-{most_conservative['strategy']}" if most_conservative else 'N/A',
        'most_conservative_trades': most_conservative['total_trades'] if most_conservative else 0,
        'total_trades': total_trades,
        'rationale_coverage': coverage
    }

@app.route('/')
def index():
    return '<a href="/dashboard">Go to Dashboard</a>'

@app.after_request
def add_header(response):
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
