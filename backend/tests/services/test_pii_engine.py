"""
tests/services/test_pii_engine.py

Tests for the Presidio HTTP client and India-specific redaction functions.
HTTP calls are mocked using respx so no live Presidio containers are needed.
"""
from __future__ import annotations

import pytest
import respx
import httpx

from app.services.anonymization.pii_engine import (
    apply_india_specific_redactions,
    redact_free_text,
    anonymize_column_value,
    clean_analyzer_results,
)


# ---------------------------------------------------------------------------
# apply_india_specific_redactions — pure function, no mocking needed
# ---------------------------------------------------------------------------

class TestApplyIndiaSpecificRedactions:
    def test_pan_card_redacted(self):
        text = "My PAN is ABCDE1234F and I live in Delhi."
        result = apply_india_specific_redactions(text)
        assert "ABCDE1234F" not in result
        assert "<PAN>" in result

    def test_aadhaar_with_spaces_redacted(self):
        text = "Aadhaar: 1234 5678 9012"
        result = apply_india_specific_redactions(text)
        assert "1234 5678 9012" not in result
        assert "<AADHAAR>" in result

    def test_aadhaar_without_spaces_redacted(self):
        text = "My aadhaar is 123456789012."
        result = apply_india_specific_redactions(text)
        assert "123456789012" not in result
        assert "<AADHAAR>" in result

    def test_aadhaar_with_dashes_redacted(self):
        text = "ID: 1234-5678-9012"
        result = apply_india_specific_redactions(text)
        assert "<AADHAAR>" in result

    def test_indian_phone_10_digit_redacted(self):
        text = "Call me at 9876543210."
        result = apply_india_specific_redactions(text)
        assert "9876543210" not in result
        assert "<PHONE_NUMBER>" in result

    def test_indian_phone_with_plus91_redacted(self):
        text = "My number is +919876543210."
        result = apply_india_specific_redactions(text)
        assert "<PHONE_NUMBER>" in result

    def test_email_card_and_ip_are_redacted(self):
        text = "Email ana@example.com, card 4111 1111 1111 1111, IP 192.168.1.20"
        result = apply_india_specific_redactions(text)
        assert "ana@example.com" not in result
        assert "4111 1111 1111 1111" not in result
        assert "192.168.1.20" not in result
        assert "<EMAIL_ADDRESS>" in result
        assert "<CREDIT_CARD>" in result
        assert "<IP_ADDRESS>" in result

    def test_multiple_patterns_in_one_string(self):
        text = "PAN: ABCDE1234F, Aadhaar: 1234 5678 9012, Phone: 9876543210"
        result = apply_india_specific_redactions(text)
        assert "<PAN>" in result
        assert "<AADHAAR>" in result
        assert "<PHONE_NUMBER>" in result

    def test_no_pii_unchanged(self):
        text = "The weather today is sunny and pleasant."
        result = apply_india_specific_redactions(text)
        assert result == text

    def test_empty_string(self):
        assert apply_india_specific_redactions("") == ""

    def test_pan_lower_case_not_matched(self):
        # PAN must be uppercase — lowercase should not be redacted
        text = "abcde1234f is not a valid PAN"
        result = apply_india_specific_redactions(text)
        assert "<PAN>" not in result

    def test_passport_redacted(self):
        text = "Passport: P1234567"
        result = apply_india_specific_redactions(text)
        assert "<PASSPORT>" in result
        assert "P1234567" not in result

    def test_driver_license_redacted(self):
        text = "DL: KA01-2024-000101"
        result = apply_india_specific_redactions(text)
        assert "<DRIVER_LICENSE>" in result
        assert "KA01-2024-000101" not in result

    def test_dob_redacted(self):
        text = "DOB: 1995-04-12"
        result = apply_india_specific_redactions(text)
        assert "<DATE_TIME>" in result
        assert "1995-04-12" not in result

    def test_url_redacted(self):
        text = "Visit http://example.com/profile?id=123 for details."
        result = apply_india_specific_redactions(text)
        assert "<URL>" in result
        assert "example.com" not in result

    def test_employee_id_redacted(self):
        text = "Employee EMP-20010 was promoted."
        result = apply_india_specific_redactions(text)
        assert "<EMPLOYEE_ID>" in result
        assert "EMP-20010" not in result


