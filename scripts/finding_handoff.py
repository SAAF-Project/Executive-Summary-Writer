"""Build and read the versioned Finding-analysis draft handoff in a trusted local run."""
from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

FORMAT = 'saaf.finding-analysis.summary-handoff.v1'
PRODUCER = 'b6bf0ccd5c622f3b965eede4a337882ed84f7684'
SCOPE = 'historical_audit_planning_advisory'
NOTICE = 'AI-gegenereerd concept. Vereist beoordeling door de auditor.'
MAX_BYTES = 512 * 1024
FIELDS = ('bron', 'jaar', 'bevinding', 'relevantie', 'prioriteit')


def unique_fields(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError('Duplicate handoff field.')
        data[key] = value
    return data


def read_json(path):
    if not path.is_file():
        raise ValueError('Handoff must be a regular JSON file.')
    with path.open('rb') as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Handoff exceeds the supported input size.')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError('Handoff is not unambiguous UTF-8 JSON.') from None
    if not isinstance(data, dict):
        raise ValueError('Handoff must contain one JSON object.')
    return raw, data


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode('ascii')


def require_run_id(run_id):
    try:
        if not isinstance(run_id, str):
            raise ValueError
        parsed = UUID(run_id)
        if parsed.version != 4 or str(parsed) != run_id:
            raise ValueError
    except ValueError:
        raise ValueError('Invalid Finding-analysis run reference.') from None


def covered_sources(coverage):
    """Require complete coverage for every selected input, including context."""
    if not isinstance(coverage, list) or not coverage:
        raise ValueError('Source coverage is missing.')
    seen = set()
    historical = set()
    for row in coverage:
        if (not isinstance(row, dict) or set(row) - {'bestand', 'status', 'toelichting', 'rol'}
                or not isinstance(row.get('bestand'), str) or not row['bestand'].strip()
                or row.get('status') != 'gelezen'
                or row.get('toelichting') != '' or ('rol' in row and row['rol'] != 'opdrachtbrief')):
            raise ValueError('Each selected source must have unique, complete coverage.')
        key = (row.get('rol'), row['bestand'])
        if key in seen:
            raise ValueError('A source appears twice within the same role.')
        seen.add(key)
        if 'rol' not in row:
            historical.add(row['bestand'])
    if not historical or len(seen) - len(historical) > 1:
        raise ValueError('Expected fully read historical sources and at most one context document.')
    return historical


def validated_findings(rows, historical):
    if not isinstance(rows, list) or not rows:
        raise ValueError('A complete, nonempty list of findings is required.')
    for row in rows:
        if (not isinstance(row, dict) or set(row) != set(FIELDS)
                or any(not isinstance(row[name], str) or (name != 'jaar' and not row[name].strip()) for name in FIELDS)
                or row['bron'] not in historical or row['prioriteit'] not in {'Hoog', 'Middel', 'Laag'}):
            raise ValueError('A finding has missing fields or cites an unavailable historical source.')


def reject_disguised_handoff(text):
    text = text.removeprefix('\ufeff').lstrip()
    data_lines = [line.lstrip()[5:].lstrip() for line in text.splitlines() if line.lstrip().startswith('data:')]
    for candidate in [text, *data_lines]:
        if not candidate.startswith('{'):
            continue
        try:
            data = json.loads(candidate)
        except (ValueError, RecursionError):
            continue
        if isinstance(data, dict) and (
                str(data.get('format', '')).startswith('saaf.finding-analysis.summary-handoff.')
                or {'source_report_sha256', 'source_coverage'} <= data.keys()
                or {'upload_id', 'report'} <= data.keys() or {'bevindingen', 'bronstatus'} <= data.keys()):
            raise ValueError('Finding-analysis structured data requires the validated .json handoff.')
    package = 'saaf.finding-analysis.summary-handoff.' in text or (
        '"source_report_sha256"' in text and '"source_coverage"' in text)
    native = ('"upload_id"' in text and '"report"' in text) or ('"bevindingen"' in text and '"bronstatus"' in text)
    if (package or native) and any(line.lstrip().removeprefix('data:').lstrip().startswith('{')
                                   for line in text.splitlines()):
        raise ValueError('Finding-analysis structured data requires the validated .json handoff.')


def validate_metadata(metadata, historical_count, context_used):
    if (not isinstance(metadata, dict) or metadata.keys() != {
            'bestanden_geanalyseerd', 'bestanden_deels_gelezen', 'kijktermijn_jaren', 'opdrachtbrief_gebruikt',
            'zoektermen_gebruikt', 'analysedatum', 'model', 'concept'}
            or type(metadata['bestanden_geanalyseerd']) is not int
            or metadata['bestanden_geanalyseerd'] != historical_count
            or type(metadata['bestanden_deels_gelezen']) is not int or metadata['bestanden_deels_gelezen'] != 0
            or type(metadata['kijktermijn_jaren']) is not int or not 1 <= metadata['kijktermijn_jaren'] <= 10
            or metadata['opdrachtbrief_gebruikt'] is not context_used
            or type(metadata['zoektermen_gebruikt']) is not bool
            or metadata['concept'] != NOTICE or metadata['model'] != 'claude-opus-4-6'
            or not isinstance(metadata['analysedatum'], str)):
        raise ValueError('Finding-analysis reported incomplete or incompatible processing metadata.')
    try:
        parsed = datetime.strptime(metadata['analysedatum'], '%d-%m-%Y').date()
        if parsed.strftime('%d-%m-%Y') != metadata['analysedatum']:
            raise ValueError
    except ValueError:
        raise ValueError('Finding-analysis reported an invalid analysis date.') from None


def build_handoff(native):
    if (native.keys() != {'type', 'upload_id', 'report', 'report_html'} or native.get('type') != 'done'
            or not isinstance(native['report_html'], str) or not native['report_html'].strip()
            or not isinstance(native['report'], dict)):
        raise ValueError('An exact completed Finding-analysis result is required.')
    run_id = native.get('upload_id')
    require_run_id(run_id)
    report = native['report']
    if (report.keys() != {'bevindingen', 'aandachtspunten', 'samenvatting', 'bronstatus', 'metadata', 'meldingen'}
            or report['meldingen'] != [] or not isinstance(report['samenvatting'], str)
            or not report['samenvatting'].strip() or not isinstance(report['aandachtspunten'], list)):
        raise ValueError('Finding-analysis reported an incomplete draft payload.')
    if any(not isinstance(item, dict) or item.keys() != {'onderwerp', 'toelichting'}
           or any(not isinstance(value, str) or not value.strip() for value in item.values())
           for item in report['aandachtspunten']):
        raise ValueError('Finding-analysis reported an invalid attention point.')
    coverage = report.get('bronstatus')
    historical = covered_sources(coverage)
    validate_metadata(report['metadata'], len(historical), len(coverage) > len(historical))
    rows = report.get('bevindingen')
    validated_findings(rows, historical)
    report_hash = sha256(canonical(report)).hexdigest()
    body = {'format': FORMAT, 'producer_profile_commit': PRODUCER, 'run_id': run_id, 'scope': SCOPE,
            'status': 'fully_read_draft_findings', 'source_report_sha256': report_hash,
            'source_coverage': coverage, 'findings_count': len(rows),
            'findings': [{'finding_id': identifier, **row} for identifier, row in
                         zip(finding_ids(run_id, report_hash, len(rows)), rows)]}
    return body | {'payload_sha256': sha256(canonical(body)).hexdigest()}


def finding_ids(run_id, report_hash, count):
    return [f'{run_id}:{report_hash[:16]}:{index:03d}' for index in range(1, count + 1)]


def load_handoff(path):
    raw, data = read_json(path)
    digest = data.pop('payload_sha256', None)
    if (data.keys() != {'format', 'producer_profile_commit', 'run_id', 'scope', 'status', 'source_report_sha256',
                       'source_coverage', 'findings_count', 'findings'}
            or data['format'] != FORMAT or data['producer_profile_commit'] != PRODUCER or data['scope'] != SCOPE
            or data['status'] != 'fully_read_draft_findings' or digest != sha256(canonical(data)).hexdigest()):
        raise ValueError('Handoff format, producer revision or payload integrity is invalid.')
    require_run_id(data['run_id'])
    origin = data['source_report_sha256']
    if not isinstance(origin, str) or len(origin) != 64 or any(c not in '0123456789abcdef' for c in origin):
        raise ValueError('Invalid source report hash.')
    historical = covered_sources(data['source_coverage'])
    rows = data['findings']
    if not isinstance(rows, list) or type(data['findings_count']) is not int or data['findings_count'] != len(rows):
        raise ValueError('Finding count no longer matches the approved handoff profile.')
    ids = finding_ids(data['run_id'], origin, len(rows))
    if any(not isinstance(row, dict) or row.get('finding_id') != identifier for row, identifier in zip(rows, ids)):
        raise ValueError('A finding identifier no longer matches its source and position.')
    validated_findings([{key: value for key, value in row.items() if key != 'finding_id'} for row in rows], historical)
    evidence = {'status': data['status'], 'scope': SCOPE, 'source_coverage': data['source_coverage'],
                'findings': rows}
    return json.dumps(evidence, ensure_ascii=True, indent=2), sha256(raw).hexdigest(), ids


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('completed_result', type=Path)
    parser.add_argument('new_handoff', type=Path)
    args = parser.parse_args()
    try:
        if args.new_handoff.suffix.lower() != '.json':
            raise ValueError('Choose a new .json output path for the handoff.')
        _, native = read_json(args.completed_result)
        payload = canonical(build_handoff(native)) + b'\n'
        if len(payload) > MAX_BYTES:
            raise ValueError('Handoff exceeds the supported output size.')
        with TemporaryDirectory(dir=args.new_handoff.parent) as temporary:
            staged = Path(temporary) / 'handoff.json'
            with staged.open('xb') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(staged, args.new_handoff)
    except (OSError, ValueError) as error:
        parser.exit(2, f'Cannot prepare Finding handoff: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
