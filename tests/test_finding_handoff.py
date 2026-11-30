"""Exercise the versioned input and existing publication gate with synthetic reports."""
import base64
from hashlib import sha256
import json
import re

import pytest

import test_run
import finding_handoff as handoff
import run

RUN = '88c3a550-5e89-4e5d-9d76-72472d540d37'


@pytest.fixture
def native():
    return {'type': 'done', 'upload_id': RUN, 'report_html': '<div>Synthetic report</div>', 'report': {
        'bevindingen': [
            {'bron': 'control.docx', 'jaar': '', 'bevinding': 'Approval missing.',
             'relevantie': 'Control evidence is incomplete.', 'prioriteit': 'Middel'},
            {'bron': 'control.docx', 'jaar': '2025', 'bevinding': 'Review not documented.',
             'relevantie': 'The record lacks a reviewer.', 'prioriteit': 'Laag'},
        ],
        'bronstatus': [{'bestand': 'control.docx', 'status': 'gelezen', 'toelichting': ''}],
        'metadata': {'bestanden_geanalyseerd': 1, 'bestanden_deels_gelezen': 0, 'opdrachtbrief_gebruikt': False,
                     'model': 'claude-opus-4-6', 'analysedatum': '30-11-2026', 'kijktermijn_jaren': 3,
                     'concept': handoff.NOTICE, 'zoektermen_gebruikt': False},
        'meldingen': [], 'aandachtspunten': [], 'samenvatting': 'Synthetic advice.',
    }}


@pytest.fixture
def source(native, tmp_path):
    path = tmp_path / 'handoff.json'
    path.write_bytes(handoff.canonical(handoff.build_handoff(native)))
    return path


@pytest.mark.parametrize('condition', ['stopped', 'unread', 'warnings', 'zero', 'missing_html', 'missing_notice', 'bad_attention'])
def test_incomplete_native_result_cannot_be_packaged(native, condition):
    report = native['report']
    if condition == 'stopped':
        native['type'] = 'error'
    elif condition == 'unread':
        report['bronstatus'][0]['status'] = 'deels gelezen'
    elif condition == 'warnings':
        report['meldingen'] = ['SharePoint portion unavailable.']
    elif condition == 'zero':
        report['bevindingen'].clear()
    elif condition == 'missing_html':
        del native['report_html']
    elif condition == 'missing_notice':
        del report['metadata']['concept']
    else:
        report['aandachtspunten'] = [{'onderwerp': 'Missing explanation'}]
    with pytest.raises(ValueError):
        handoff.build_handoff(native)


def rehash(body):
    body.pop('payload_sha256', None)
    body['payload_sha256'] = sha256(handoff.canonical(body)).hexdigest()
    return handoff.canonical(body)


def patch_cli(monkeypatch):
    requests = []
    monkeypatch.setenv('FOUR_EYES_KEY', test_run.KEY)
    monkeypatch.setattr(run, 'has_review_terminal', lambda: True)
    monkeypatch.setattr(run.getpass, 'getuser', lambda: 'local-reviewer')

    def draft(evidence, root_cause, *, historical_advisory):
        assert historical_advisory
        requests.append((json.loads(evidence), root_cause))
        return 'The historical evidence records incomplete documentation.'

    monkeypatch.setattr(run, 'write_summary', draft)
    return requests


@pytest.mark.parametrize('alteration', ['row_removed', 'rehashed_removal', 'unsupported_version', 'incomplete', 'reordered', 'renamed'])
def test_bad_package_stops_before_any_prompt_or_model(source, monkeypatch, alteration):
    data = json.loads(source.read_text())
    if alteration in {'row_removed', 'rehashed_removal'}:
        data['findings'].pop()
    elif alteration == 'unsupported_version':
        data['format'] += '-other'
    elif alteration == 'incomplete':
        data['source_coverage'][0]['status'] = 'niet gelezen'
    elif alteration == 'reordered':
        data['findings'].reverse()
    else:
        source = source.rename(source.with_suffix('.md'))
    source.write_bytes(handoff.canonical(data) if alteration == 'row_removed' else rehash(data))
    requests = patch_cli(monkeypatch)
    monkeypatch.setattr('builtins.input', lambda _: pytest.fail('Invalid input reached a human prompt.'))
    destination = source.with_name('summary.md')
    assert run.main([str(source), '--output', str(destination)]) == 1
    assert not requests and not destination.exists()