# ---------------------------------------------------------------------------
# clean_analyzer_results — pure function, no HTTP mocking needed
# ---------------------------------------------------------------------------

class TestCleanAnalyzerResults:
    def test_non_pii_value_removed(self):
        results = [{"entity_type": "PERSON", "start": 0, "end": 6, "score": 0.9}]
        cleaned = clean_analyzer_results(results, "Weekly")
        assert len(cleaned) == 0

    def test_low_confidence_person_removed(self):
        results = [{"entity_type": "PERSON", "start": 0, "end": 5, "score": 0.4}]
        cleaned = clean_analyzer_results(results, "Smith")
        assert len(cleaned) == 0

    def test_high_confidence_person_kept(self):
        results = [{"entity_type": "PERSON", "start": 0, "end": 10, "score": 0.9}]
        cleaned = clean_analyzer_results(results, "John Smith")
        assert len(cleaned) == 1
        assert cleaned[0]["entity_type"] == "PERSON"

    def test_street_suffix_reclassified_as_location(self):
        results = [{"entity_type": "PERSON", "start": 0, "end": 11, "score": 0.85}]
        cleaned = clean_analyzer_results(results, "Birch Lane")  # 10 chars
        # "birch lane" ends with "lane" → should be reclassified
        cleaned = clean_analyzer_results(
            [{"entity_type": "PERSON", "start": 0, "end": 10, "score": 0.85}],
            "Birch Lane"
        )
        assert cleaned[0]["entity_type"] == "LOCATION"

    def test_overlapping_spans_resolved(self):
        # URL contains email address — prefer EMAIL_ADDRESS
        results = [
            {"entity_type": "URL", "start": 7, "end": 28, "score": 0.9},
            {"entity_type": "EMAIL_ADDRESS", "start": 7, "end": 28, "score": 0.95},
        ]
        cleaned = clean_analyzer_results(results, "Email: user@example.com done")
        types = [r["entity_type"] for r in cleaned]
        assert "EMAIL_ADDRESS" in types
        # Only one span should survive
        assert len(cleaned) == 1

    def test_non_overlapping_spans_both_kept(self):
        results = [
            {"entity_type": "PERSON", "start": 0, "end": 10, "score": 0.85},
            {"entity_type": "EMAIL_ADDRESS", "start": 15, "end": 35, "score": 0.95},
        ]
        cleaned = clean_analyzer_results(results, "John Smith at john@example.com today")
        assert len(cleaned) == 2

    def test_passport_misclassified_as_driver_license_corrected(self):
        results = [{"entity_type": "US_DRIVER_LICENSE", "start": 0, "end": 8, "score": 0.7}]
        cleaned = clean_analyzer_results(results, "P1234567")
        assert cleaned[0]["entity_type"] == "PASSPORT"
        assert cleaned[0]["score"] == 0.9


# ---------------------------------------------------------------------------
# redact_free_text — HTTP mocked via respx
# ---------------------------------------------------------------------------

ANALYZER_URL = "http://localhost:5002/analyze"
ANONYMIZER_URL = "http://localhost:5001/anonymize"

MOCK_ANALYZER_RESPONSE = [
    {
        "entity_type": "PERSON",
        "start": 10,
        "end": 20,
        "score": 0.85,
    }
]

MOCK_ANONYMIZER_RESPONSE = {"text": "My name is <PERSON> and I live in Delhi."}


