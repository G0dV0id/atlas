from __future__ import annotations
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.hybrid_search import HybridResult

logger = logging.getLogger("atlas.reranker")

def rerank_results(question: str, results: list[HybridResult], top_k: int) -> list[HybridResult]:
    """
    Re-ranks hybrid search results to improve precision.
    In a full production environment, this would call a Cross-Encoder model
    or a dedicated reranking API (like Cohere). 
    For now, this serves as the integration point after RRF.
    """
    logger.info(f"Reranking {len(results)} results for question: {question}")
    
    # Currently just a pass-through/truncation since LLM reranking is too slow
    # and we lack a dedicated cross-encoder in the free API constraints.
    return results[:top_k]
