"""
Engine + session management. Standard SQLAlchemy 2.0 pattern.

We use a synchronous engine here deliberately, not async. Ingestion is
CPU/IO-bound in ways that don't benefit much from async at this scale
(single repo clone, single parse pass), and keeping it synchronous makes
Week 1 much easier to reason about and debug. You can revisit async later
once you're handling concurrent ingestion requests under load — don't
reach for it before you have that problem.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """FastAPI dependency — yields a session, guarantees it's closed."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database schema via Alembic migrations, with create_all fallback."""
    try:
        run_migrations()
    except Exception:
        from app.models import Base

        Base.metadata.create_all(engine)


def run_migrations():
    """Run Alembic migrations programmatically."""
    from pathlib import Path

    from alembic.config import Config

    from alembic import command

    alembic_cfg = Config(Path(__file__).parent.parent / "alembic.ini")
    command.upgrade(alembic_cfg, "head")
