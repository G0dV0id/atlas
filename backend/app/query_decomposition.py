import logging
from app.generation import _anthropic_client, _openai_client, GENERATION_MODEL

logger = logging.getLogger("atlas.query_decomposition")

SYSTEM_PROMPT = """You are a helpful assistant that optimizes search queries for a codebase.
The user will provide a complex question. Break it down into 1-3 distinct, simple search queries 
that would help retrieve the right code files (like function names, class names, or specific concepts).
Return ONLY the queries, one per line. Do not include any other text, bullets, or numbers."""

def decompose_query(question: str) -> list[str]:
    """
    Uses the configured LLM to break down a complex question into multiple simpler queries
    to improve retrieval coverage.
    """
    try:
        if _anthropic_client and ("claude" in GENERATION_MODEL.lower()):
            response = _anthropic_client.messages.create(
                model=GENERATION_MODEL,
                max_tokens=150,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": question}],
            )
            text = "".join(b.text for b in response.content if b.type == "text")
        else:
            response = _openai_client.chat.completions.create(
                model=GENERATION_MODEL,
                max_tokens=150,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question}
                ]
            )
            text = response.choices[0].message.content or ""
            
        queries = [q.strip("- *1234567890.") for q in text.split("\n") if q.strip()]
        return queries if queries else [question]
    except Exception as e:
        logger.warning(f"Query decomposition failed: {e}. Falling back to original query.")
        return [question]
