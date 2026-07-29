from sqlalchemy.orm import Session
from app.models import Symbol, File

def get_callers(db: Session, repo_id: int, symbol_id: int) -> list[Symbol]:
    """
    Finds symbols in the same repo that call the given symbol.
    Since we only have 'calls' as a JSON array of strings (e.g. ['verify_password']),
    we check if the target symbol's name is in the 'calls' array of other symbols.
    This is a heuristic as described in the architecture.
    """
    target = db.get(Symbol, symbol_id)
    if not target:
        return []

    # SQLAlchemy JSON array containment might be complex across dialects,
    # so we can use a simpler approach or a basic string match if strictly JSON.
    # We will do a generic LIKE query which is safe enough for this prototype.
    name = target.name
    query = (
        db.query(Symbol)
        .join(File)
        .filter(File.repo_id == repo_id)
        .filter(Symbol.calls.cast(str).like(f'%"{name}"%'))
    )
    return query.all()

def get_callees(db: Session, repo_id: int, symbol_id: int) -> list[Symbol]:
    """
    Finds symbols in the same repo that are called by the given symbol.
    """
    target = db.get(Symbol, symbol_id)
    if not target or not target.calls:
        return []

    # Get the names this symbol calls
    called_names = list(target.calls)
    if not called_names:
        return []

    query = (
        db.query(Symbol)
        .join(File)
        .filter(File.repo_id == repo_id)
        .filter(Symbol.name.in_(called_names))
    )
    return query.all()
