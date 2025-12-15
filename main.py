import signal
import sys
import time
import os
import threading

from database import init_db
import config

_arena_scheduler = None
_arena_runner = None


def signal_handler(signum, frame):
    print("\nReceived shutdown signal...")
    if _arena_scheduler:
        _arena_scheduler.shutdown(wait=False)
    sys.exit(0)


def start_trading_engine(run_initial_cycle=True):
    """
    Start the Arena trading engine with a background scheduler.
    Returns the scheduler instance for management.
    Non-blocking - runs scheduler in background thread.
    """
    global _arena_scheduler, _arena_runner
    
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    from arena.runner import ArenaRunner
    
    print("\n" + "=" * 60)
    print(" ARENA MODE - Paper Trading Competition")
    print("=" * 60)
    print(f"Starting balance: ${config.ARENA_STARTING_BALANCE:,.2f}")
    print(f"Trading fee: {config.ARENA_TRADING_FEE_PERCENT}%")
    print(f"Failure threshold: {config.ARENA_FAILURE_THRESHOLD_PERCENT}% loss")
    print(f"Interval: {config.SCHEDULER_INTERVAL_MINUTES} minutes")
    print("=" * 60)
    
    print("\nInitializing arena agents...")
    _arena_runner = ArenaRunner()
    
    if not _arena_runner.agents:
        print("\nNo agents could be initialized. Please check:")
        print("  - API keys: XAI_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY")
        print("  - Prompt files in /prompts directory")
        return None
    
    print(f"\nTotal agents in arena: {len(_arena_runner.agents)}")
    
    if run_initial_cycle:
        print("\nRunning initial trading cycle...")
        _arena_runner.run_trading_cycle()
    
    _arena_scheduler = BackgroundScheduler()
    _arena_scheduler.add_job(
        _arena_runner.run_trading_cycle,
        trigger=IntervalTrigger(minutes=config.SCHEDULER_INTERVAL_MINUTES),
        id='arena_trading_cycle',
        name='Arena Trading Cycle',
        replace_existing=True
    )
    
    _arena_scheduler.start()
    print(f"\nArena scheduler started. Running every {config.SCHEDULER_INTERVAL_MINUTES} minutes.")
    
    return _arena_scheduler


def run_arena_mode():
    """Blocking version for standalone execution."""
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    from arena.runner import ArenaRunner
    
    print("\n" + "=" * 60)
    print(" ARENA MODE - Paper Trading Competition")
    print("=" * 60)
    print(f"Starting balance: ${config.ARENA_STARTING_BALANCE:,.2f}")
    print(f"Trading fee: {config.ARENA_TRADING_FEE_PERCENT}%")
    print(f"Failure threshold: {config.ARENA_FAILURE_THRESHOLD_PERCENT}% loss")
    print(f"Interval: {config.SCHEDULER_INTERVAL_MINUTES} minutes")
    print("=" * 60)
    
    print("\nInitializing arena agents...")
    arena = ArenaRunner()
    
    if not arena.agents:
        print("\nNo agents could be initialized. Please check:")
        print("  - API keys: XAI_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY")
        print("  - Prompt files in /prompts directory")
        return
    
    print(f"\nTotal agents in arena: {len(arena.agents)}")
    
    print("\nRunning initial trading cycle...")
    arena.run_trading_cycle()
    
    scheduler = BlockingScheduler()
    scheduler.add_job(
        arena.run_trading_cycle,
        trigger=IntervalTrigger(minutes=config.SCHEDULER_INTERVAL_MINUTES),
        id='arena_trading_cycle',
        name='Arena Trading Cycle',
        replace_existing=True
    )
    
    print(f"\nArena scheduler started. Running every {config.SCHEDULER_INTERVAL_MINUTES} minutes.")
    print("Press Ctrl+C to stop.\n")
    
    try:
        scheduler.start()
    except KeyboardInterrupt:
        print("\nShutting down arena...")
        scheduler.shutdown()


def run_live_mode():
    from core.scheduler import TradingScheduler
    from core.simulator import run_simulation_cycle
    
    global scheduler
    scheduler = TradingScheduler()
    
    print("\nStarting trading scheduler...")
    scheduler.start()
    
    if scheduler.agent_count == 0:
        run_simulation_cycle()
        print("\nEntering standby mode. Configure API keys and restart to enable live trading.")
    else:
        print("\nTrading engine is running. Press Ctrl+C to stop.")
        print(f"Next scheduled run: {scheduler.get_next_run_time()}")
    
    try:
        while True:
            time.sleep(60)
            next_run = scheduler.get_next_run_time()
            if next_run:
                print(f"[HEARTBEAT] Next trading cycle: {next_run}")
    except KeyboardInterrupt:
        print("\nShutting down...")
        scheduler.stop()


def main():
    print("=" * 60)
    print("AI Trading Engine - Starting Up")
    print("=" * 60)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    print("\nInitializing database...")
    try:
        init_db()
        print("Database initialized successfully")
    except Exception as e:
        print(f"Warning: Database initialization error: {e}")
        print("Continuing without database...")
    
    if config.ARENA_MODE:
        run_arena_mode()
    else:
        run_live_mode()


if __name__ == "__main__":
    main()
