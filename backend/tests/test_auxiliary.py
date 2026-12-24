from app.dead_code import find_dead_code_candidates
from app.models import File, Symbol
from app.query_decomposition import decompose_query
from app.review import review_file
from app.summarize import summarize_folder


def test_dead_code_detection(db_session, sample_repo):
    db_session.add(sample_repo)
    db_session.commit()

    file = File(id=1, repo_id=sample_repo.id, path="src/main.py", language="python", content="")
    db_session.add(file)
    db_session.commit()

    # caller calls helper
    caller = Symbol(id=1, file_id=1, symbol_type="function", name="main_caller", parent_class=None, start_line=1, end_line=10, source_code="", calls=["helper"])
    helper = Symbol(id=2, file_id=1, symbol_type="function", name="helper", parent_class=None, start_line=11, end_line=20, source_code="", calls=[])
    dead_fn = Symbol(id=3, file_id=1, symbol_type="function", name="unused_function", parent_class=None, start_line=21, end_line=30, source_code="", calls=[])

    db_session.add_all([caller, helper, dead_fn])
    db_session.commit()

    report = find_dead_code_candidates(db_session, sample_repo.id)
    candidate_names = {c.name for c in report.candidates}

    assert "unused_function" in candidate_names
    assert "helper" not in candidate_names


def test_review_file(db_session, sample_file, sample_symbol):
    db_session.add(sample_file)
    db_session.add(sample_symbol)
    db_session.commit()

    result = review_file(db_session, sample_file.id)
    assert result.file_path == sample_file.path
    assert isinstance(result.findings, list)


def test_summarize_folder(db_session, sample_repo, sample_file, sample_symbol):
    db_session.add(sample_repo)
    sample_file.path = "src/auth/login.py"
    db_session.add(sample_file)
    db_session.add(sample_symbol)
    db_session.commit()

    summary = summarize_folder(db_session, sample_repo.id, "src/auth")
    assert summary.folder_path == "src/auth"
    assert summary.files_covered >= 1


def test_query_decomposition():
    queries = decompose_query("How does authentication work?")
    assert len(queries) >= 1
