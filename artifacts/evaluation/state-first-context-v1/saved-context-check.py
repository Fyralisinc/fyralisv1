import json
from pathlib import Path
import psycopg
from fyralis.foundation import PrincipalContext, EvidenceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.retrieval.types import RetrievalSnapshot
from fyralis.semantic_loop.runtime import ObjectLocalStateSnapshot, _ExecutionState, _object_local_state_contexts, _required_state_review_entry_handles
from tests.semantic_loop.test_runtime_repair_projection import _request

def connect():
 return psycopg.connect('postgresql:///fyralis_rook_main167_d8308960d8',options='-c default_transaction_read_only=on')
run='assimilation-batch:706516ccacc9463e819f936f4145654e:1'
with connect() as c:
 d=c.execute('select object_state_context from semantic_runs.runs where semantic_run_id=%s',(run,)).fetchone()[0]
 snap=c.execute('select retrieval_snapshot from workflow_assimilation.batch_attempts where semantic_run_id=%s',(run,)).fetchone()[0]
s=ObjectLocalStateSnapshot.model_validate_json(json.dumps(d))
snapshot=RetrievalSnapshot.model_validate_json(json.dumps(snap))
p=PrincipalContext.model_validate_json(json.dumps(dict(tenant_id='live-0dbec93b9e9c',principal_id='rook-downstream-worker',compartments=[],policy_version=1)))
r=PostgresRetrieval(connect)
rows=[json.loads(x) for x in Path('artifacts/evaluation/rook-main-resume167-v1/run/ingestion.jsonl').read_text().splitlines()][-5:]
context=r.bootstrap(p.tenant_id,p,BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=snapshot.scope_id,snapshot=snapshot,trigger_evidence_ids=tuple(EvidenceId(x['evidence_id']) for x in rows)))
request=_request(p.tenant_id,p,context)
state=_ExecutionState(exposure=r.expose(p.tenant_id,p,context),context=context,object_state_snapshot=s)
contexts=_object_local_state_contexts(request,state)
reviews=_required_state_review_entry_handles(contexts,frozenset(context.trigger.evidence_handles))
print(json.dumps(dict(check='saved context projection only; no model, journal writes, or live assimilation',evidence_bodies=len(context.visible_evidence),state_entries=sum(len(x.entries) for x in contexts),related_entries=sum(len(x.entries) for x in contexts if x.write_scope=='affected_existing'),required_reviews=len(reviews)),indent=2))
assert sum(len(x.entries) for x in contexts if x.write_scope=='affected_existing') == 38
assert not reviews