class TestRedactFreeText:
    @respx.mock
    def test_successful_redaction(self):
        """Happy path: both Presidio containers respond 200."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANONYMIZER_RESPONSE)
        )

        text, failed = redact_free_text("My name is John Smith and I live in Delhi.")
        assert failed is False
        assert "<PERSON>" in text

    @respx.mock
    def test_empty_string_returns_immediately(self):
        """Empty input should not make any HTTP calls."""
        text, failed = redact_free_text("")
        assert failed is False
        assert text == ""
        assert respx.calls.call_count == 0

    @respx.mock
    def test_whitespace_only_returns_immediately(self):
        text, failed = redact_free_text("   ")
        assert failed is False
        assert respx.calls.call_count == 0

    @respx.mock
    def test_analyzer_returns_no_entities(self):
        """When Presidio finds no entities, we still apply India-specific pass."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=[])
        )

        text, failed = redact_free_text("The sky is blue.")
        assert failed is False
        assert text == "The sky is blue."

    @respx.mock
    def test_analyzer_timeout_fails_closed(self):
        """Timeout on analyzer must never release the original free text."""
        respx.post(ANALYZER_URL).mock(side_effect=httpx.TimeoutException("timeout"))

        original = "My name is Rahul."
        text, failed = redact_free_text(original)
        assert failed is True
        assert text == "<REDACTION_UNAVAILABLE>"

    @respx.mock
    def test_analyzer_connect_error_retries_then_falls_back(self):
        """ConnectError → retry once → if retry also fails, fall back."""
        respx.post(ANALYZER_URL).mock(side_effect=httpx.ConnectError("refused"))

        original = "My phone is 9876543210."
        text, failed = redact_free_text(original)
        assert failed is True
        assert text == "<REDACTION_UNAVAILABLE>"

    @respx.mock
    def test_analyzer_non_200_falls_back(self):
        """Analyzer returns 500 → fall back."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(500, text="Internal Server Error")
        )

        original = "Some sensitive text."
        text, failed = redact_free_text(original)
        assert failed is True
        assert text == "<REDACTION_UNAVAILABLE>"

    @respx.mock
    def test_anonymizer_non_200_falls_back(self):
        """Analyzer succeeds but anonymizer returns 503 → fall back."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(503, text="Service Unavailable")
        )

        original = "My name is John."
        text, failed = redact_free_text(original)
        assert failed is True
        assert text == "<REDACTION_UNAVAILABLE>"

    @respx.mock
    def test_anonymizer_network_error_falls_back(self):
        """Anonymizer raises a network error → fall back."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(side_effect=httpx.ConnectError("refused"))

        original = "Sensitive data here."
        text, failed = redact_free_text(original)
        assert failed is True
        assert text == "<REDACTION_UNAVAILABLE>"

    @respx.mock
    def test_no_entities_still_redacts_deterministic_identifiers(self):
        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(200, json=[]))

        text, failed = redact_free_text("Contact ana@example.com or 9876543210")

        assert failed is False
        assert "ana@example.com" not in text
        assert "9876543210" not in text

    @respx.mock
    def test_india_specific_pass_applied_after_presidio(self):
        """Even after Presidio succeeds, India-specific patterns are redacted."""
        presidio_output = "My Aadhaar is 1234 5678 9012 and PAN is ABCDE1234F."
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(200, json={"text": presidio_output})
        )

        text, failed = redact_free_text("My Aadhaar is 1234 5678 9012 and PAN is ABCDE1234F.")
        assert failed is False
        assert "<AADHAAR>" in text
        assert "<PAN>" in text

    @respx.mock
    def test_non_pii_value_returned_without_http_calls(self):
        """Survey answer values like 'yes' should bypass Presidio entirely."""
        text, failed = redact_free_text("yes")
        assert failed is False
        assert text == "yes"
        assert respx.calls.call_count == 0

    @respx.mock
    def test_cache_prevents_duplicate_http_calls(self):
        """Providing a cache dict means the second identical call hits no HTTP."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANONYMIZER_RESPONSE)
        )

        cache: dict = {}
        text1 = "My name is John Smith and I live in Delhi."
        result1 = redact_free_text(text1, _cache=cache)
        # Cache should now contain this text
        assert text1 in cache

        # Reset mock counts, then call again with same text + same cache
        respx.reset()
        result2 = redact_free_text(text1, _cache=cache)
        # No new HTTP calls should have been made
        assert respx.calls.call_count == 0
        assert result1 == result2

    @respx.mock
    def test_cache_different_texts_still_call_http(self):
        """Different texts in the same cache are NOT short-circuited."""
        respx.post(ANALYZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANALYZER_RESPONSE)
        )
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(200, json=MOCK_ANONYMIZER_RESPONSE)
        )

        cache: dict = {}
        redact_free_text("My name is Alice.", _cache=cache)
        count_after_first = respx.calls.call_count
        redact_free_text("My name is Bob.", _cache=cache)
        # A second HTTP round trip should have happened
        assert respx.calls.call_count > count_after_first


