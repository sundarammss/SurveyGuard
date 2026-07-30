"""
pii_engine.py — Presidio HTTP client + India-specific regex post-processing.

Design:
- redact_free_text() calls the Presidio analyzer then anonymizer containers
  via HTTP.  On any network error, timeout, malformed response, or non-200
  response it fails closed — it never returns the original free text.
- apply_pattern_redactions() is a pure regex pass applied *after* the Presidio
  call, to catch common and India-specific identifiers that a recognizer can
  miss.
- clean_analyzer_results() is a pure function: it filters false positives and
  resolves overlapping entity spans before passing results to the anonymizer.
- Both functions are independently unit-testable.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex patterns used as a defense-in-depth pass.  These intentionally cover
# only unambiguous identifiers; person names and addresses still require
# Presidio's NLP recognizers.
# ---------------------------------------------------------------------------
_PAN_PATTERN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b")
# Aadhaar: exactly 12 digits, possibly grouped as XXXX XXXX XXXX or XXXX-XXXX-XXXX
# Use (?<!\d) / (?!\d) to avoid matching longer digit runs (e.g., phone numbers)
_AADHAAR_PATTERN = re.compile(
    r"(?<!\d)\d{4}[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)"
)
# Indian phone: optional +91 / 0 prefix, then 10 digits starting with 6-9
# Applied BEFORE Aadhaar so +91XXXXXXXXXX isn't swallowed by the 12-digit Aadhaar pattern
_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+91[\s\-]?|0)?[6-9]\d{9}(?!\d)"
)
_EMAIL_PATTERN = re.compile(
    r"(?<![\\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,63}(?![\\w.-])",
    re.IGNORECASE,
)
# 13–19 digits with optional spaces or hyphens.  A Luhn check keeps ordinary
# long numeric IDs from being needlessly removed.
_CARD_CANDIDATE_PATTERN = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_IPV4_PATTERN = re.compile(
    r"(?<![\w.])(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\w.])"
)
# Passport: Starts with a letter (except Q), followed by 7 digits
_PASSPORT_PATTERN = re.compile(r"\b[A-PR-WYZ][0-9]{7}\b", re.IGNORECASE)
# Driver License: State code (2 letters), RTO code (2 digits), Year (4 digits), Number (6-8 digits) with optional hyphens/spaces
_DRIVER_LICENSE_PATTERN = re.compile(
    r"\b[A-Z]{2}\d{2}[-\s]?(?:\d{4}[-\s]?\d{6,8}|\d{11})\b", re.IGNORECASE
)
# Date of Birth / General Date: YYYY-MM-DD, DD-MM-YYYY, etc.
_DOB_PATTERN = re.compile(
    r"\b(?:\d{4}[-\/]\d{2}[-\/]\d{2}|\d{2}[-\/]\d{2}[-\/]\d{4})\b"
)
_URL_PATTERN = re.compile(
    r"\bhttps?://[A-Za-z0-9.-]+\.[A-Za-z]{2,63}(?:/[^\s]*)?\b", re.IGNORECASE
)
_EMPLOYEE_ID_PATTERN = re.compile(r"\bEMP-[0-9]+\b")
_ADDRESS_PATTERN = re.compile(
    r"\b\d{1,4}\s+[A-Za-z0-9\s.-]+?(?:Terrace|Road|Street|Avenue|Lane|Drive|Blvd|St|Rd|Ave|Ln|Dr|Way|Court|Ct|Circle|Cir)(?:,\s*[A-Za-z\s.-]+)?(?:,\s*[A-Z]{2})?(?:\s*\d{5,6})?\b",
    re.IGNORECASE
)
_DATE_TEXT_PATTERN = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}\b",
    re.IGNORECASE
)

# Common survey answer values that should never be treated as PII
_NON_PII_VALUES: frozenset[str] = frozenset({
    "weekly", "yes", "no", "very satisfied", "satisfied", "neutral",
    "unsatisfied", "very unsatisfied", "ease of use", "monthly",
    "daily", "yearly", "agree", "strongly agree", "disagree",
    "strongly disagree", "na", "n/a", "none",
})


def _is_luhn_valid(value: str) -> bool:
    """Return whether a card-number candidate passes the Luhn checksum."""
    digits = [int(char) for char in re.sub(r"[ -]", "", value)]
    checksum = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _redact_card_candidate(match: re.Match[str]) -> str:
    return "<CREDIT_CARD>" if _is_luhn_valid(match.group()) else match.group()


def apply_pattern_redactions(text: str) -> str:
    """Apply deterministic redactions for identifiers recognizers may miss.

    Applied *after* Presidio output so we don't duplicate effort on patterns
    Presidio already handles (PERSON, EMAIL, PHONE from its generic English
    recognizer).

    Redactions include email addresses, payment cards, IPv4 addresses, PAN,
    Aadhaar, Indian phone numbers, Passport, Driver License, and DOB.

    Args:
        text: Input string (may be Presidio's output or raw text).

    Returns:
        Text with matched patterns replaced.
    """
    text = _URL_PATTERN.sub("<URL>", text)
    text = _EMAIL_PATTERN.sub("<EMAIL_ADDRESS>", text)
    text = _CARD_CANDIDATE_PATTERN.sub(_redact_card_candidate, text)
    text = _IPV4_PATTERN.sub("<IP_ADDRESS>", text)
    text = _PAN_PATTERN.sub("<PAN>", text)
    # Apply phone BEFORE Aadhaar: +91XXXXXXXXXX is 13 chars — Aadhaar (12 digits)
    # would otherwise swallow the digit portion after redacting +91.
    text = _PHONE_PATTERN.sub("<PHONE_NUMBER>", text)
    text = _AADHAAR_PATTERN.sub("<AADHAAR>", text)
    text = _PASSPORT_PATTERN.sub("<PASSPORT>", text)
    text = _DRIVER_LICENSE_PATTERN.sub("<DRIVER_LICENSE>", text)
    text = _DOB_PATTERN.sub("<DATE_TIME>", text)
    text = _EMPLOYEE_ID_PATTERN.sub("<EMPLOYEE_ID>", text)
    text = _ADDRESS_PATTERN.sub("<ADDRESS>", text)
    text = _DATE_TEXT_PATTERN.sub("<DATE_TIME>", text)
    return text


# Backwards-compatible import name for callers outside this repository.
apply_india_specific_redactions = apply_pattern_redactions


def clean_analyzer_results(results: list[dict], text: str) -> list[dict]:
    """Filter false positives and resolve overlapping entity spans.

    This is a module-level pure function (no Presidio HTTP calls) so it is
    independently unit-testable.

    Steps:
    1. Filter out known-non-PII values and low-confidence detections.
    2. Re-classify spans that look like addresses/locations as LOCATION
       rather than PERSON.
    3. Resolve overlaps: keep the longer span; prefer EMAIL_ADDRESS over URL
       when they share characters.

    Args:
        results: Raw list of entity dicts from the Presidio Analyzer.
        text: The original input text (used to extract the matched substring).

    Returns:
        Cleaned list of entity dicts with no overlaps.
    """
    filtered = []
    for entity in results:
        start = entity.get("start", 0)
        end = entity.get("end", 0)
        val = text[start:end].strip()
        val_lower = val.lower()
        entity_type = entity.get("entity_type")
        score = entity.get("score", 1.0)

        # Skip if the matched value is a known non-PII survey answer word.
        if val_lower in _NON_PII_VALUES:
            continue

        if entity_type == "PERSON":
            # Reduce false positives on low confidence
            if score < 0.6:
                continue
            # Street suffixes → reclassify as LOCATION
            address_suffixes = (
                "lane", "road", "street", "avenue", "drive", "blvd",
                "st", "rd", "ave", "ln", "way", "court", "ct", "circle", "cir",
            )
            if any(val_lower.endswith(" " + suffix) for suffix in address_suffixes):
                entity = {**entity, "entity_type": "LOCATION"}
                filtered.append(entity)
                continue
            # "MA 02108" pattern → LOCATION
            if re.match(r"^[A-Z]{2}\s+\d{5,6}$", val):
                entity = {**entity, "entity_type": "LOCATION"}
                filtered.append(entity)
                continue

        if entity_type == "US_DRIVER_LICENSE":
            # P1234567 is a passport number — avoid misclassifying
            if re.match(r"^[A-PR-WYZ]\d{7}$", val, re.IGNORECASE):
                entity = {**entity, "entity_type": "PASSPORT", "score": 0.9}
                filtered.append(entity)
                continue

        filtered.append(entity)

    # Resolve overlaps: sort by start ascending, then end descending (longer spans first)
    sorted_results = sorted(filtered, key=lambda x: (x.get("start", 0), -x.get("end", 0)))
    keep: list[dict] = []
    for current in sorted_results:
        overlap = False
        for i, accepted in enumerate(keep):
            # Overlap condition: max(s1, s2) < min(e1, e2)
            if (
                max(current.get("start", 0), accepted.get("start", 0))
                < min(current.get("end", 0), accepted.get("end", 0))
            ):
                overlap = True
                # Prefer EMAIL_ADDRESS over URL when overlapping
                if (
                    current.get("entity_type") == "EMAIL_ADDRESS"
                    and accepted.get("entity_type") == "URL"
                ):
                    keep[i] = current
                break
        if not overlap:
            keep.append(current)

    return keep


def _fail_closed_text() -> str:
    """Return a non-sensitive replacement when Presidio cannot be trusted.

    Partial regex redaction cannot safely preserve free text because names and
    addresses are contextual PII.  Releasing the original value in that case
    defeats the purpose of the anonymization pipeline.
    """
    return "<REDACTION_UNAVAILABLE>"


def redact_free_text(
    text: str,
    _cache: dict[str, tuple[str, bool]] | None = None,
) -> tuple[str, bool]:
    """Redact PII from free-text using Presidio containers called over HTTP.

    Flow:
    1. POST text to Presidio Analyzer → list of entity locations.
    2. Clean and de-overlap analyzer results.
    3. POST text + locations to Presidio Anonymizer → redacted text.
    4. Apply India-specific regex post-processing.

    Failure policy:
    - Any httpx.ConnectError: retry once, then fall back.
    - Any other network error, timeout, or non-200 status: fall back immediately.
    - Fall back = return (<REDACTION_UNAVAILABLE>, redaction_failed=True).
    - This function NEVER raises — callers do not need try/except.

    Args:
        text: Raw free-text answer value.
        _cache: Optional dict for intra-batch deduplication. When provided,
            already-seen text values are returned from cache without HTTP calls.
            The caller is responsible for creating and passing the cache dict.

    Returns:
        Tuple of (redacted_text, redaction_failed).
        redaction_failed=True means Presidio was unavailable and the original
        value was withheld rather than released.
    """
    if not text or not text.strip():
        return (text, False)

    # Serve from caller-provided cache (intra-batch deduplication)
    if _cache is not None and text in _cache:
        return _cache[text]

    # Preserve common non-PII survey values — no Presidio call needed
    clean_text = text.strip().lower()
    if clean_text in _NON_PII_VALUES:
        result = (text, False)
        if _cache is not None:
            _cache[text] = result
        return result

    settings = get_settings()
    analyzer_url = f"{settings.PRESIDIO_ANALYZER_URL}/analyze"
    anonymizer_url = f"{settings.PRESIDIO_ANONYMIZER_URL}/anonymize"

    analyzer_payload = {
        "text": text,
        "language": "en",
        "score_threshold": 0.5,
    }

    def _call_analyzer() -> list[dict] | None:
        """Return analyzer results or None on failure."""
        try:
            resp = httpx.post(analyzer_url, json=analyzer_payload, timeout=8.0)
            if resp.status_code != 200:
                logger.warning(
                    "Presidio analyzer returned %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
                return None
            return resp.json()
        except httpx.ConnectError:
            # One retry on connection failure only
            try:
                resp = httpx.post(analyzer_url, json=analyzer_payload, timeout=8.0)
                if resp.status_code != 200:
                    logger.warning(
                        "Presidio analyzer retry returned %s", resp.status_code
                    )
                    return None
                return resp.json()
            except Exception as exc:
                logger.warning("Presidio analyzer connect retry failed: %s", exc)
                return None
        except Exception as exc:
            logger.warning("Presidio analyzer error: %s", exc)
            return None

    analyzer_results = _call_analyzer()
    if analyzer_results is None or not isinstance(analyzer_results, list):
        result = (_fail_closed_text(), True)
        if _cache is not None:
            _cache[text] = result
        return result

    # Clean and resolve overlaps, false positives
    analyzer_results = clean_analyzer_results(analyzer_results, text)

    # If no entities detected, still run India-specific regex pass
    if not analyzer_results:
        result = (apply_pattern_redactions(text), False)
        if _cache is not None:
            _cache[text] = result
        return result

    anonymizer_payload: dict[str, Any] = {
        "text": text,
        "analyzer_results": analyzer_results,
        "operators": {
            "EMPLOYEE_ID": {"type": "replace", "value": "<EMPLOYEE_ID>"},
            "PASSPORT": {"type": "replace", "value": "<PASSPORT>"},
        },
    }

    try:
        resp = httpx.post(anonymizer_url, json=anonymizer_payload, timeout=8.0)
        if resp.status_code != 200:
            logger.warning(
                "Presidio anonymizer returned %s: %s",
                resp.status_code,
                resp.text[:200],
            )
            result = (_fail_closed_text(), True)
            if _cache is not None:
                _cache[text] = result
            return result
        redacted = resp.json().get("text", text)
    except Exception as exc:
        logger.warning("Presidio anonymizer error: %s", exc)
        result = (_fail_closed_text(), True)
        if _cache is not None:
            _cache[text] = result
        return result

    if not isinstance(redacted, str):
        logger.warning("Presidio anonymizer returned a non-string text value")
        result = (_fail_closed_text(), True)
        if _cache is not None:
            _cache[text] = result
        return result

    # Apply India-specific regex on top of Presidio's output
    redacted = apply_pattern_redactions(redacted)
    result = (redacted, False)
    if _cache is not None:
        _cache[text] = result
    return result


def register_custom_presidio_recognizers() -> None:
    """Register custom Presidio recognizers at application startup.

    Called once in main.py lifespan, not per-request.  Failure is non-fatal:
    the India-specific regex pass in apply_pattern_redactions() still catches
    these patterns even if Presidio doesn't recognise them natively.
    """
    settings = get_settings()
    recognizers = [
        {
            "name": "EmployeeIdRecognizer",
            "supported_language": "en",
            "patterns": [
                {"name": "employee_id_pattern", "regex": "EMP-[0-9]+", "score": 0.85}
            ],
            "supported_entity": "EMPLOYEE_ID",
        },
        {
            "name": "PassportRecognizer",
            "supported_language": "en",
            "patterns": [
                {"name": "passport_pattern", "regex": "[A-PR-WYZ][0-9]{7}", "score": 0.85}
            ],
            "supported_entity": "PASSPORT",
        },
    ]
    for rec in recognizers:
        try:
            httpx.post(
                f"{settings.PRESIDIO_ANALYZER_URL}/recognizers",
                json=rec,
                timeout=3.0,
            )
            logger.info("Registered Presidio recognizer: %s", rec["name"])
        except Exception as exc:
            logger.warning(
                "Could not register Presidio recognizer %s (will rely on regex fallback): %s",
                rec["name"],
                exc,
            )


def anonymize_column_value(
    col_name: str,
    val: Any,
    _cache: dict[str, tuple[Any, bool]] | None = None,
) -> tuple[Any, bool]:
    """Anonymize a structured column value based on column name context.

    Deterministic rules handle well-known column types (email, phone, Aadhaar,
    PAN, etc.) before falling back to Presidio.  The optional `_cache` dict
    provides intra-batch deduplication so identical values in the same column
    trigger only one Presidio call.

    Args:
        col_name: Column header name.
        val: Raw cell value.
        _cache: Optional dict keyed by raw value string for deduplication.

    Returns:
        Tuple of (anonymized_value, redaction_failed).
    """
    if val is None or str(val).strip() == "":
        return val, False

    val_str = str(val).strip()
    col_lower = col_name.lower().replace(" ", "").replace("_", "").replace("-", "")

    # Build a cache key that incorporates the column name so different columns
    # with the same value get independently anonymized (e.g. "Jane" in "Name"
    # vs "Jane" in "City" should be treated differently).
    cache_key = f"{col_lower}::{val_str}"

    if _cache is not None and cache_key in _cache:
        return _cache[cache_key]

    def _store(result: tuple[Any, bool]) -> tuple[Any, bool]:
        if _cache is not None:
            _cache[cache_key] = result
        return result

    # For Date of Birth / DOB: extract year only
    if "dob" in col_lower or "dateofbirth" in col_lower or "birth" in col_lower:
        match = re.search(r"\b\d{4}\b", val_str)
        if match:
            return _store((match.group(), False))
        try:
            from dateutil import parser as dateutil_parser
            parsed = dateutil_parser.parse(val_str)
            return _store((str(parsed.year), False))
        except Exception:
            return _store(("<DATE_TIME>", False))

    if "employeeid" in col_lower or "empid" in col_lower:
        return _store(("<EMPLOYEE_ID>", False))

    if "aadhaar" in col_lower or "aadhar" in col_lower:
        return _store(("<AADHAAR>", False))

    if "pan" in col_lower and "company" not in col_lower:
        return _store(("<PAN>", False))

    if "passport" in col_lower:
        return _store(("<PASSPORT>", False))

    if any(k in col_lower for k in ("driver", "drivinglicense", "driverlicense", "dl")):
        return _store(("<DRIVER_LICENSE>", False))

    if "name" in col_lower:
        redacted, failed = redact_free_text(val_str, _cache=None)
        if not failed:
            # Normalize: if Presidio produced any placeholder, use it as-is;
            # otherwise fall back to generic <PERSON> tag.
            if "<" in redacted and ">" in redacted:
                return _store((redacted, False))
        return _store(("<PERSON>", False))

    if "email" in col_lower:
        redacted, failed = redact_free_text(val_str, _cache=None)
        if not failed and "<" in redacted and ">" in redacted:
            return _store((redacted, False))
        return _store(("<EMAIL_ADDRESS>", False))

    if any(k in col_lower for k in ("phone", "mobile", "contact", "tele")):
        redacted, failed = redact_free_text(val_str, _cache=None)
        if not failed and "<" in redacted and ">" in redacted:
            return _store((redacted, False))
        return _store(("<PHONE_NUMBER>", False))

    if any(k in col_lower for k in ("address", "location", "street")):
        # If it looks like a street address with a leading number, handle directly
        if re.search(r"\b\d{1,4}\s+", val_str):
            return _store(("<ADDRESS>", False))
        redacted, failed = redact_free_text(val_str, _cache=None)
        if not failed and "<" in redacted and ">" in redacted:
            return _store((redacted, False))
        return _store(("<LOCATION>", False))

    # Generic free-text fallback — go through Presidio
    return _store(redact_free_text(val_str, _cache=_cache))
