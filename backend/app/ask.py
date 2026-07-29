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
from app.conversation import get_or_create_conversation, add_message_to_conversation
from app.query_decomposition import decompose_query

@dataclass
class AskResponse:
    question: str
    answer: GroundedAnswer
    chunks_retrieved: int
    conversation_id: str | None = None


def ask(db: Session, repo_id: int, question: str, top_k: int = 8, conversation_id: str | None = None) -> AskResponse:
    conv = get_or_create_conversation(db, repo_id, conversation_id)
    add_message_to_conversation(db, conv, "user", question)
    
    sub_queries = decompose_query(question)
    
    # Run hybrid search for each subquery and combine
    all_results = []
    seen_ids = set()
    for q in sub_queries:
        res = hybrid_search(db, repo_id, q, final_top_k=max(4, top_k // len(sub_queries)))
        for r in res:
            if r.symbol_id not in seen_ids:
                seen_ids.add(r.symbol_id)
                all_results.append(r)
                
    # Optional: We could sort by rrf_score or let reranker handle it.
    all_results = all_results[:top_k * 2] # Keep an upper bound
    
    grounded = generate_grounded_answer(question, all_results, history=conv.history)
    add_message_to_conversation(db, conv, "assistant", grounded.answer_text)

    return AskResponse(
        question=question,
        answer=grounded,
        chunks_retrieved=len(all_results),
        conversation_id=conv.id,
    )
