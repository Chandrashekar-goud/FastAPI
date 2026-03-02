"""
database.py — SQLite engine, session factory, and FastAPI dependency
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from grainger_poc.config import settings
from grainger_poc.models import Base

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},  # needed for SQLite
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Create all tables."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency: yields a DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
