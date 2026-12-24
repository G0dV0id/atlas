import os
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Mock the database URL before importing app.db
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["OPENAI_API_KEY"] = "mock-openai-key"
os.environ["ANTHROPIC_API_KEY"] = "mock-anthropic-key"

from datetime import UTC

from sqlalchemy.pool import StaticPool

from app.models import Base, File, Repo, Symbol


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture
def mock_openai(monkeypatch):
    """
    embeddings.py calls _client.embeddings.create(...) and reads
    response.data[i].embedding via attribute access — mock must match
    that exact shape, not a dict.
    """

    class _Embeddings:
        def create(self, model, input):
            data = [SimpleNamespace(embedding=[0.1] * 1536) for _ in input]
            return SimpleNamespace(data=data)

    class MockOpenAI:
        embeddings = _Embeddings()

    mock_client = MockOpenAI()
    monkeypatch.setattr("app.embeddings._client", mock_client)
    return mock_client


@pytest.fixture
def mock_anthropic(monkeypatch):
    """
    generation.py calls _client.messages.create(...) and reads
    response.content[i].type / .text via attribute access — mock must
    match that exact shape, not a dict.
    """

    class _Messages:
        def create(self, **kwargs):
            content = [SimpleNamespace(type="text", text="Mock answer [1]")]
            return SimpleNamespace(
                content=content,
                usage=SimpleNamespace(input_tokens=10, output_tokens=20),
            )

    class MockAnthropic:
        messages = _Messages()

    mock_client = MockAnthropic()
    monkeypatch.setattr("app.generation._anthropic_client", mock_client)
    return mock_client


@pytest.fixture
def sample_repo():
    from datetime import datetime

    return Repo(
        id=1,
        url="https://github.com/test/repo",
        clone_path="/tmp/repo",
        commit_sha="abcdef1234567890",
        status="pending",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


@pytest.fixture
def sample_file(sample_repo):
    from datetime import datetime

    return File(
        id=1,
        repo_id=sample_repo.id,
        path="src/auth/login.py",
        language="python",
        content="def login():\n    pass",
        sha="blob_sha_123",
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def sample_symbol(sample_file):
    from datetime import datetime

    return Symbol(
        id=1,
        file_id=sample_file.id,
        symbol_type="function",
        name="login",
        parent_class=None,
        start_line=1,
        end_line=5,
        signature="def login(username, password)",
        docstring="Authenticates a user.",
        source_code="def login(username, password):\n    pass",
        calls=[],
        created_at=datetime.now(UTC),
    )
