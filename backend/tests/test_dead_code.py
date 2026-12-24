"""
Unit tests for dead code heuristic detection.
"""

from app.dead_code import find_dead_code_candidates
from app.models import File, Symbol


def test_dead_code_detection_heuristic(db_session, sample_repo):
    db_session.add(sample_repo)
    file = File(
        id=10,
        repo_id=sample_repo.id,
        path="src/service.py",
        language="python",
        content="def live_func():\n    pass",
    )
    db_session.add(file)

    # Caller symbol that calls "live_helper"
    caller = Symbol(
        id=101,
        file_id=file.id,
        symbol_type="function",
        name="main_runner",
        parent_class=None,
        start_line=1,
        end_line=5,
        source_code="def main_runner():\n    live_helper()",
        calls=["live_helper"],
    )
    # Callee symbol called by main_runner
    live_sym = Symbol(
        id=102,
        file_id=file.id,
        symbol_type="function",
        name="live_helper",
        parent_class=None,
        start_line=6,
        end_line=10,
        source_code="def live_helper():\n    pass",
        calls=[],
    )
    # Dead symbol not called by anything and not in allowlist
    dead_sym = Symbol(
        id=103,
        file_id=file.id,
        symbol_type="function",
        name="obsolete_unused_calc",
        parent_class=None,
        start_line=11,
        end_line=15,
        source_code="def obsolete_unused_calc():\n    pass",
        calls=[],
    )
    # Dunder / Entrypoint symbol that should be excluded from dead code candidates
    dunder_sym = Symbol(
        id=104,
        file_id=file.id,
        symbol_type="function",
        name="__init__",
        parent_class=None,
        start_line=16,
        end_line=20,
        source_code="def __init__():\n    pass",
        calls=[],
    )

    db_session.add_all([caller, live_sym, dead_sym, dunder_sym])
    db_session.commit()

    report = find_dead_code_candidates(db_session, sample_repo.id)

    assert report.total_symbols_analyzed == 4
    candidate_names = [c.name for c in report.candidates]

    assert "obsolete_unused_calc" in candidate_names
    assert "live_helper" not in candidate_names
    assert "__init__" not in candidate_names
