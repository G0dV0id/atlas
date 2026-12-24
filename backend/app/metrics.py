"""
Token usage tracking for all external API calls (OpenAI, Anthropic).

Design rationale:
Every module that calls an external LLM or embedding API records its token
usage here. This serves two purposes:

  1. Operational visibility — if your monthly API bill spikes, you can look
     at /metrics to see which operation type (embedding, generation, review,
     summary, decomposition) is responsible, rather than staring at a
     single aggregate number on the billing dashboard.

  2. Per-repo cost estimation — since metrics are tagged by operation, the
     cost_tracker module can apply published per-token pricing to produce
     USD estimates (see cost_tracker.py).

Why in-memory counters (not Postgres):
For month-1, in-memory counters are the simplest correct thing — they're
thread-safe via threading.Lock, zero-latency, and require no schema
migrations. The tradeoff is they reset on process restart. This is
acceptable for a single-worker deployment where you're monitoring costs
session-by-session. If you need historical cost data across restarts,
promote this to a Postgres table later — the recording interface
(record_usage) won't change, only the storage backend.

Thread safety note:
FastAPI uses a threadpool for sync endpoints, so multiple requests CAN
call record_usage concurrently. The Lock serializes counter updates.
This is not a performance concern — we're incrementing integers, not
holding the lock across I/O.
"""

import logging
import threading
from dataclasses import dataclass, field

logger = logging.getLogger("atlas.metrics")

_lock = threading.Lock()

# Counters keyed by operation name
_token_counts: dict[str, dict[str, int]] = {}
_call_counts: dict[str, int] = {}


@dataclass
class UsageRecord:
    """Snapshot of usage for a single operation type."""

    operation: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    call_count: int


@dataclass
class MetricsSnapshot:
    """Full snapshot of all recorded usage across all operations."""

    operations: list[UsageRecord] = field(default_factory=list)
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    total_calls: int = 0


def record_usage(operation: str, input_tokens: int, output_tokens: int = 0) -> None:
    """
    Records token usage for an API call. Call this after every external
    API interaction (embedding, generation, review, summary, decomposition).

    Args:
        operation: Identifier for the operation type, e.g. "embedding",
                   "generation", "review", "summary", "decomposition".
        input_tokens: Number of input/prompt tokens consumed.
        output_tokens: Number of output/completion tokens produced (0 for
                       embedding calls, which only have input tokens).
    """
    with _lock:
        if operation not in _token_counts:
            _token_counts[operation] = {"input_tokens": 0, "output_tokens": 0}
            _call_counts[operation] = 0

        _token_counts[operation]["input_tokens"] += input_tokens
        _token_counts[operation]["output_tokens"] += output_tokens
        _call_counts[operation] += 1

    logger.debug(f"Recorded usage: operation={operation} input_tokens={input_tokens} output_tokens={output_tokens}")


def get_metrics() -> MetricsSnapshot:
    """
    Returns a point-in-time snapshot of all recorded usage. Thread-safe —
    takes the lock to read a consistent view of all counters.
    """
    with _lock:
        operations = []
        total_input = 0
        total_output = 0
        total_calls = 0

        for op in sorted(_token_counts.keys()):
            counts = _token_counts[op]
            calls = _call_counts.get(op, 0)
            input_t = counts["input_tokens"]
            output_t = counts["output_tokens"]

            operations.append(
                UsageRecord(
                    operation=op,
                    input_tokens=input_t,
                    output_tokens=output_t,
                    total_tokens=input_t + output_t,
                    call_count=calls,
                )
            )

            total_input += input_t
            total_output += output_t
            total_calls += calls

        return MetricsSnapshot(
            operations=operations,
            total_input_tokens=total_input,
            total_output_tokens=total_output,
            total_tokens=total_input + total_output,
            total_calls=total_calls,
        )


def reset_metrics() -> None:
    """Resets all counters. Primarily used in tests."""
    with _lock:
        _token_counts.clear()
        _call_counts.clear()
