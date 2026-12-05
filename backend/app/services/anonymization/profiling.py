"""Local profiling and advisory classification for tabular cells."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
import re

from app.services.anonymization.pii_engine import identifier_patterns


def missing(value):
    return value is None or isinstance(value, str) and not value.strip()


def number(value):
    if isinstance(value, bool):
        return None
    try:
        parsed = Decimal(str(value))
        # Bound exponent and magnitude before interval arithmetic.
        if parsed.is_finite() and abs(parsed.adjusted()) <= 100:
            return parsed
    except InvalidOperation:
        pass
    return None


def iso_date(value):
    if not isinstance(value, str) or not re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[ T])", value):
        return None
    try:
        return datetime.fromisoformat(value).date() if len(value) > 10 else date.fromisoformat(value)
    except ValueError:
        return None


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def profile_columns(columns, rows):
    profiles = []
    for column in columns:
        values = [row.get(column) for row in rows if not missing(row.get(column))]
        distinct = len({canonical_json(value) for value in values})
        ratio = distinct / len(values) if values else 0
        words = set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", column).lower()))
        numbers = [number(value) for value in values]
        numeric = bool(values) and all(value is not None for value in numbers)
        geo = (words & {"lat", "latitude", "gps", "lon", "lng", "longitude"}) and numeric
        dates = bool(values) and all(iso_date(value) is not None for value in values)
        postal = bool(words & {"pin", "pincode", "postal", "postcode", "zip", "zipcode"})
        long_text = any(isinstance(value, str) and len(value) > 48 for value in values)
        if not values:
            kind = "empty"
        elif geo:
            kind = "geographic"
        elif dates:
            kind = "datetime"
        elif postal and all(str(value).isdigit() for value in values):
            kind = "categorical"
        elif numeric:
            kind = "numerical"
        elif any(value is not None for value in numbers) or any(iso_date(value) for value in values):
            kind = "mixed"
        else:
            kind = "textual" if long_text else "categorical"

        patterns = set()
        for value in values:
            patterns.update(identifier_patterns(str(value).strip()))
        sensitive = bool(words & {
            "diagnosis", "income", "salary", "medical", "disease", "grade", "score", "gpa",
            "treatment", "balance", "debt", "disability", "religion", "ethnicity",
        })
        named_identifier = bool(words & {
            "name", "email", "phone", "mobile", "aadhaar", "aadhar", "pan", "passport",
            "ssn", "identifier", "id", "mrn", "address", "iban", "ssnid",
        })
        named_quasi = postal or bool(words & {
            "age", "gender", "sex", "birth", "dob", "occupation", "city", "district",
            "region", "location", "duration", "date", "state", "county",
        })
        if named_identifier or patterns:
            role = "direct_identifier"
        elif sensitive:
            role = "sensitive"
        elif named_quasi or kind in {"datetime", "geographic"}:
            role = "quasi_identifier"
        elif long_text or words & {"notes", "comment", "comments", "feedback", "description", "text"}:
            role = "free_text"
        elif len(values) >= 3 and ratio >= 0.9:
            role = "quasi_identifier"
        else:
            role = "non_sensitive"

        methods = {
            "numerical": ["bucket", "prefix"] if not postal else ["prefix"],
            "geographic": ["geographic", "bucket"],
            "categorical": ["prefix", "hierarchy"],
            "datetime": ["date"],
            "textual": ["prefix", "hierarchy"],
            "mixed": ["prefix", "hierarchy"],
        }.get(kind, [])
        if kind == "numerical" and words & {"duration", "seconds"} and min(numbers) >= 0:
            methods.insert(0, "duration")
        if kind == "numerical" and "age" in words and all(
            value >= 0 and value == value.to_integral_value() for value in numbers
        ):
            methods.insert(0, "age")
        if role == "direct_identifier":
            suggestions = ["remove", "mask"]
        elif role == "free_text":
            suggestions = ["redact"]
        else:
            suggestions = methods if role == "quasi_identifier" else []

        safe_range = kind == "numerical" and distinct > 1 and not (
            named_identifier or patterns or sensitive or postal or ratio >= 0.9
        )
        profiles.append({
            "column_name": column,
            "data_type": kind,
            "missing_count": len(rows) - len(values),
            "distinct_count": distinct,
            "cardinality_ratio": ratio,
            "identifier_patterns": sorted(patterns),
            "potential_sensitive": sensitive,
            "numerical_range": {"min": float(min(numbers)), "max": float(max(numbers))} if safe_range else None,
            "suggested_role": role,
            "suggested_transformations": suggestions,
            "generalization_options": methods,
        })
    return profiles
