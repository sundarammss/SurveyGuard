"""Deterministic transformation, enforcement, and validation for tabular rows."""
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR, localcontext
from hashlib import sha256
import re
from time import perf_counter

from app.services.anonymization.pii_engine import redact_free_text
from app.services.anonymization.policy import DateLevel, Geographic, Hierarchy, Prefix, PrivacyPolicy
from app.services.anonymization.profiling import canonical_json, iso_date, missing, number


def _privacy_value(value):
    if missing(value):
        return None
    if isinstance(value, float) and value.is_integer():
        # JSON numbers have no integer/float type split. Compare their serialized values.
        return int(Decimal(str(value)))
    return value


def equivalence_key(row, columns):
    return canonical_json([_privacy_value(row.get(column)) for column in columns])


def stored_key(row, columns):
    return sha256(equivalence_key(row, columns).encode()).hexdigest()


_REDACTION_MARKER = re.compile(r"<[A-Z][A-Z0-9_]*>")


def diversity(rows, column):
    return len({
        canonical_json(_privacy_value(value)) for row in rows if not missing(value := row.get(column))
        and not (isinstance(value, str) and _REDACTION_MARKER.fullmatch(value.strip()))
    })


def validate_rows(rows, columns, sensitive, k, l):
    """Return aggregate validation and violating row indices, preserving source order."""
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[equivalence_key(row, columns)].append(index)

    k_violations = l_violations = violations = 0
    failed = {}
    minima = {}
    for indices in groups.values():
        group = [rows[index] for index in indices]
        bad_k = len(group) < k
        bad_l = False
        if l is not None:
            bad_l = not sensitive
        for column in sensitive:
            distinct = diversity(group, column)
            minima[column] = min(distinct, minima.get(column, distinct))
            bad_l |= l is not None and distinct < l
        k_violations += bad_k
        l_violations += bad_l
        if bad_k or bad_l:
            violations += 1
            reasons = [reason for reason, bad in (("k_anonymity", bad_k), ("l_diversity", bad_l)) if bad]
            failed.update(dict.fromkeys(indices, reasons))

    return {
        "k_satisfied": bool(rows) and not k_violations,
        "l_satisfied": None if l is None else bool(rows) and not l_violations,
        "minimum_class_size": min(map(len, groups.values()), default=0),
        "average_class_size": len(rows) / len(groups) if groups else 0,
        "minimum_sensitive_diversity": minima,
        "minimum_l_diversity": min(minima.values(), default=None),
        "k_violating_classes": k_violations,
        "l_violating_classes": l_violations,
        "violating_classes": violations,
        "violating_records": len(failed),
    }, failed


def transform(value, rule):
    if missing(value):
        return None
    if isinstance(rule, Prefix):
        return f"{str(value)[:rule.length]}***"
    if isinstance(rule, Hierarchy):
        return rule.mapping[str(value)]
    if isinstance(rule, DateLevel):
        parsed = iso_date(value)
        if parsed is None:
            raise ValueError
        return parsed.isoformat()[:{"year": 4, "month": 7, "day": 10}[rule.unit]]

    numeric = number(value)
    if numeric is None:
        raise ValueError
    with localcontext() as context:
        context.prec = 220
        if isinstance(rule, Geographic):
            if not -180 <= numeric <= 180:
                raise ValueError
            grid = numeric.quantize(Decimal(1).scaleb(-rule.precision), rounding=ROUND_FLOOR)
            return float(grid) if grid else 0.0
        if rule.method == "age" and (numeric < 0 or numeric != numeric.to_integral_value()):
            raise ValueError
        if rule.method == "duration" and numeric < 0:
            raise ValueError
        width = rule.interval * (60 if rule.method == "duration" else 1)
        lower = int((numeric / width).to_integral_value(rounding=ROUND_FLOOR)) * rule.interval
        upper = lower + rule.interval
        if rule.method == "age":
            return f"{lower}–{upper - 1}"
        return f"{lower}-{upper}" + (" min" if rule.method == "duration" else "")


def _ladders(rows, policy):
    """Validate each ladder against the observed domain without storing all row versions."""
    ladders = {
        column: [initial, *policy.coarser_generalization.get(column, [])]
        for column, initial in policy.generalization.items()
    }
    for column, rules in ladders.items():
        originals = {canonical_json(row.get(column)): row.get(column) for row in rows}
        previous = [canonical_json(_privacy_value(value)) for value in originals.values()]
        for rule in rules:
            try:
                keys = [canonical_json(_privacy_value(transform(value, rule))) for value in originals.values()]
            except (KeyError, ValueError, ArithmeticError):
                raise ValueError(f"Generalization '{rule.method}' is incompatible with values in column '{column}'") from None
            parents = {}
            for child, parent in zip(previous, keys):
                if parents.setdefault(child, parent) != parent:
                    raise ValueError(f"A coarser level splits a group in column '{column}'")
            previous = keys
    return ladders


