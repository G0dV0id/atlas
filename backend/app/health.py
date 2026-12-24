import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.vectorstore import _client as qdrant_client

logger = logging.getLogger("atlas.health")
router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
@router.get("/")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    # Check Postgres
    try:
        db.execute(text("SELECT 1"))
    except Exception as e:
        logger.error(f"Postgres readiness check failed: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")

    # Check Qdrant
    try:
        qdrant_client.get_collections()
    except Exception as e:
        logger.error(f"Qdrant readiness check failed: {e}")
        raise HTTPException(status_code=503, detail="Vector store unavailable")

    return {"status": "ready"}
