import logging

from app.config import settings
from app.generation import GENERATION_MODEL, _anthropic_client, _openai_client
from app.metrics import record_usage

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
    if settings.use_mock_providers or settings.openai_api_key in ("mock", "test", "mock-openai-key"):
        return [question]

    try:
        if _anthropic_client and ("claude" in GENERATION_MODEL.lower()):
            anthropic_resp = _anthropic_client.messages.create(
                model=GENERATION_MODEL,
                max_tokens=150,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": question}],  # type: ignore[arg-type]
            )
            text = "".join(b.text for b in anthropic_resp.content if b.type == "text")
            if hasattr(anthropic_resp, "usage") and anthropic_resp.usage:
                record_usage("decomposition", anthropic_resp.usage.input_tokens, anthropic_resp.usage.output_tokens)
        else:
            openai_resp = _openai_client.chat.completions.create(
                model=GENERATION_MODEL,
                max_tokens=150,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question},
                ],  # type: ignore[arg-type]
            )
            text = openai_resp.choices[0].message.content or ""
            if hasattr(openai_resp, "usage") and openai_resp.usage:
                record_usage("decomposition", openai_resp.usage.prompt_tokens, openai_resp.usage.completion_tokens)

        queries = [q.strip("- *1234567890.") for q in text.split("\n") if q.strip()]
        return queries if queries else [question]
    except Exception as e:
        logger.warning(f"Query decomposition failed: {e}. Falling back to original query.")
        return [question]
