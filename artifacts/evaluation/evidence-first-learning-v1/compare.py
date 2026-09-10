"""Bounded live semantic packet comparison; no database writes or assimilation."""
import json
from collections import defaultdict
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from fyralis.providers import CodexCliConfig, CodexCliProvider
import fyralis.providers.codex_cli as transport
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest, LearningDiscoveryOutput, LearningFrontierEntry, LearningHypothesisRequest,
    LearningOwnerCandidate, LearningSearchRound, validate_learning_discovery, normalize_learning_discovery,
)
from fyralis.semantic_loop.learning import LearningTrajectory, LearningStateEntryVersion
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from scripts.run_changing_company_story import RecordingTransport

root=Path(__file__).parent
live=root/'live';live.mkdir(exist_ok=True)
source=Path('artifacts/evaluation/rook-full-semantic-review-v1/state.json')
rows=json.loads(source.read_text())
with psycopg.connect('postgresql:///fyralis_rook_related221_c46cc323c8',row_factory=dict_row,options='-c default_transaction_read_only=on') as c:
    effects={r['effect_id']:r for r in c.execute('select * from semantic_runs.object_local_state_effects').fetchall()}
    objects={r['object_id']:r for r in c.execute('select * from objects.objects').fetchall()}
    restricted={r['evidence_id'] for r in c.execute('select evidence_id from evidence.items where cardinality(access_compartments)>0').fetchall()}
rows=[r for r in rows if not restricted.intersection(r['basis_evidence_ids'])]
assert len(rows)<=64
request=LearningDiscoveryRequest(learning_run_id='frozen-public-rook',frontier_entries=tuple(
    LearningFrontierEntry(learning_sequence=r['learning_sequence'],entry_id=r['entry_id'],entry_version_id=r['entry_version_id'],object_id=r['object_id'],object_name=r['canonical_name'],dimension=r['dimension'],statement=r['statement'],grounded_object_ids=tuple(r['grounded_object_ids']))
    for r in sorted(rows,key=lambda r:r['learning_sequence'])
))
(live/'discovery-request.json').write_text(request.model_dump_json(indent=2))
(live/'scope.json').write_text(json.dumps({'scope':'Frozen current public State; production prompts/schema, model-generated seeds; packet assessment only. No production Search, writes or assimilation. Compare discovery on identical State, test first two candidate seeds without selecting desired answers.','entry_count':len(rows),'call_limit':8},indent=2))
recorder=RecordingTransport(live,limit=8)
recorder.calls=len(list(live.glob('physical-*')))
provider=CodexCliProvider(CodexCliConfig(timeout_seconds=300),runner=recorder)
old=Path('artifacts/evaluation/rook-related-resume221-v1/learning/physical-001/prompt.txt').read_text().split('FROZEN FRONTIER\n')[0]
renderer=transport.render_learning_discovery_prompt
transport.render_learning_discovery_prompt=lambda r:old+'FROZEN FRONTIER\n'+json.dumps(r.model_dump(mode='json'),indent=2,sort_keys=True)
baseline=LearningDiscoveryOutput.model_validate_json((live/'baseline-discovery.json').read_text()) if (live/'baseline-discovery.json').exists() else provider.discover_learning(request)
(live/'baseline-discovery.json').write_text(baseline.model_dump_json(indent=2))
transport.render_learning_discovery_prompt=renderer
saved=live/'physical-002/learning-discovery-response.json'
candidate=LearningDiscoveryOutput.model_validate_json(saved.read_text()) if saved.exists() else provider.discover_learning(request)
(live/'candidate-raw.json').write_text(candidate.model_dump_json(indent=2))
candidate=normalize_learning_discovery(request,candidate)
validate_learning_discovery(request,candidate)
(live/'candidate-discovery.json').write_text(candidate.model_dump_json(indent=2))
print('discovery complete',flush=True)
groups=defaultdict(list)
for r in rows:groups[r['object_id']].append(r)
company=next(k for k,v in objects.items() if v['canonical_name']=='Rook Systems')
for seed in candidate.seeds[:2]:
    selected=set(seed.source_entry_version_ids)
    order=sorted(groups,key=lambda oid:(not any(r['entry_version_id'] in selected for r in groups[oid]),-len(groups[oid]),oid))[:12]
    cases=[]
    for oid in order:
        rr=sorted(groups[oid],key=lambda r:(r['entry_version_id'] not in selected,-r['learning_sequence']))[:8]
        rr.sort(key=lambda r:(r['object_id'],effects[r['formation_effect_id']]['state_version'],r['entry_version_id']))
        cases.append(LearningTrajectory(trajectory_id='case:'+oid,episode_id=oid,access_scope_digest=rr[0]['access_scope_digest'],context_truncated=len(groups[oid])>8,entries=tuple(
            LearningStateEntryVersion(object_id=oid,state_version=effects[r['formation_effect_id']]['state_version'],state_effect_digest=effects[r['formation_effect_id']]['effect_digest'],entry_version_id=r['entry_version_id'],dimension=r['dimension'],statement=r['statement'],source_lineage_ids=tuple(r['basis_evidence_ids'])) for r in rr)))
    owners=list(dict.fromkeys([company,*seed.focus_object_ids,*order]))[:8]
    q=LearningHypothesisRequest(seed_id=f'frozen-candidate-{seed.ordinal}',hypothesis=seed.hypothesis,why_useful=seed.why_useful,trajectories=tuple(sorted(cases,key=lambda c:c.trajectory_id)),owner_candidates=tuple(LearningOwnerCandidate(object_id=o,object_name=objects[o]['canonical_name'],object_kind=objects[o]['object_kind']) for o in owners))
    (live/f'seed-{seed.ordinal}-request.json').write_text(q.model_dump_json(indent=2))
    answer=provider.test_learning_hypothesis(q)
    (live/f'seed-{seed.ordinal}-initial.json').write_text(answer.model_dump_json(indent=2))
    if answer.decision=='search':
        # This packet test exposes no additional history. Explicitly show an empty search result.
        q=q.model_copy(update={'search_rounds':(LearningSearchRound(ordinal=1,questions=answer.search_questions,trajectories=(),result_digest='0'*64),)})
        answer=provider.test_learning_hypothesis(q)
    (live/f'seed-{seed.ordinal}-result.json').write_text(answer.model_dump_json(indent=2))
    if answer.decision=='learned_belief':
        entries={e.entry_version_id:e.statement for t in q.trajectories for e in t.entries}
        assessment=assess_learning_meaning(answer.assessment,observed_statements=entries,related_entry_ids=frozenset(entries),owner_ids=frozenset(owners),operation='add',target_entry_version_id=None,target_owner_id=None)
        (live/f'seed-{seed.ordinal}-assessment.json').write_text(assessment.model_dump_json(indent=2))
    print('tested seed',seed.ordinal,answer.decision,flush=True)
# Negative control: original single-drill text-versus-color question and its recorded search context.
p=Path('artifacts/evaluation/rook-grammar-resume188-v1/learning')
for path in sorted(p.glob('physical-*/prompt.txt')):
    raw=path.read_text()
    if 'FROZEN HYPOTHESIS CONTEXT\n' not in raw:continue
    data=json.loads(raw.split('FROZEN HYPOTHESIS CONTEXT\n')[1])
    if 'color-only' in data['hypothesis'] and data.get('search_rounds'):
        q=LearningHypothesisRequest.model_validate(data,strict=False)
        answer=provider.test_learning_hypothesis(q)
        (live/'single-drill-control.json').write_text(answer.model_dump_json(indent=2))
        print('single-drill control',answer.decision,flush=True)
        break
print('complete',flush=True)