def review(monkeypatch, *, before_draft=lambda: None, before_publish=lambda: None):
    def reply(prompt):
        if prompt.startswith('Type USE'):
            before_draft()
            return re.search(r'USE [a-f0-9]{12}', prompt)[0]
        if prompt == run.QUESTION:
            return 'SKIP'
        if prompt.startswith('Type APPROVE'):
            return re.search(r'APPROVE [a-f0-9]{12}', prompt)[0]
        before_publish()
        return 'PUBLISH'
    monkeypatch.setattr('builtins.input', reply)


def test_handoff_ids_and_hash_are_signed_with_the_output(source, native, monkeypatch):
    requests = patch_cli(monkeypatch)
    review(monkeypatch)
    destination = source.with_name('summary.md')
    assert run.main([str(source), '--output', str(destination)]) == 0
    evidence, cause = requests[0]
    assert cause == '' and evidence['scope'] == handoff.SCOPE
    ids = [row['finding_id'] for row in json.loads(source.read_text())['findings']]
    assert [item['finding_id'] for item in evidence['findings']] == ids
    assert evidence['source_coverage'] == native['report']['bronstatus']
    body, encoded = destination.read_bytes().split(run.RECEIPT_PREFIX)
    signature = json.loads(base64.b64decode(encoded.split()[0]))
    assert sha256(body).hexdigest() == signature['artefact_sha256']
    assert sha256(source.read_bytes()).hexdigest().encode() in body
    assert all(identifier.encode() in body for identifier in ids)


@pytest.mark.parametrize('moment,expected_requests', [('before_draft', 0), ('before_publish', 1)])
def test_rewritten_source_invalidates_review(source, monkeypatch, moment, expected_requests):
    destination = source.with_name('summary.md')
    requests = patch_cli(monkeypatch)
    review(monkeypatch, **{moment: lambda: source.write_bytes(source.read_bytes() + b'\n')})
    assert run.main([str(source), '--output', str(destination)]) == 1
    assert len(requests) == expected_requests and not destination.exists()


def test_roles_can_share_file_basename(native):
    coverage = native['report']['bronstatus']
    coverage.append({**coverage[0], 'rol': 'opdrachtbrief'})
    native['report']['metadata']['opdrachtbrief_gebruikt'] = True
    assert handoff.build_handoff(native)['source_coverage'] == coverage


@pytest.mark.parametrize('encoding', ['plain', 'escaped'])
def test_native_report_cannot_bypass_review_as_text(native, tmp_path, monkeypatch, encoding):
    stored = tmp_path / 'native.txt'
    text = json.dumps(native)
    if encoding == 'escaped':
        text = (text.replace('"upload_id"', r'"\u0075pload_id"').replace('"report"', r'"\u0072eport"')
                .replace('"bevindingen"', r'"\u0062evindingen"').replace('"bronstatus"', r'"\u0062ronstatus"'))
        assert json.loads(text) == native
    stored.write_text(f'data: {text}\n')
    requests = patch_cli(monkeypatch)
    monkeypatch.setattr('builtins.input', lambda _: pytest.fail('Raw capture reached the review prompt.'))
    assert run.main([str(stored)]) == 1 and not requests


def test_refused_source_review_never_calls_model(source, monkeypatch):
    requests = patch_cli(monkeypatch)
    monkeypatch.setattr('builtins.input', lambda _: 'REJECT')
    assert run.main([str(source)]) == 1 and not requests
    assert not source.with_name('handoff_summary.md').exists()
