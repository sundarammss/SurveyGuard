"""Stable survey definition digest used to detect stale offline interviews."""
import hashlib
import json


def survey_fingerprint(survey):
    value = {
        'title': survey.title, 'description': survey.description,
        'questions': [(q.id, q.text, q.type, q.options_json, q.order) for q in sorted(survey.questions, key=lambda q: q.id)],
        'rules': [(r.from_question_id, r.condition_json, r.to_question_id) for r in sorted(survey.branch_rules, key=lambda r: r.id)],
    }
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
