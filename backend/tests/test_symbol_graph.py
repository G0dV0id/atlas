from app.models import File, Repo, Symbol
from app.symbol_graph import get_callees, get_callers


def test_symbol_graph_nonexistent(db_session):
    callers = get_callers(db_session, repo_id=1, symbol_id=999)
    assert callers == []

    callees = get_callees(db_session, repo_id=1, symbol_id=999)
    assert callees == []


def test_symbol_graph_callers_and_callees(db_session):
    repo = Repo(url="https://github.com/test/repo", clone_path="/tmp/test", status="ready")
    db_session.add(repo)
    db_session.commit()

    file_record = File(repo_id=repo.id, path="auth.py", language="python", content="def login(): pass", sha="abc1234")
    db_session.add(file_record)
    db_session.commit()

    sym_a = Symbol(
        file_id=file_record.id,
        name="login_handler",
        symbol_type="function",
        start_line=1,
        end_line=10,
        source_code="def login_handler(): verify_password()",
        calls=["verify_password"],
    )
    sym_b = Symbol(
        file_id=file_record.id,
        name="verify_password",
        symbol_type="function",
        start_line=12,
        end_line=20,
        source_code="def verify_password(): return True",
        calls=[],
    )
    db_session.add_all([sym_a, sym_b])
    db_session.commit()

    # sym_b is called by sym_a
    callers_of_b = get_callers(db_session, repo.id, sym_b.id)
    assert len(callers_of_b) == 1
    assert callers_of_b[0].id == sym_a.id

    # sym_a calls sym_b
    callees_of_a = get_callees(db_session, repo.id, sym_a.id)
    assert len(callees_of_a) == 1
    assert callees_of_a[0].id == sym_b.id

    # sym_a has no callers
    callers_of_a = get_callers(db_session, repo.id, sym_a.id)
    assert len(callers_of_a) == 0

    # sym_b has no callees
    callees_of_b = get_callees(db_session, repo.id, sym_b.id)
    assert len(callees_of_b) == 0
