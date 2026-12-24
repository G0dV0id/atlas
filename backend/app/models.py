"""
Database schema for Atlas.

Design rationale (read this before touching the schema):

We have three tables, and the relationship between them mirrors the theory
directly:

    Repo (1) ---> (many) File (1) ---> (many) Symbol

A Repo is one ingested GitHub repository.
A File is one source file inside that repo (after filtering out
node_modules, binaries, etc. — see ingest.py).
A Symbol is one AST-derived unit: a function, a class, or a method.

Why Symbol is its own table instead of just storing raw file text:
This is the schema-level expression of the "chunk by AST boundary, not by
character count" decision from the theory (Theory 1.3). Every row in
`symbols` is a semantically complete unit — one function, one class — with
its own start/end line span. In Week 2, we embed one vector PER SYMBOL ROW,
not per file. This is what makes retrieval precise: when a query matches,
you get back "this exact function," not "somewhere in this 800-line file."

Why `calls` is a JSON column instead of a separate many-to-many table:
A proper `calls` edge table (caller_symbol_id, callee_symbol_id) is the
"correct" normalized design and is exactly what you'd promote into Neo4j
later if you build the knowledge-graph phase. For month 1, we only have
call *names* as extracted from the AST (e.g. "verify_password"), not yet
resolved to a specific Symbol row — resolving a call to the right function
across files/imports is a nontrivial linking problem (name collisions,
aliasing, dynamic dispatch) that we're deliberately deferring. Storing raw
call names as JSON now means Week 4's dead-code detection can still do a
best-effort cross-reference, without us pretending we've solved call
resolution.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def utcnow():
    return datetime.now(UTC)


class Repo(Base):
    __tablename__ = "repos"

    id = Column(Integer, primary_key=True)
    url = Column(String, nullable=False, unique=True)
    # local clone path on disk, e.g. /data/clones/<repo_id>
    clone_path = Column(String, nullable=False)
    # HEAD commit SHA at time of ingestion — lets you detect staleness later
    commit_sha = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")
    # pending -> cloning -> parsing -> embedding -> ready -> failed
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    files = relationship("File", back_populates="repo", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="repo", cascade="all, delete-orphan")


class File(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True)
    repo_id = Column(Integer, ForeignKey("repos.id", ondelete="CASCADE"), nullable=False)
    # path relative to repo root, e.g. "src/auth/login.py"
    path = Column(String, nullable=False)
    language = Column(String, nullable=False)  # "python" | "javascript" | "typescript"
    # raw file content, stored so Week 3 can show source snippets without
    # re-reading from disk (disk clone may be cleaned up after parsing)
    content = Column(Text, nullable=False)
    sha = Column(String, nullable=True)  # git blob sha, useful for change detection
    created_at = Column(DateTime, default=utcnow)

    repo = relationship("Repo", back_populates="files")
    symbols = relationship("Symbol", back_populates="file", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_files_repo_id_path", "repo_id", "path"),)


class Symbol(Base):
    __tablename__ = "symbols"

    id = Column(Integer, primary_key=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)

    symbol_type = Column(String, nullable=False)  # "function" | "class" | "method"
    name = Column(String, nullable=False)
    # for methods, the enclosing class name — NULL for top-level functions/classes
    parent_class = Column(String, nullable=True)

    # 1-indexed line numbers, inclusive — matches how editors/GitHub display lines
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)

    signature = Column(Text, nullable=True)  # e.g. "def authenticate_user(username, password)"
    docstring = Column(Text, nullable=True)
    source_code = Column(Text, nullable=False)  # exact source slice for this symbol

    # raw extracted call names, e.g. ["db.get_user", "verify_password"]
    # NOT resolved to specific Symbol ids — see module docstring above
    calls = Column(JSON, nullable=False, default=list)

    created_at = Column(DateTime, default=utcnow)

    file = relationship("File", back_populates="symbols")

    __table_args__ = (
        Index("ix_symbols_file_id", "file_id"),
        Index("ix_symbols_name", "name"),
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True)
    repo_id = Column(Integer, ForeignKey("repos.id", ondelete="CASCADE"), nullable=False)
    history = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime, default=utcnow)

    repo = relationship("Repo", back_populates="conversations")
