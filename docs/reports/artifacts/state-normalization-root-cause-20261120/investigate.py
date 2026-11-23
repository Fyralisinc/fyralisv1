"""Read-only saved-case trace and current compiler counterexamples; zero model/DB calls."""
import hashlib
import json
from pathlib import Path

from fyralis.foundation import RunHandle
from fyralis.semantic_loop import (
    AnswerCall, ObjectLocalStateEntryHandle, SemanticModelProtocolError, SemanticTurnRequest,
)
from fyralis.semantic_loop.runtime import _answer_support_repairs
from tests.providers.test_state_answer_assembly import answer, assembly_turn

R = Path.cwd()
S = R / '.fyralis-local/state-normalization-reader-20261120'
O = Path(__file__).resolve().parent
load = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
live = S / 'live-01'
wire = load(live / 'alpen/question-input-1.json')
request = load(live / 'calls/call-0001-request.json')
draft = json.loads(load(live / 'calls/call-0001-response.json')['text'])['calls'][0]
body = load(live / 'alpen/http-answer.json')['body']
entries = [e for o in wire['object_local_states'] for e in o['entries']]
assert len(entries) == 14
recovery = next(e for e in entries if '52 failed' in e['dimension'])
pinning = next(e for e in entries if 'dependencies pinned' in e['dimension'])
used = {v for segment in draft['segments'] for v in segment['basis']}
assert recovery['entry_version_id'] in used and pinning['entry_version_id'] not in used
assert all(' '.join([a['claim'], *a['conditions'], *a['uncertainty']]) == b['text']
           for a,b in zip(draft['segments'],body['segments'],strict=True))

# Reproduce both contract gaps independently of live-model variability.
base = assembly_turn()
owner = base.object_local_states[0]
extra = owner.entries[0].model_copy(update={
    'entry': ObjectLocalStateEntryHandle(token='pinning'),
    'entry_version_id': 'pinning-v1',
    'dimension': 'Which dependency pinning approach was reported?',
    'statement': 'The team reported tag-pinned dependencies. Broader policy remained open.',
})
base = SemanticTurnRequest.model_validate_json(base.model_copy(update={
    'object_local_states': (owner.model_copy(update={'entries': (*owner.entries, extra)}),),
}).model_dump_json())
composed = base.model_copy(update={'question_state_composition': True})
bad = dict(claim='Recovery was reported complete.', conditions=[], uncertainty=[],
           factual=True,basis=['recovery-v1'])
accepted = answer(composed,bad)
assert accepted.text == bad['claim']
support: dict[str,frozenset[RunHandle]] = {
    e.entry_version_id: frozenset(e.supporting_evidence_handles)
    for e in base.object_local_states[0].entries
}
assert _answer_support_repairs(AnswerCall(segments=(accepted,),coverage_statement='Fixture.').outcome(),support) == ()
try:
    answer(base,bad)
except SemanticModelProtocolError:
    frozen_rewrite_blocked = True
else:
    raise AssertionError('Frozen literal assembly unexpectedly permitted rewrite')
selected = answer(base, {'state_answer': 'recovery-v1'})
assert selected.text == base.object_local_states[0].entries[0].statement
assert _answer_support_repairs(AnswerCall(segments=(selected,),coverage_statement='Fixture.').outcome(),support) == ()

result = dict(
    provider_contacts=0, database_connections=0, production_source_changed=False,
    input_question=wire['context']['trigger']['question'],
    saved_files={str(p.relative_to(R)):sha(p) for p in (
        live/'alpen/question-input-1.json', live/'calls/call-0001-request.json',
        live/'calls/call-0001-response.json', live/'alpen/http-answer.json',
        S/'quality.json', S/'closed.json',
    )},
    current_source={f:sha(R/f) for f in (
        'src/fyralis/providers/answer_wire.py', 'src/fyralis/providers/product_ask_cli.py',
        'src/fyralis/semantic_loop/runtime.py','src/fyralis/semantic_loop/prompts.py',
    )},
    packet=dict(state_entries=len(entries), state_json_characters=len(json.dumps(wire['object_local_states'])),
                raw_originals=len(wire['record_catalog']['evidence']),
                raw_original_json_characters=len(json.dumps(wire['record_catalog']['evidence'])),
                normalized_statement_word_counts=[len(e['statement'].split()) for e in entries],
                saved_prompt_bytes=len(request['prompt'].encode()),
                raw_history_influence='Plausible contributor; no matched State-only live ablation has isolated its causal effect.'),
    delivered_material_witnesses=[recovery,pinning],
    observed=dict(recovery_selected_but_prerequisite_and_alternative_absent=True,
                  pinning_answer_delivered_but_not_selected=True,
                  draft_to_final_text_exact=True),
    component_proof=dict(v37_condition_free_rewrite_accepted=True,
                         complete_citations_request_no_repair=True,
                         v36_same_rewrite_rejected=frozen_rewrite_blocked,
                         v36_verbatim_copy_preserves_selected_qualifications=True,
                         v36_can_omit_other_issued_entry=True),
    proof_limit='Component acceptance is not native publication or a new autonomous/production trial. Saved live data locates the actual loss in the draft.',
)
(O/'findings.json').write_text(json.dumps(result,indent=2)+'\n')
print('Both omission mechanisms reproduced; citation repair silent; zero model/DB calls.')
