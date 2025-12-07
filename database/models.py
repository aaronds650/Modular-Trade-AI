from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON, ForeignKey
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