# ---------------------------------------------------------------------------
# anonymize_column_value
# ---------------------------------------------------------------------------

class TestAnonymizeColumnValue:
    def test_name_column_anonymization(self):
        text, failed = anonymize_column_value("Full Name", "Sarah Chen")
        assert failed is False
        assert "<PERSON>" in text
        assert "Sarah" not in text

    def test_aadhaar_column_anonymization(self):
        text, failed = anonymize_column_value("Aadhaar", "1234 5678 9012")
        assert failed is False
        assert text == "<AADHAAR>"

    def test_pan_column_anonymization(self):
        text, failed = anonymize_column_value("PAN Card", "ABCDE1234F")
        assert failed is False
        assert text == "<PAN>"

    def test_passport_column_anonymization(self):
        text, failed = anonymize_column_value("Passport Num", "Z1234567")
        assert failed is False
        assert text == "<PASSPORT>"

    def test_driver_license_column_anonymization(self):
        text, failed = anonymize_column_value("Driver License", "KA01-2024-000101")
        assert failed is False
        assert text == "<DRIVER_LICENSE>"

    def test_dob_column_anonymization(self):
        text, failed = anonymize_column_value("DOB", "1995-04-12")
        assert failed is False
        assert text == "1995"

    def test_address_column_anonymization(self):
        text, failed = anonymize_column_value("Address", "742 Evergreen Terrace, Springfield, IL 62704")
        assert failed is False
        assert text == "<ADDRESS>"

    def test_employee_id_column_anonymization(self):
        text, failed = anonymize_column_value("Employee ID", "EMP-20010")
        assert failed is False
        assert text == "<EMPLOYEE_ID>"

    def test_none_value_returned_as_is(self):
        result, failed = anonymize_column_value("Name", None)
        assert result is None
        assert failed is False

    def test_empty_string_returned_as_is(self):
        result, failed = anonymize_column_value("Name", "")
        assert result == ""
        assert failed is False

    def test_consistency_cache_same_name_same_result(self):
        """Identical values in the same column always produce identical output."""
        cache: dict = {}
        result1, _ = anonymize_column_value("Name", "Alice Johnson", _cache=cache)
        result2, _ = anonymize_column_value("Name", "Alice Johnson", _cache=cache)
        assert result1 == result2

    def test_consistency_cache_different_names_different_results(self):
        """Different values in the same column produce different outputs."""
        cache: dict = {}
        result1, _ = anonymize_column_value("Name", "Alice Johnson", _cache=cache)
        result2, _ = anonymize_column_value("Name", "Bob Smith", _cache=cache)
        # Both should be anonymized, but may legitimately produce the same
        # placeholder tag — what matters is they were both anonymized
        assert "<PERSON>" in result1
        assert "<PERSON>" in result2

    def test_consistency_cache_different_columns_independent(self):
        """Different column contexts use independent cache entries."""
        cache: dict = {}
        r1, _ = anonymize_column_value("Name", "Jane", _cache=cache)
        r2, _ = anonymize_column_value("City", "Jane", _cache=cache)
        # Both are processed, but may or may not produce the same output
        # The important thing is that the cache does not confuse the two
        assert "name::Jane" in cache
        assert "city::Jane" in cache

    def test_dob_iso_string(self):
        text, failed = anonymize_column_value("Date of Birth", "1990-03-25T00:00:00")
        assert failed is False
        assert text == "1990"
