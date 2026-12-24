"""
Unit tests for metrics usage tracking and cost estimation.
"""

from app.cost_tracker import estimate_costs
from app.metrics import get_metrics, record_usage, reset_metrics


def test_metrics_recording_and_snapshot():
    reset_metrics()

    record_usage("embedding", input_tokens=1000, output_tokens=0)
    record_usage("generation", input_tokens=500, output_tokens=250)
    record_usage("generation", input_tokens=400, output_tokens=100)

    snapshot = get_metrics()

    assert snapshot.total_calls == 3
    assert snapshot.total_input_tokens == 1900
    assert snapshot.total_output_tokens == 350
    assert snapshot.total_tokens == 2250

    op_names = {op.operation for op in snapshot.operations}
    assert "embedding" in op_names
    assert "generation" in op_names

    gen_op = next(op for op in snapshot.operations if op.operation == "generation")
    assert gen_op.call_count == 2
    assert gen_op.input_tokens == 900
    assert gen_op.output_tokens == 350


def test_cost_tracker_estimation():
    reset_metrics()
    # 1,000,000 embedding tokens @ $0.02 / 1M = $0.02
    record_usage("embedding", input_tokens=1_000_000, output_tokens=0)
    # 1,000,000 gen input @ $3.00, 1,000,000 gen output @ $15.00 = $18.00
    record_usage("generation", input_tokens=1_000_000, output_tokens=1_000_000)

    snapshot = get_metrics()
    estimate = estimate_costs(snapshot)

    assert abs(estimate.total_cost_usd - 18.02) < 1e-4

    embed_cost = next(op for op in estimate.operations if op.operation == "embedding")
    assert abs(embed_cost.total_cost_usd - 0.02) < 1e-4

    gen_cost = next(op for op in estimate.operations if op.operation == "generation")
    assert abs(gen_cost.total_cost_usd - 18.00) < 1e-4
