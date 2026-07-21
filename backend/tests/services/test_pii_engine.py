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
        # No HTTP calls should have been made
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
        """Analyzer returns 500 → fall back to original."""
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
            return_value=httpx.Response(200, json=[])
        )
        # Presidio finds nothing but returns the same text
        respx.post(ANONYMIZER_URL).mock(
            return_value=httpx.Response(200, json={"text": presidio_output})
        )
        # Analyzer returns entities so anonymizer is called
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


def test_clean_analyzer_results_preserves_non_pii():
    from app.services.anonymization.pii_engine import clean_analyzer_results
    results = [{"entity_type": "PERSON", "start": 0, "end": 6, "score": 0.9}]
    cleaned = clean_analyzer_results(results, "Weekly")
    assert len(cleaned) == 0