def _utility(rows, payloads, indices, columns):
    metrics = {}
    for column in columns:
        domain = set()
        groups = defaultdict(set)
        for row, payload in zip(rows, payloads):
            if not missing(row.get(column)):
                original = canonical_json(row[column])
                domain.add(original)
                groups[canonical_json(payload[column])].add(original)
        if len(domain) < 2:
            continue
        losses = [
            (len(groups[canonical_json(payloads[index][column])]) - 1) / (len(domain) - 1)
            for index in indices if not missing(rows[index].get(column))
        ]
        if losses:
            metrics[column] = sum(losses) / len(losses)
    return metrics


def enforce(rows: list[dict], columns: list[str], policy: PrivacyPolicy):
    """Return retained (source index, payload) pairs and a safe aggregate report."""
    started = perf_counter()
    policy.validate_columns(columns, len(rows))
    ladders = _ladders(rows, policy)
    args = (policy.quasi_identifiers, policy.sensitive_attributes, policy.k, policy.l)
    before, _ = validate_rows(rows, *args)

    removed = policy.removed_identifier_columns()
    masked = set(policy.identifiers) - removed
    redacted = failures = 0
    payloads = []
    cache = {}
    for index, row in enumerate(rows):
        if index % 500 == 0:
            cache.clear()
        payload = {column: None if missing(row.get(column)) else row[column] for column in columns if column not in removed}
        for column in masked:
            if payload[column] is not None:
                payload[column] = "<MASKED>"
                redacted += 1
        for column in policy.redact_text:
            original = payload[column]
            if original is not None:
                text = str(original)
                value, failed = redact_free_text(text, _cache=cache)
                payload[column] = value
                failures += failed
                redacted += value != text and not failed
        payloads.append(payload)

    applied = {}
    for round_number in range(max(map(len, ladders.values()), default=1)):
        for column, rules in ladders.items():
            if round_number < len(rules):
                applied[column] = round_number
                for row, payload in zip(rows, payloads):
                    payload[column] = transform(row.get(column), rules[round_number])
        candidate, violating = validate_rows(payloads, *args)
        if not violating:
            break

    required = len(violating)
    budget = Decimal(str(policy.suppression.max_suppression_ratio))
    within_budget = not required or (
        policy.suppression.enabled and Decimal(required) <= budget * len(rows)
    )
    indices = list(range(len(rows)))
    suppressed = 0
    reasons = {}
    if required and within_budget and required < len(rows) and not failures:
        indices = [index for index in indices if index not in violating]
        suppressed = required
        for row_reasons in violating.values():
            for reason in row_reasons:
                reasons[reason] = reasons.get(reason, 0) + 1

    final_rows = [payloads[index] for index in indices]
    after, _ = validate_rows(final_rows, *args)
    valid = after["k_satisfied"] and after["l_satisfied"] is not False and within_budget and not failures
    failure = None
    if failures:
        failure = "redaction_failed"
    elif policy.l is not None and any(diversity(payloads, column) < policy.l for column in policy.sensitive_attributes):
        failure = "insufficient_sensitive_diversity"
    elif required == len(rows):
        failure = "no_releasable_rows"
    elif required and not within_budget:
        failure = "suppression_disabled" if not policy.suppression.enabled else "suppression_budget_exceeded"
    elif not valid:
        failure = "final_validation_failed"

    report = {
        "original_record_count": len(rows),
        "final_record_count": len(final_rows) if valid else 0,
        "suppressed_record_count": suppressed,
        "suppression_ratio": suppressed / len(rows),
        "required_suppression_count": required,
        "suppression_reasons": reasons,
        "suppression_budget_respected": within_budget,
        "generalized_column_count": len(applied),
        "generalization_levels": {column: level + 1 for column, level in applied.items()},
        "redacted_value_count": redacted,
        "redaction_failure_count": failures,
        "removed_identifier_column_count": len(removed),
        "normalized_information_loss": _utility(rows, payloads, indices, applied) if valid else {},
        "before": before,
        "before_suppression": candidate,
        "after": after,
        "processing_seconds": perf_counter() - started,
        "valid": valid,
        "failure_code": failure,
    }
    return list(zip(indices, final_rows)) if valid else [], report
