"""Saved current Ask scope trace and component decoder probe; no model/DB calls."""
import hashlib
import json
from pathlib import Path

from fyralis.semantic_loop import AnswerCall, ObjectLocalStateEntryHandle, SemanticTurnRequest
from fyralis.semantic_loop.runtime import _answer_support_repairs
from tests.providers.test_state_answer_assembly import answer, assembly_turn

ROOT = Path.cwd()
OUT = Path(__file__).resolve().parent
BASE = ROOT / '.fyralis-local/ask-known-options-20261120'
ORDER = ROOT / '.fyralis-local/ask-schema-order-20261120'
load = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
rows = []
files = []
for root, case, ordinal in [
    (BASE, 'alpen/current', 1),
    (ORDER, 'alpen/native-order', 1),
    (ORDER, 'alpen/sorted-order', 2),
    (ORDER, 'alpen/sorted-repeat', 3),
]:
    folder = root / 'live-01'
    inp = folder / case / 'question-input-1.json'
    response = folder / 'calls' / f'call-{ordinal:04d}-response.json'
    emitted = folder / case / 'http-answer.json'
    wire, raw, body = load(inp), json.loads(load(response)['text'])['calls'][0], load(emitted)['body']
    entries = {e['entry_version_id']: e for o in wire['object_local_states'] for e in o['entries']}
    assert len(entries) == 14
    targets = ('frozen-6-v1', 'frozen-13-v1')
    used = {ref for finding in raw['segments'] for ref in finding['basis']}
    assert set(targets) <= used, 'Both targets are cited, not skipped, in the current saved cases'
    assert [' '.join([f['claim'], *f['conditions'], *f['uncertainty']]) for f in raw['segments']] == [f['text'] for f in body['segments']]
    rows.append(dict(
        case=case,
        input_question=wire['context']['trigger']['question'],
        both_target_answers_supplied_and_cited=True,
        targets=[entries[t] for t in targets],
        findings_using_targets=[f for f in raw['segments'] if set(f['basis']) & set(targets)],
        draft_and_final_equal=True,
    ))
    files.extend((inp, response, emitted, root / 'closed.json'))

# Show exactly what the existing compiler permits; this is component proof only.
base = assembly_turn()
owner = base.object_local_states[0]
pinning = owner.entries[0].model_copy(update={
    'entry': ObjectLocalStateEntryHandle(token='pinning'),
    'entry_version_id': 'pinning-v1',
    'dimension': 'Which dependency pinning approach was reported?',
    'statement': 'The team reported tag-pinned dependencies. Broader release policy remained open.',
})
turn = SemanticTurnRequest.model_validate_json(base.model_copy(update={
    'question_state_composition': True,
    'object_local_states': (owner.model_copy(update={'entries': (*owner.entries, pinning)}),),
}).model_dump_json())
merged = answer(turn, dict(
    claim='Recovery was reported complete and the broader release policy remained open.',
    conditions=[], uncertainty=['The records do not identify the route used.'],
    factual=True, basis=['recovery-v1', 'pinning-v1'],
))
support = {e.entry_version_id: frozenset(e.supporting_evidence_handles) for e in turn.object_local_states[0].entries}
assert merged.state_entry_version_ids == ('recovery-v1', 'pinning-v1')
assert _answer_support_repairs(AnswerCall(segments=(merged,), coverage_statement='Scope probe.').outcome(), support) == ()
separate = [answer(turn, f) for f in (
    dict(claim='Recovery was reported complete.',
         conditions=['Bulk reset requires the concurrency fix; small batches are the alternative.'],
         uncertainty=['The route used remains unknown.'], factual=True, basis=['recovery-v1']),
    dict(claim='The team reported tag-pinned dependencies.', conditions=[],
         uncertainty=['Broader release policy remained open.'], factual=True, basis=['pinning-v1']),
)]
assert all(s.citation_handles for s in separate)
assert 'small batches' in separate[0].text and 'tag-pinned' in separate[1].text
policy = (ROOT / 'src/fyralis/providers/product_ask_cli.py').read_text()
assert 'when that complete answer already fits the question' in policy
result = dict(
    provider_contacts=0, database_connections=0,
    production_source_changed=False,
    saved_cases=rows,
    evidence_sha256={str(p.relative_to(ROOT)): sha(p) for p in files},
    current_source_sha256={p: sha(ROOT / p) for p in (
        'src/fyralis/providers/product_ask_cli.py', 'src/fyralis/providers/answer_wire.py',
        'src/fyralis/semantic_loop/runtime.py',
    )},
    component=dict(
        merged_finding_cites_both_answers_and_omits_their_material_meaning=True,
        citation_repair_requests_no_correction=True,
        separate_existing_findings_preserve_each_direct_answer_and_its_scoped_qualification=True,
        merged_emitted_text=merged.text,
        separate_emitted_texts=[s.text for s in separate],
    ),
    conclusion='Current loss is intra-finding semantic compression: independently answered questions are merged into broad status paragraphs. Both target State entries are cited. This differs from the earlier pinning-entry-not-selected incident.',
    prompt_issue='Current policy explains what matters but leaves the unit of composition broad and describes literal reuse as fitting the whole question. Narrow answers can be treated as material for a new topic summary rather than answers to relevant parts.',
    proposed_minimal_change='Prompt-only: compose one independently meaningful answer per finding, attach only its own material conditions/uncertainties, and allow complete State reuse for a relevant part of the user question. Reuse existing fields and selectors.',
    limit='Component acceptance and saved real outputs prove the mechanism. A single hidden cognitive cause and reliable efficacy of the proposed prompt change are not established. No additional paid calls or runtime change.',
)
(OUT / 'findings.json').write_text(json.dumps(result, indent=2) + '\n')
print('Four saved real outputs cite both targets; draft/final exact. Merged and separate findings compile through existing boundary; no models or DBs.')
