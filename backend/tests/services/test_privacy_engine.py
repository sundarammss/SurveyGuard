"""Schema-driven privacy coverage with deterministic synthetic inputs."""
from types import SimpleNamespace

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.config import get_settings
from app.services.anonymization.engine import enforce, transform, validate_rows
from app.services.anonymization.policy import Geographic, PrivacyPolicy
from app.services.anonymization.profiling import profile_columns
from app.services.anonymization.survey_policy import survey_coordinates, survey_paradata


def test_educational_dataset_uses_hierarchy_and_date_levels():
    rows = [
        {"student_id": f"S{i}", "district": district, "enrollment": day, "score": score}
        for i, (district, day, score) in enumerate([
            ("A", "2026-01-05", 71), ("A", "2026-02-05", 71),
            ("B", "2026-01-03", 82), ("B", "2026-02-03", 83),
        ])
    ]
    policy = PrivacyPolicy(
        identifiers=["student_id"], identifier_actions={"student_id": "mask"},
        quasi_identifiers=["district", "enrollment"], sensitive_attributes=["score"], k=2, l=2,
        generalization={
            "district": {"method": "hierarchy", "mapping": {"A": "A", "B": "B"}},
            "enrollment": {"method": "date", "unit": "month"},
        },
        coarser_generalization={
            "district": [{"method": "hierarchy", "mapping": {"A": "Region", "B": "Region"}}],
            "enrollment": [{"method": "date", "unit": "year"}],
        },
    )
    retained, report = enforce(rows, list(rows[0]), policy)
    assert report["valid"] and report["after"]["minimum_l_diversity"] == 3
    assert report["before"]["k_violating_classes"] == 4
    assert report["generalization_levels"] == {"district": 2, "enrollment": 2}
    assert report["normalized_information_loss"] == {"district": 1, "enrollment": 1}
    assert {row["student_id"] for _, row in retained} == {"<MASKED>"}
    assert {row["enrollment"] for _, row in retained} == {"2026"}


@pytest.mark.parametrize(("budget", "expected"), [(0.20, True), (0.19, False)])
def test_financial_dataset_suppression_budget_and_final_validation(budget, expected):
    rows = [
        {"postal": postal, "payment": payment, "balance": balance}
        for postal, payment, balance in [
            ("00120", "cash", 1), ("00129", "card", 2),
            (None, "cash", 1), ("", "card", 2), ("01100", "cash", 1),
        ]
    ]
    policy = PrivacyPolicy(
        quasi_identifiers=["postal"], sensitive_attributes=["payment", "balance"], k=2, l=2,
        generalization={"postal": {"method": "prefix", "length": 3}},
        suppression={"enabled": True, "max_suppression_ratio": budget},
    )
    retained, report = enforce(rows, list(rows[0]), policy)
    assert report["valid"] is expected
    assert report["required_suppression_count"] == 1
    assert report["suppression_budget_respected"] is expected
    if expected:
        assert len(retained) == 4
        assert report["suppression_reasons"] == {"k_anonymity": 1, "l_diversity": 1}
        assert report["after"]["minimum_sensitive_diversity"] == {"payment": 2, "balance": 2}
        assert {row["postal"] for _, row in retained} == {"001***", None}
    else:
        assert retained == []
        assert report["failure_code"] == "suppression_budget_exceeded"


def test_duplicate_rows_satisfy_k_but_not_distinct_l():
    row = {"age": 20, "income": 150}
    rows = [row, dict(row)]
    policy = PrivacyPolicy(quasi_identifiers=["age"], sensitive_attributes=["income"], k=2, l=2)
    retained, report = enforce(rows, list(row), policy)
    assert not retained
    assert report["after"]["k_satisfied"]
    assert not report["after"]["l_satisfied"]
    assert report["after"]["l_violating_classes"] == 1
    assert report["failure_code"] == "insufficient_sensitive_diversity"


def test_no_group_meets_k_and_null_does_not_collide_with_literal():
    rows = [{"region": value} for value in (None, "None", "unique")]
    _, report = enforce(rows, ["region"], PrivacyPolicy(quasi_identifiers=["region"], k=2))
    assert report["after"]["violating_classes"] == 3
    assert report["failure_code"] == "no_releasable_rows"


