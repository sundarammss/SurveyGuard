"""
Integration tests for the evaluation harness.
"""
import pytest
from app.services.fraud_detection.evaluation.harness import run_evaluation, EvaluationReport


def test_run_evaluation_synthetic():
    report = run_evaluation(survey_id=99, injection_rate=0.2, session=None, seed=42, contamination=0.2)

    assert isinstance(report, EvaluationReport)
    assert report.survey_id == 99
    assert report.n_responses == 50  # 5 enumerators * 10 responses
    assert report.n_injected == 10  # 20% of 50
    assert report.n_clean == 40

    # Precision, recall, f1
    assert 0.0 <= report.precision <= 1.0
    assert 0.0 <= report.recall <= 1.0
    assert 0.0 <= report.f1_score <= 1.0

    # Precision@k metrics
    assert "p@10" in report.precision_at_k
    assert "p@20" in report.precision_at_k
    assert "p@50" in report.precision_at_k

    # Recall by fraud type
    for ftype in ["speeding", "gps_teleport", "straightlining", "duplicate", "peer_deviation"]:
        assert ftype in report.recall_by_fraud_type
        assert 0.0 <= report.recall_by_fraud_type[ftype] <= 1.0
