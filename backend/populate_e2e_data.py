import os
import sys

sys.path.insert(0, os.path.abspath("backend"))

from app.db import SessionLocal, init_db
from app.metrics import record_usage
from app.models import File, Repo, Symbol


def setup_e2e_data():
    init_db()
    db = SessionLocal()

    # Check if sample repo exists
    existing = db.query(Repo).filter(Repo.url == "https://github.com/atlas/sample-service").first()
    if existing:
        print(f"Sample repo already exists with ID {existing.id}")
        return existing.id

    repo = Repo(
        url="https://github.com/atlas/sample-service",
        clone_path="/tmp/atlas_sample_service",
        commit_sha="a1b2c3d4e5f67890",
        status="indexed",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    # 1. Auth File
    f_auth = File(
        repo_id=repo.id,
        path="src/auth.py",
        language="python",
        content="""import hashlib

def verify_password(plain: str, hashed: str) -> bool:
    \"\"\"Verifies password against stored sha256 hash.\"\"\"
    return hashlib.sha256(plain.encode()).hexdigest() == hashed

def generate_token(user_id: str) -> str:
    \"\"\"Generates a dummy authentication token.\"\"\"
    return f"token_{user_id}_secret"

def login_user(username: str, plain_pass: str) -> str:
    \"\"\"Authenticates user and returns session token.\"\"\"
    dummy_hash = "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8"
    if verify_password(plain_pass, dummy_hash):
        return generate_token(username)
    raise ValueError("Invalid credentials")
""",
        sha="authsha123",
    )
    db.add(f_auth)
    db.commit()
    db.refresh(f_auth)

    s_verify = Symbol(
        file_id=f_auth.id,
        name="verify_password",
        symbol_type="function",
        start_line=3,
        end_line=5,
        source_code="def verify_password(plain: str, hashed: str) -> bool:\n    \"\"\"Verifies password against stored sha256 hash.\"\"\"\n    return hashlib.sha256(plain.encode()).hexdigest() == hashed",
        docstring="Verifies password against stored sha256 hash.",
        calls=[],
    )
    s_gen_token = Symbol(
        file_id=f_auth.id,
        name="generate_token",
        symbol_type="function",
        start_line=7,
        end_line=9,
        source_code="def generate_token(user_id: str) -> str:\n    \"\"\"Generates a dummy authentication token.\"\"\"\n    return f\"token_{user_id}_secret\"",
        docstring="Generates a dummy authentication token.",
        calls=[],
    )
    s_login = Symbol(
        file_id=f_auth.id,
        name="login_user",
        symbol_type="function",
        start_line=11,
        end_line=17,
        source_code=(
            "def login_user(username: str, plain_pass: str) -> str:\n"
            '    """Authenticates user and returns session token."""\n'
            '    dummy_hash = "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8"\n'
            "    if verify_password(plain_pass, dummy_hash):\n"
            "        return generate_token(username)\n"
            '    raise ValueError("Invalid credentials")'
        ),
        docstring="Authenticates user and returns session token.",
        calls=["verify_password", "generate_token"],
    )
    db.add_all([s_verify, s_gen_token, s_login])

    # 2. Server / API File
    f_api = File(
        repo_id=repo.id,
        path="src/server.py",
        language="python",
        content="""from src.auth import login_user

def handle_login_request(payload: dict) -> dict:
    \"\"\"Processes incoming login HTTP POST.\"\"\"
    token = login_user(payload['user'], payload['pass'])
    return {"status": "ok", "token": token}

def deprecated_unused_audit():
    \"\"\"Legacy audit function that is never invoked.\"\"\"
    print("Old audit log system")
""",
        sha="server123",
    )
    db.add(f_api)
    db.commit()
    db.refresh(f_api)

    s_handle = Symbol(
        file_id=f_api.id,
        name="handle_login_request",
        symbol_type="function",
        start_line=3,
        end_line=6,
        source_code="def handle_login_request(payload: dict) -> dict:\n    \"\"\"Processes incoming login HTTP POST.\"\"\"\n    token = login_user(payload['user'], payload['pass'])\n    return {\"status\": \"ok\", \"token\": token}",
        docstring="Processes incoming login HTTP POST.",
        calls=["login_user"],
    )
    s_dead = Symbol(
        file_id=f_api.id,
        name="deprecated_unused_audit",
        symbol_type="function",
        start_line=8,
        end_line=10,
        source_code="def deprecated_unused_audit():\n    \"\"\"Legacy audit function that is never invoked.\"\"\"\n    print(\"Old audit log system\")",
        docstring="Legacy audit function that is never invoked.",
        calls=[],
    )
    db.add_all([s_handle, s_dead])
    db.commit()

    # Record some initial mock usage so Cost Panel has data immediately
    record_usage("generation", 1540, 420)
    record_usage("embeddings", 3200, 0)
    record_usage("review", 850, 210)

    print(f"Successfully seeded sample repository ID: {repo.id}")
    db.close()
    return repo.id

if __name__ == "__main__":
    setup_e2e_data()
