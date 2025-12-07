import signal
import sys
import time

from database import init_db
from core.scheduler import TradingScheduler
from core.simulator import run_simulation_cycle


def signal_handler(signum, frame):
    print("\nReceived shutdown signal...")
    if 'scheduler' in globals():
        scheduler.stop()
    sys.exit(0)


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


if __name__ == "__main__":
    main()
