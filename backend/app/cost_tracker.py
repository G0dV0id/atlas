"""
Cost estimation from token usage metrics.

Takes a MetricsSnapshot (from metrics.py) and produces USD cost estimates
using published per-token pricing from OpenAI and Anthropic.

Why separate from metrics.py:
Metrics tracks raw counts — it doesn't know or care about dollar amounts.
Cost estimation is a presentation concern that maps counts to prices.
Keeping them separate means pricing updates (which change frequently as
providers adjust rates) are isolated to this one file.

Pricing notes (as of 2024-Q4, will need periodic updates):
- OpenAI text-embedding-3-small: $0.02 per 1M input tokens
- OpenAI gpt-4o: $2.50 per 1M input, $10.00 per 1M output
- Anthropic claude-3.5-sonnet: $3.00 per 1M input, $15.00 per 1M output

These are list prices — actual costs may differ if you're on a
volume/enterprise plan. Update the constants below as needed.
"""

from dataclasses import dataclass, field

from app.metrics import MetricsSnapshot

# Pricing per 1M tokens (USD)
# Update these when providers change pricing
PRICING: dict[str, dict[str, float]] = {
    "embedding": {
        "input": 0.02,  # text-embedding-3-small
        "output": 0.0,
    },
    "generation": {
        "input": 3.00,  # claude-3.5-sonnet (or gpt-4o at $2.50)
        "output": 15.00,  # claude-3.5-sonnet (or gpt-4o at $10.00)
    },
    "review": {
        "input": 3.00,
        "output": 15.00,
    },
    "summary": {
        "input": 3.00,
        "output": 15.00,
    },
    "decomposition": {
        "input": 3.00,
        "output": 15.00,
    },
}

# Default pricing for operations not explicitly listed
DEFAULT_PRICING = {
    "input": 3.00,
    "output": 15.00,
}


@dataclass
class OperationCost:
    """USD cost breakdown for a single operation type."""

    operation: str
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float
    input_tokens: int
    output_tokens: int
    call_count: int


@dataclass
class CostEstimate:
    """Full cost estimate across all tracked operations."""

    operations: list[OperationCost] = field(default_factory=list)
    total_cost_usd: float = 0.0
    disclaimer: str = "Cost estimates are based on published list prices and may not reflect actual billing if you are on a volume or enterprise plan. Pricing is approximate and should be verified against your provider dashboard."


def _tokens_to_usd(token_count: int, price_per_million: float) -> float:
    """Converts a token count to USD using per-million-token pricing."""
    return (token_count / 1_000_000) * price_per_million


def estimate_costs(snapshot: MetricsSnapshot) -> CostEstimate:
    """
    Converts a MetricsSnapshot into USD cost estimates using the pricing
    constants defined above.
    """
    operations: list[OperationCost] = []
    total = 0.0

    for usage in snapshot.operations:
        pricing = PRICING.get(usage.operation, DEFAULT_PRICING)
        input_cost = _tokens_to_usd(usage.input_tokens, pricing["input"])
        output_cost = _tokens_to_usd(usage.output_tokens, pricing["output"])
        op_total = input_cost + output_cost

        operations.append(
            OperationCost(
                operation=usage.operation,
                input_cost_usd=round(input_cost, 6),
                output_cost_usd=round(output_cost, 6),
                total_cost_usd=round(op_total, 6),
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                call_count=usage.call_count,
            )
        )

        total += op_total

    return CostEstimate(
        operations=operations,
        total_cost_usd=round(total, 6),
    )