def test_equivalence_key_has_no_field_delimiter_collisions():
    rows = [{"a": "a|b", "b": "c"}, {"a": "a", "b": "b|c"}]
    report, _ = validate_rows(rows, ["a", "b"], [], 2, None)
    assert report["violating_classes"] == 2


@pytest.mark.parametrize("policy", [
    {"quasi_identifiers": []}, {"l": 2}, {"k": 1}, {"l": 1},
    {"identifiers": ["age"]}, {"identifier_actions": {"age": "mask"}},
    {"suppression": {"enabled": True, "max_suppression_ratio": 1}},
    {"suppression": {"enabled": False, "max_suppression_ratio": 0.1}},
    {"generalization": {"age": {"method": "bucket", "interval": 0}}},
])
def test_invalid_policies(policy):
    with pytest.raises(ValidationError):
        PrivacyPolicy.model_validate({"quasi_identifiers": ["age"], "k": 2, **policy})


def test_empty_dataset_and_incompatible_transformations():
    policy = PrivacyPolicy(quasi_identifiers=["age"], k=2, generalization={"age": {"method": "bucket", "interval": 10}})
    with pytest.raises(ValueError, match="record count"):
        enforce([], ["age"], policy)
    with pytest.raises(ValueError, match="incompatible"):
        enforce([{"age": "child"}, {"age": 24}], ["age"], policy)


def test_a_progressive_level_cannot_split_an_observed_group():
    policy = PrivacyPolicy(
        quasi_identifiers=["age"], k=2, generalization={"age": {"method": "bucket", "interval": 10}},
        coarser_generalization={"age": [{"method": "bucket", "interval": 15}]},
    )
    with pytest.raises(ValueError, match="splits a group"):
        enforce([{"age": 11}, {"age": 16}], ["age"], policy)


@pytest.mark.parametrize("status", [200, 503])
@respx.mock
def test_presidio_failure_and_per_batch_cache(status):
    url = get_settings().PRESIDIO_ANALYZER_URL
    route = respx.post(f"{url}/analyze").mock(return_value=httpx.Response(status, json=[]))
    rows = [{"age": 20, "notes": "A repeated narrative."}] * 3
    policy = PrivacyPolicy(quasi_identifiers=["age"], redact_text=["notes"], k=2)
    output, report = enforce(rows, list(rows[0]), policy)
    assert route.call_count == 1
    assert report["redaction_failure_count"] == (3 if status == 503 else 0)
    assert report["valid"] is (status == 200)
    assert bool(output) is (status == 200)


def test_profile_does_not_echo_pattern_matches_and_handles_mixed_values():
    rows = [
        {"sample": f"record-{i}", "code": "ABCDE1234F", "mixed": i if i < 2 else "unknown"}
        for i in range(3)
    ]
    columns = {profile["column_name"]: profile for profile in profile_columns(list(rows[0]), rows)}
    assert columns["sample"]["cardinality_ratio"] == 1
    assert columns["sample"]["suggested_role"] == "quasi_identifier"
    assert columns["code"]["identifier_patterns"] == ["pan"]
    assert columns["code"]["suggested_role"] == "direct_identifier"
    assert columns["code"]["numerical_range"] is None
    assert "ABCDE1234F" not in str(columns)
    assert columns["mixed"]["data_type"] == "mixed"


def test_survey_preset_preserves_coordinate_floor_and_duration_output():
    row = SimpleNamespace(gps_lat=-12.56, gps_lng=13.082, duration_seconds=423, submitted_at="2026-12-02")
    assert survey_paradata(row) == {
        "gps_lat_gen": -12.6, "gps_lng_gen": 13.0, "duration_bucket": "5-10 min", "date": "2026-12-02",
    }
    assert survey_coordinates(-12.6, 13.0, 1) == (-13.0, 13.0)
    assert survey_coordinates(None, 13.0) == (None, None)
    assert transform(-0.001, Geographic(method="geographic", precision=1)) == -0.1


def test_json_numeric_representations_do_not_inflate_sensitive_diversity():
    validation, _ = validate_rows(
        [{"age": 20, "code": 1}, {"age": 20.0, "code": 1.0}], ["age"], ["code"], 2, 2,
    )
    assert validation["k_satisfied"]
    assert not validation["l_satisfied"]
    assert validation["minimum_sensitive_diversity"] == {"code": 1}
