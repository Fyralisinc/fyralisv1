"""Read-only integrity checks for the authored fixture; never runs Fyralis or a model."""

from collections import Counter
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(relative):
    return [json.loads(line) for line in (ROOT / relative).read_text().splitlines() if line]


def instant(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def validate():
    manifest = json.loads((ROOT / 'manifest.json').read_text())
    runtime = json.loads((ROOT / 'runtime-inputs.json').read_text())
    check(manifest['version'] == 1, 'wrong fixture version')
    for relative, digest in manifest['files'].items():
        path = (ROOT / relative).resolve()
        check(path.is_relative_to(ROOT), f'unsafe manifest path: {relative}')
        check(sha256(path.read_bytes()).hexdigest() == digest, f'hash mismatch: {relative}')
    records = []
    for entry in runtime['inputs']:
        path = (ROOT / entry['path']).resolve()
        check(path.is_relative_to(ROOT / 'sources'), 'runtime allowlist includes non-source content')
        check(entry['sha256'] == manifest['files'][entry['path']], 'source manifest mismatch')
        records.extend(read_jsonl(entry['path']))
    ids = [r['record_id'] for r in records]
    check(len(ids) == len(set(ids)), 'duplicate record ID')
    by_id = {r['record_id']: r for r in records}
    directory = by_id['N001']['content']
    authors = set(re.findall(r'^- (U\d{2}) \|', directory, re.MULTILINE))
    check(len(authors) == 25, 'directory is not exactly 25 employees')
    allowed_fields = {
        'record_id', 'source', 'source_item_id', 'revision_id', 'source_created_at',
        'source_updated_at', 'available_at', 'author_id', 'surface', 'locator',
        'required_compartments', 'content', 'predecessor_record_id', 'parent_item_id', 'action',
    }
    item_revisions = set()
    for r in records:
        rid = r['record_id']
        check(set(r) <= allowed_fields, f'non-source field on {rid}')
        check(r['author_id'] in authors, f'unknown author: {rid}')
        check(r['content'].strip(), f'empty content: {rid}')
        created, updated, available = map(instant, (r['source_created_at'], r['source_updated_at'], r['available_at']))
        check(created <= updated <= available, f'invalid time order: {rid}')
        check(date(2026, 7, 1) <= available.date() <= date(2026, 8, 31), f'out-of-window availability: {rid}')
        key = (r['source'], r['source_item_id'], r['revision_id'])
        check(key not in item_revisions, f'duplicate native revision: {rid}')
        item_revisions.add(key)
        if 'predecessor_record_id' in r:
            prior = by_id[r['predecessor_record_id']]
            check(prior['source'] == r['source'] and prior['source_item_id'] == r['source_item_id'], f'revision item mismatch: {rid}')
            check(prior['source_created_at'] == r['source_created_at'], f'creation date changed: {rid}')
            check(int(prior['revision_id']) + 1 == int(r['revision_id']), f'revision sequence broken: {rid}')
            check(instant(prior['available_at']) <= available, f'revision precedes prior availability: {rid}')
            check(prior['required_compartments'] == r['required_compartments'], f'unexpected access revision: {rid}')
        if 'parent_item_id' in r:
            parents = [p for p in records if p['source'] == r['source'] and p['source_item_id'] == r['parent_item_id']]
            check(parents, f'missing thread parent: {rid}')
            check(any(instant(p['available_at']) <= available for p in parents), f'future thread parent: {rid}')
        if r['source'] == 'standup':
            # The excerpt must be posted after the last recorded utterance, not at meeting start.
            for clock in re.findall(r'^\[(\d\d:\d\d)\]', r['content'], re.MULTILINE):
                utterance = instant(r['source_created_at'][:11] + clock + ':00Z')
                check(created <= utterance <= updated, f'transcript posted before utterance: {rid}')
    weekdays = set()
    day = date(2026, 7, 1)
    while day <= date(2026, 8, 31):
        if day.weekday() < 5:
            weekdays.add(day.isoformat())
        day += timedelta(days=1)
    standups = [r for r in records if r['source'] == 'standup']
    check(len(standups) == 44, 'wrong standup count')
    check({r['source_created_at'][:10] for r in standups} == weekdays, 'weekday coverage differs')
    questions = read_jsonl('evaluator/questions.jsonl')
    check(len(questions) == 66 and len({q['question_id'] for q in questions}) == 66, 'question IDs/count wrong')
    for q in questions:
        check(q['required_distinctions'] and q['reference_evidence'], f'empty question contract: {q["question_id"]}')
        check(q['temporal_mode'] in {'as_known', 'retrospective'}, 'unknown temporal mode')
        for rid in q['reference_evidence']:
            check(rid in by_id, f'unknown evidence in {q["question_id"]}: {rid}')
            r = by_id[rid]
            check(instant(r['available_at']) <= instant(q['cutoff']), f'future evidence in {q["question_id"]}: {rid}')
            check(set(r['required_compartments']) <= set(q['principal_compartments']), f'restricted oracle evidence in {q["question_id"]}: {rid}')
    counts = dict(sorted(Counter(r['source'] for r in records).items()))
    check(counts == manifest['counts']['sources'], 'source counts differ')
    check(len(records) == manifest['counts']['records'], 'total count differs')
    check(len(questions) == manifest['counts']['questions'], 'question count differs')
    # Named boundary checks ensure the intended late-source and access controls really exist.
    check(by_id['T018']['source_created_at'].startswith('2026-07-24'), 'late meeting date lost')
    check(by_id['T018']['available_at'].startswith('2026-07-28'), 'late meeting no longer delayed')
    check(by_id['S103']['predecessor_record_id'] == 'S044', 'Slack correction lineage missing')
    check(by_id['N008']['predecessor_record_id'] == 'N003', 'roster revision lineage missing')
    check(by_id['S080']['required_compartments'] == ['security'], 'restricted finding access missing')
    check(by_id['S081']['required_compartments'] == [], 'public notice no longer public')
    return {
        'status': 'pass',
        'proof_boundary': 'fixture integrity only; no semantic scoring, runtime, provider or real-company validation',
        'employees': len(authors), 'active_source_authors': len({r['author_id'] for r in records}),
        'records': len(records), 'source_counts': counts,
        'weekday_standup_excerpts': len(standups), 'questions': len(questions),
        'source_content_words': sum(len(r['content'].split()) for r in records),
        'restricted_records': sum(bool(r['required_compartments']) for r in records),
        'revision_records': sum('predecessor_record_id' in r for r in records),
        'manifest_sha256': sha256((ROOT / 'manifest.json').read_bytes()).hexdigest(),
    }


if __name__ == '__main__':
    print(json.dumps(validate(), indent=2))
