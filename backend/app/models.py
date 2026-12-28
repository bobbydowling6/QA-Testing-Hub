from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Float
from sqlalchemy.orm import relationship
from .database import Base

def utc_now():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), default="user")  # "admin" or "user"
    created_at = Column(DateTime(timezone=True), default=utc_now)

class TestSuite(Base):
    __tablename__ = "test_suites"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    suite_type = Column(String(20), nullable=False)  # smoke | sanity | regression
    project = Column(String(80), default="default")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    cases = relationship("TestCase", back_populates="suite", cascade="all, delete-orphan")

class TestCase(Base):
    __tablename__ = "test_cases"
    id = Column(Integer, primary_key=True, index=True)
    suite_id = Column(
        Integer,
        ForeignKey("test_suites.id", ondelete="CASCADE"),
        nullable=True,
    )
    title = Column(String(200), nullable=False)
    steps = Column(Text, nullable=False)
    expected_result = Column(Text, nullable=False)
    status = Column(String(20), default="draft")  # draft | pass | fail | pending
    source = Column(String(20), default="manual")  # manual | ai
    github_issue_url = Column(String(255), nullable=True)
    suite = relationship("TestSuite", back_populates="cases")

class LoadTestRun(Base):
    __tablename__ = "load_test_runs"
    id = Column(Integer, primary_key=True, index=True)
    target_url = Column(String(255), nullable=False)
    virtual_users = Column(Integer, nullable=False)  # capped at 250
    total_requests = Column(Integer, nullable=False)
    success_rate = Column(Float, nullable=False)
    avg_latency_ms = Column(Float, nullable=False)
    passed = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)

class AutomationResult(Base):
    __tablename__ = "automation_results"
    id = Column(Integer, primary_key=True, index=True)
    framework = Column(String(30), nullable=False)  # playwright | selenium | cypress | junit
    suite_name = Column(String(150), nullable=False)
    total = Column(Integer, default=0)
    passed = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    uploaded_at = Column(DateTime(timezone=True), default=utc_now)

class InfoSecCheck(Base):
    __tablename__ = "infosec_checks"
    id = Column(Integer, primary_key=True, index=True)
    release_tag = Column(String(50), nullable=False, index=True)
    check_number = Column(Integer, nullable=False)  # 1..37
    title = Column(String(200), nullable=False)
    completed = Column(Boolean, default=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)