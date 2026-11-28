"""Fictional address regressions; no live Presidio service is required."""
from unittest.mock import patch

import httpx
import pytest

from app.services.anonymization.pii_engine import (
    anonymize_column_value, clean_analyzer_results, redact_free_text,
)


@pytest.mark.parametrize('column,value', [
    ('Address', 'Rose Villa, near Lotus School, Sample Nagar, Chennai 600001'),
    ('Home address', 'Flat 4B, Maple Heights, Sample Road, Chennai 600001'),
    ('Street name', 'Maple Avenue'),
    ('Contact address', 'Rose Villa, Sample Nagar'),
    ('Address', 'Rose Villa <PERSON>, Sample Nagar'),
])
def test_explicit_address_is_fully_withheld(column, value):
    # A plausible partial PERSON detection must never preserve address fragments.
    with patch('app.services.anonymization.pii_engine.redact_free_text',
               return_value=('<PERSON>, Sample Nagar, Chennai 600001', False)):
        assert anonymize_column_value(column, value) == ('<ADDRESS>', False)


def test_overlapping_address_spans_preserve_union_including_chain():
    text = 'Rose Villa, Sample Nagar, Chennai'
    spans = [
        {'start': 0, 'end': 10, 'entity_type': 'PERSON', 'score': .9},
        {'start': 5, 'end': 23, 'entity_type': 'LOCATION', 'score': .8},
        {'start': 20, 'end': len(text), 'entity_type': 'LOCATION', 'score': .9},
    ]
    result = clean_analyzer_results(spans, text)
    assert len(result) == 1
    assert (result[0]['start'], result[0]['end']) == (0, len(text))
    assert result[0]['entity_type'] == 'LOCATION'


@pytest.mark.parametrize('body', [{}, {'text': None}, {'text': 42}])
def test_malformed_anonymizer_output_withholds_original(body):
    spans = [{'start': 0, 'end': 10, 'entity_type': 'PERSON', 'score': .9}]
    with patch('app.services.anonymization.pii_engine.httpx.post', side_effect=[
        httpx.Response(200, json=spans), httpx.Response(200, json=body),
    ]):
        assert redact_free_text('Alice Smith') == ('<REDACTION_UNAVAILABLE>', True)


@pytest.mark.parametrize('span', [None, {}, {'start': '0', 'end': 4},
    {'start': -1, 'end': 4, 'entity_type': 'PERSON', 'score': .9},
    {'start': 0, 'end': 99, 'entity_type': 'PERSON', 'score': .9},
])
def test_malformed_analyzer_spans_fail_closed(span):
    with patch('app.services.anonymization.pii_engine.httpx.post',
               return_value=httpx.Response(200, json=[span])):
        assert redact_free_text('Alice Smith') == ('<REDACTION_UNAVAILABLE>', True)


@pytest.mark.parametrize('column,expected', [('Name', '<PERSON>'), ('Email', '<EMAIL_ADDRESS>'), ('Phone', '<PHONE_NUMBER>')])
def test_explicit_identifiers_do_not_trust_placeholder_fragments(column, expected):
    with patch('app.services.anonymization.pii_engine.redact_free_text',
               return_value=('Alice Smith <VIP>', False)):
        assert anonymize_column_value(column, 'Alice Smith <VIP>') == (expected, False)


def test_free_text_sends_complete_address_span_and_preserves_other_text():
    text = 'Deliver to Rose Villa, Sample Nagar. Thank you.'
    start, end = text.index('Rose'), text.index('. Thank')
    spans = [
        {'start': start, 'end': start + 10, 'entity_type': 'PERSON', 'score': .9},
        {'start': start + 5, 'end': end, 'entity_type': 'LOCATION', 'score': .9},
    ]

    def presidio_stub(url, *, json, timeout):
        if url.endswith('/analyze'):
            return httpx.Response(200, json=spans)
        entities = json['analyzer_results']
        assert len(entities) == 1
        assert (entities[0]['start'], entities[0]['end']) == (start, end)
        # Simulate replacing exactly the interval supplied by our client.
        return httpx.Response(200, json={'text': text[:start] + '<LOCATION>' + text[end:]})

    with patch('app.services.anonymization.pii_engine.httpx.post', side_effect=presidio_stub):
        assert redact_free_text(text) == ('Deliver to <LOCATION>. Thank you.', False)


def test_address_replacement_is_cached_without_contacting_presidio():
    cache = {}
    with patch('app.services.anonymization.pii_engine.httpx.post') as post:
        for _ in range(2):
            assert anonymize_column_value('Home Address', 'Rose Villa, Sample Nagar', cache) == ('<ADDRESS>', False)
        post.assert_not_called()
    assert cache['homeaddress::Rose Villa, Sample Nagar'] == ('<ADDRESS>', False)
