"""
Backup and restore utilities for PostgreSQL and Qdrant vector storage.

Provides programmatic wrappers to generate full database dumps and
vector store snapshots for automated backup pipelines and disaster recovery.
"""

import logging
import subprocess

import httpx

from app.config import settings

logger = logging.getLogger("atlas.backup")


def backup_postgres(output_path: str) -> bool:
    """
    Dumps the PostgreSQL database to a SQL/archive file using pg_dump.
    """
    logger.info(f"Starting PostgreSQL backup to {output_path}")
    db_url = settings.database_url

    try:
        cmd = ["pg_dump", "--dbname", db_url, "-f", output_path]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        logger.info(f"PostgreSQL backup succeeded: {output_path}")
        return True

    except (subprocess.SubprocessError, FileNotFoundError) as e:
        logger.error(f"PostgreSQL backup failed: {e}")
        return False


def backup_qdrant(output_dir: str) -> list[str]:
    """
    Triggers snapshot creation on all active Qdrant collections via HTTP API.
    Returns list of generated snapshot file names.
    """
    qdrant_url = settings.qdrant_url.rstrip("/")
    logger.info(f"Starting Qdrant snapshots against {qdrant_url}")

    created_snapshots: list[str] = []
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.get(f"{qdrant_url}/collections")
            if resp.status_code != 200:
                logger.error(f"Failed to list Qdrant collections: {resp.text}")
                return []

            collections = resp.json().get("result", {}).get("collections", [])
            for col in collections:
                col_name = col.get("name")
                if not col_name:
                    continue

                snap_resp = client.post(f"{qdrant_url}/collections/{col_name}/snapshots")
                if snap_resp.status_code == 200:
                    snap_data = snap_resp.json().get("result", {})
                    snap_name = snap_data.get("name")
                    logger.info(f"Created Qdrant snapshot for {col_name}: {snap_name}")
                    if snap_name:
                        created_snapshots.append(f"{col_name}:{snap_name}")
                else:
                    logger.warning(f"Failed snapshot for {col_name}: {snap_resp.text}")

        return created_snapshots
    except Exception as e:
        logger.error(f"Qdrant backup failed: {e}")
        return []


def restore_postgres(input_path: str) -> bool:
    """Restores a PostgreSQL database dump using psql."""
    db_url = settings.database_url
    logger.info(f"Restoring PostgreSQL from {input_path}")
    try:
        cmd = ["psql", "--dbname", db_url, "-f", input_path]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        logger.info(f"PostgreSQL restore succeeded from {input_path}")
        return True
    except (subprocess.SubprocessError, FileNotFoundError) as e:
        logger.error(f"PostgreSQL restore failed: {e}")
        return False
