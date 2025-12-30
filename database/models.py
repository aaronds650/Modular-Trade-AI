from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON, ForeignKey, Boolean
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Observation(Base):
    __tablename__ = 'observations'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_name = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    symbol = Column(String(20), nullable=False)
    candles_data = Column(JSON, nullable=True)
    indicators = Column(JSON, nullable=True)
    balance_usdt = Column(Float, nullable=True)
    total_account_value = Column(Float, nullable=True)
    open_positions = Column(JSON, nullable=True)
    raw_observation = Column(Text, nullable=True)
    
    decisions = relationship("Decision", back_populates="observation")


class Decision(Base):
    __tablename__ = 'decisions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    observation_id = Column(Integer, ForeignKey('observations.id'), nullable=False)
    agent_name = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    action = Column(String(20), nullable=False)
    symbol = Column(String(20), nullable=True)
    size = Column(Float, nullable=True)
    order_type = Column(String(20), nullable=True)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    rationale = Column(Text, nullable=True)
    raw_response = Column(Text, nullable=True)
    is_valid = Column(Integer, default=1)
    validation_errors = Column(Text, nullable=True)
    
    observation = relationship("Observation", back_populates="decisions")
    executions = relationship("Execution", back_populates="decision")


class Execution(Base):
    __tablename__ = 'executions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    decision_id = Column(Integer, ForeignKey('decisions.id'), nullable=False)
    agent_name = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    order_id = Column(String(100), nullable=True)
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    size = Column(Float, nullable=False)
    price = Column(Float, nullable=True)
    status = Column(String(20), nullable=False)
    error_message = Column(Text, nullable=True)
    raw_response = Column(JSON, nullable=True)
    
    decision = relationship("Decision", back_populates="executions")


class Balance(Base):
    __tablename__ = 'balances'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_name = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    currency = Column(String(20), nullable=False)
    free = Column(Float, nullable=False)
    used = Column(Float, nullable=False)
    total = Column(Float, nullable=False)


class Error(Base):
    __tablename__ = 'errors'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_name = Column(String(50), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    error_type = Column(String(100), nullable=False)
    error_message = Column(Text, nullable=False)
    stack_trace = Column(Text, nullable=True)
    context = Column(JSON, nullable=True)


class ArenaAccount(Base):
    __tablename__ = 'arena_accounts'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(String(100), nullable=False, unique=True)
    agent_name = Column(String(50), nullable=False)
    strategy_name = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    starting_balance = Column(Float, nullable=False, default=10000.0)
    current_balance = Column(Float, nullable=False, default=10000.0)
    is_failed = Column(Boolean, default=False)
    failed_at = Column(DateTime, nullable=True)
    failure_reason = Column(Text, nullable=True)
    
    positions = relationship("ArenaPosition", back_populates="account")
    trades = relationship("ArenaTrade", back_populates="account")
    snapshots = relationship("ArenaSnapshot", back_populates="account")


class ArenaPosition(Base):
    __tablename__ = 'arena_positions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey('arena_accounts.id'), nullable=False)
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    size = Column(Float, nullable=False)
    entry_price = Column(Float, nullable=False)
    current_price = Column(Float, nullable=True)
    unrealized_pnl = Column(Float, default=0.0)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    opened_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    account = relationship("ArenaAccount", back_populates="positions")


class ArenaTrade(Base):
    __tablename__ = 'arena_trades'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey('arena_accounts.id'), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    agent_id = Column(String(100), nullable=False)
    agent_name = Column(String(50), nullable=False)
    strategy_name = Column(String(100), nullable=False)
    action = Column(String(20), nullable=False)
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    size = Column(Float, nullable=False)
    entry_price = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    fee = Column(Float, default=0.0)
    pnl = Column(Float, default=0.0)
    balance_before = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    rationale = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    computed_position_size = Column(Float, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    hold_reason = Column(Text, nullable=True)
    memory_reference = Column(Text, nullable=True)
    stop_loss_price = Column(Float, nullable=True)
    take_profit_price = Column(Float, nullable=True)
    
    account = relationship("ArenaAccount", back_populates="trades")


class ArenaSnapshot(Base):
    __tablename__ = 'arena_snapshots'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey('arena_accounts.id'), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    total_value = Column(Float, nullable=False)
    cash_balance = Column(Float, nullable=False)
    positions_value = Column(Float, nullable=False)
    total_return_pct = Column(Float, nullable=False)
    max_drawdown_pct = Column(Float, nullable=False)
    sharpe_ratio = Column(Float, nullable=True)
    win_rate = Column(Float, nullable=True)
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    
    account = relationship("ArenaAccount", back_populates="snapshots")
