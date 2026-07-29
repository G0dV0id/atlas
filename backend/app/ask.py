"""
The complete Week 3 pipeline: question -> hybrid retrieval -> grounded
generation -> structured answer with verified citations.

This is deliberately a thin orchestration layer — all the real logic
lives in hybrid_search.py (retrieval) and generation.py (generation +
citation verification). Keeping this file thin means you can test and
debug retrieval and generation independently (per Theory 1.6's advice
about keeping "retrieval found the wrong thing" separable from "the LLM
misused good context"), and this module is only responsible for wiring
them together in the right order.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.generation import GroundedAnswer, generate_grounded_answer
from app.hybrid_search import hybrid_search


@dataclass
class AskResponse:
    question: str
    answer: GroundedAnswer
    chunks_retrieved: int


def ask(db: Session, repo_id: int, question: str, top_k: int = 8) -> AskResponse:
    results = hybrid_search(db, repo_id, question, final_top_k=top_k)
    grounded = generate_grounded_answer(question, results)

    return AskResponse(
        question=question,
        answer=grounded,
        chunks_retrieved=len(results),
    )
