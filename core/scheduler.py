import os
import threading
from datetime import datetime
from core.timezone_utils import get_mountain_time_str
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED

import config
from agents import GrokAgent, ChatGPTAgent, GeminiAgent


class TradingScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.agents = []
        self.is_running = False
        self._lock = threading.Lock()
    
    @property
    def agent_count(self) -> int:
        return len(self.agents)
    
    def _check_agent_requirements(self, agent_key: str) -> tuple:
        agent_config = config.AGENTS[agent_key]
        missing = []
        
        llm_key = os.getenv(agent_config['api_key_env'])
        if not llm_key:
            missing.append(agent_config['api_key_env'])
        
        kraken_key = os.getenv(agent_config['kraken_api_key_env'])
        if not kraken_key:
            missing.append(agent_config['kraken_api_key_env'])
        
        kraken_secret = os.getenv(agent_config['kraken_api_secret_env'])
        if not kraken_secret:
            missing.append(agent_config['kraken_api_secret_env'])
        
        return len(missing) == 0, missing
    
    def initialize_agents(self):
        print("Initializing trading agents...")
        
        agent_classes = {
            'grok': GrokAgent,
            'chatgpt': ChatGPTAgent,
            'gemini': GeminiAgent
        }
        
        for agent_key, agent_class in agent_classes.items():
            is_ready, missing = self._check_agent_requirements(agent_key)
            
            if is_ready:
                try:
                    agent = agent_class()
                    self.agents.append(agent)
                    print(f"  [OK] {agent_key.upper()} agent initialized")
                except Exception as e:
                    print(f"  [FAIL] {agent_key.upper()} agent failed to initialize: {e}")
            else:
                print(f"  [SKIP] {agent_key.upper()} agent - missing: {', '.join(missing)}")
        
        print(f"\nTotal agents initialized: {len(self.agents)}/3")
    
    def run_all_agents(self):
        with self._lock:
            if self.is_running:
                print("Previous cycle still running, skipping this cycle")
                return
            self.is_running = True
        
        try:
            print(f"\n{'='*60}")
            print(f"Starting trading cycle at {get_mountain_time_str()}")
            print(f"{'='*60}")
            
            for agent in self.agents:
                try:
                    result = agent.run_cycle()
                    print(f"Agent {agent.name} completed: {result.get('status')}")
                except Exception as e:
                    print(f"Error running agent {agent.name}: {e}")
            
            print(f"\n{'='*60}")
            print(f"Trading cycle completed at {get_mountain_time_str()}")
            print(f"{'='*60}")
            
        finally:
            with self._lock:
                self.is_running = False
    
    def _job_listener(self, event):
        if event.exception:
            print(f"Job failed with exception: {event.exception}")
    
    def start(self):
        print("Starting trading scheduler...")
        
        self.initialize_agents()
        
        if not self.agents:
            print("\nNo agents initialized. Please configure the required API keys:")
            print("  LLM Keys: OPENAI_API_KEY, GEMINI_API_KEY, XAI_API_KEY")
            print("  Kraken Keys: KRAKEN_API_KEY_<AGENT>, KRAKEN_API_SECRET_<AGENT>")
            print("\nScheduler is in standby mode. Restart after configuring keys.")
            return
        
        self.scheduler.add_listener(self._job_listener, EVENT_JOB_ERROR | EVENT_JOB_MISSED)
        
        self.scheduler.add_job(
            self.run_all_agents,
            trigger=IntervalTrigger(minutes=config.SCHEDULER_INTERVAL_MINUTES),
            id='trading_cycle',
            name='Trading Cycle',
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )
        
        self.scheduler.start()
        print(f"Scheduler started. Running every {config.SCHEDULER_INTERVAL_MINUTES} minutes.")
        
        print("\nExecuting initial trading cycle...")
        self.run_all_agents()
    
    def stop(self):
        print("Stopping trading scheduler...")
        self.scheduler.shutdown(wait=True)
        print("Scheduler stopped.")
    
    def get_next_run_time(self):
        job = self.scheduler.get_job('trading_cycle')
        if job:
            return job.next_run_time
        return None
