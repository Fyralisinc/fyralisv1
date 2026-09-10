"""Read-only production State Search adapter for the control's requested follow-up."""
import json,hashlib,time
from pathlib import Path
import psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest,LearningSearchRound,ScientificLearningSeedRequest,validate_learning_assessment_references
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent
rec=RecordingTransport(R,limit=4);rec.calls=len(list(R.glob('physical-*')))
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=rec)
app=compose_runtime(lambda:psycopg.connect('postgresql:///fyralis_focus_e2e_control_20260909a',options='-c default_transaction_read_only=on'),provider,scientific_learning_model=provider)
loop=app.scientific_learning_loop
base=LearningHypothesisRequest.model_validate_json((R/'specific-project-request.json').read_text())
questions=tuple(json.loads((R/'specific-project-result.json').read_text())['search_questions'])
source=Path('artifacts/evaluation/focused-learning-e2e-v1')
job=json.loads((source/'worker-result.json').read_text())
principal=PrincipalContext(tenant_id='live-0dbec93b9e9c',principal_id='rook-downstream-worker',policy_version=1,compartments=frozenset())
sr=ScientificLearningSeedRequest(tenant_id=principal.tenant_id,principal=principal,learning_scope='background-learning-v1',snapshot=RetrievalSnapshot.model_validate_json(json.dumps(job['snapshot'])),seed_id=base.seed_id,observed_through_sequence=198,fallback_owner_object_id=job['fallback_owner_object_id'])
focus=tuple(json.loads((source/'call-001-discover_learning-result.json').read_text())['seeds'][0]['focus_object_ids'])
states=tuple(app.object_states.search(sr.tenant_id,principal,sr.snapshot,q,seed_object_ids=focus,max_objects=4,max_entries=8,max_characters=8000) for q in questions)
ids=tuple(dict.fromkeys(e.entry_version_id for s in states for e in (*(h.entry for h in s.discovered_entries),*(e for t in s.targets if t.current is not None for e in t.current.active_entries)) if e.formation_mode=='observed'))[:12]
with app.scientific_learning_loop._connect() as c:
 allowed={x[0] for x in c.execute('SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND entry_version_id=ANY(%s) AND learning_sequence<=%s',(str(sr.tenant_id),list(ids),198)).fetchall()}
ids=tuple(i for i in ids if i in allowed)
trajectories=loop._load_trajectories(sr,ids,focus) if ids else ()
search=LearningSearchRound(ordinal=1,questions=questions,trajectories=trajectories,result_digest=hashlib.sha256(json.dumps([t.model_dump(mode='json') for t in trajectories],sort_keys=True).encode()).hexdigest())
request=loop._merge_search_trajectories(base,search)
owners,active=loop._owners_and_active(sr,base.seed_id,focus,request.trajectories)
request=request.model_copy(update={'owner_candidates':owners,'active_synthesized_entries':active})
(R/'specific-project-search.json').write_text(search.model_dump_json(indent=2))
(R/'specific-project-followup-request.json').write_text(request.model_dump_json(indent=2))
start=time.monotonic();out=provider.test_learning_hypothesis(request)
(R/'specific-project-followup-result.json').write_text(out.model_dump_json(indent=2))
validate_learning_assessment_references(request,out)
summary={'decision':out.decision,'owner':out.assessment.owner_object_id if out.assessment else None,'seconds':time.monotonic()-start,'search_questions':len(questions),'adapter':'Production State Search and history readers, read-only DB; no production seed/Search journaling or publication.'}
if out.assessment and out.decision=='learned_belief':
 observed={e.entry_version_id:e.statement for t in request.trajectories for e in t.entries}
 a=assess_learning_meaning(out.assessment,observed_statements=observed,related_entry_ids=frozenset(observed)|frozenset(e.entry_version_id for e in active),owner_ids=frozenset(o.object_id for o in owners),operation='add')
 summary['assessment']={'rejection_reasons':a.rejection_reasons,'grounding_cases':a.assessed_grounding_case_count}
(R/'specific-project-followup-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
