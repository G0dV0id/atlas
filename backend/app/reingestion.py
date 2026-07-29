import logging
from sqlalchemy.orm import Session
from app.errors import NotFoundError
from app.models import Repo, File
from app.vectorstore import delete_repo_collection
from app.hybrid_search import invalidate_bm25_cache
from app.pipeline import ingest_repository

logger = logging.getLogger("atlas.reingestion")

def reingest_repo(db: Session, repo_id: int, background_tasks) -> Repo:
    """
    Clears all files and symbols for a given repository and triggers
    the ingestion pipeline to start fresh, while maintaining the same Repo ID.
    """
    repo = db.get(Repo, repo_id)
    if not repo:
        raise NotFoundError(f"Repo {repo_id} not found")

    logger.info(f"Starting reingestion for repo {repo_id}")
    
    # 1. Clear Postgres children (Files cascade to Symbols)
    db.query(File).filter(File.repo_id == repo_id).delete()
    
    # 2. Reset repo status
    repo.status = "pending"
    db.commit()
    db.refresh(repo)

    # 3. Clear Qdrant collection and BM25 cache
    try:
        delete_repo_collection(repo_id)
    except Exception as e:
        logger.warning(f"Failed to delete Qdrant collection during reingestion (might not exist): {e}")
        
    invalidate_bm25_cache(repo_id)

    # 4. Kick off ingestion again
    background_tasks.add_task(ingest_repository, db, repo.id, repo.url)
    
    return repo
