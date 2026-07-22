import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db import Base
from backend.app.models import Repo
from backend.app.embeddings import OpenAIClient
from backend.app.anthropic import AnthropicClient

# Database fixture
@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    yield Session()

# Mock clients
@pytest.fixture
def mock_openai():
    class MockOpenAI:
        def embed(self, text):
            return [[0.1] * 1536]  # Dummy embedding
    return MockOpenAI()

@pytest.fixture
def mock_anthropic():
    class MockAnthropic:
        def generate_content(self, **kwargs):
            return {"content": "Mock answer"}
    return MockAnthropic()

# Sample data
@pytest.fixture
def sample_repo():
    return Repo(id=1, github_url="https://github.com/test/repo")
