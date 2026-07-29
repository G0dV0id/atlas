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

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """FastAPI dependency — yields a session, guarantees it's closed."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables. Call once at startup or via a migration script.

    In a real production system you'd use Alembic for migrations instead
    of create_all — but for a solo month-one build, create_all is the
    right amount of complexity. Reach for Alembic once you need to evolve
    the schema without dropping data.
    """
    from app.models import Base
    Base.metadata.create_all(bind=engine)
    run_migrations()

def run_migrations():
    """Run Alembic migrations programmatically."""
    from alembic import command
    from alembic.config import Config
    from pathlib import Path
    
    alembic_cfg = Config(Path(__file__).parent.parent / "alembic.ini")
    command.upgrade(alembic_cfg, "head")
