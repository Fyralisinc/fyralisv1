import json
from pathlib import Path
import psycopg
from fyralis.foundation import PrincipalContext, EvidenceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.retrieval.types import RetrievalSnapshot
from fyralis.semantic_loop.runtime import ObjectLocalStateSnapshot, _ExecutionState, _object_local_state_contexts, _required_state_review_entry_handles
from tests.semantic_loop.test_runtime_repair_projection import _request

def connect():
 return psycopg.connect('postgresql:///fyralis_rook_state183_29c029d0db',options='-c default_transaction_read_only=on')
run='assimilation-batch:27d6307fa2492cbf751a7dc75284c8d4:1'
with connect() as c:
 d=c.execute('select object_state_context from semantic_runs.runs where semantic_run_id=%s',(run,)).fetchone()[0]
 snap=c.execute('select retrieval_snapshot from workflow_assimilation.batch_attempts where semantic_run_id=%s',(run,)).fetchone()[0]
s=ObjectLocalStateSnapshot.model_validate_json(json.dumps(d))
snapshot=RetrievalSnapshot.model_validate_json(json.dumps(snap))
p=PrincipalContext.model_validate_json(json.dumps(dict(tenant_id='live-0dbec93b9e9c',principal_id='rook-downstream-worker',compartments=['security'],policy_version=1)))
r=PostgresRetrieval(connect)
rows=[json.loads(x) for x in Path('artifacts/evaluation/rook-state-first-resume183-v1/run/ingestion.jsonl').read_text().splitlines()][-1:]
context=r.bootstrap(p.tenant_id,p,BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=snapshot.scope_id,snapshot=snapshot,trigger_evidence_ids=tuple(EvidenceId(x['evidence_id']) for x in rows)))
request=_request(p.tenant_id,p,context)
state=_ExecutionState(exposure=r.expose(p.tenant_id,p,context),context=context,object_state_snapshot=s)

from fyralis.semantic_loop.runtime import _admission_context
from fyralis.semantic_loop import TrustedAdmission
from fyralis.semantic_loop.tools import InvestigateCall
from fyralis.foundation import RunHandle, HandleKind
from fyralis.evidence import EvidenceLedger
from fyralis.objects import ObjectRegistry
admission=_admission_context(request,state,tuple(x.handle for x in context.visible_evidence))
evidence=EvidenceLedger(connect)
binder=TrustedAdmission(evidence,ObjectRegistry(connect,evidence))
results=[]
for path in sorted(Path('artifacts/evaluation/rook-state-first-resume183-v1/run').glob('physical-*'))[1:]:
 raw=json.loads((path/'semantic-turn-response.json').read_text())['calls'][0]
 raw.pop('tool')
 raw['focus_objects']=tuple(RunHandle(kind=HandleKind.OBJECT,token=x) for x in raw['focus_objects'])
 raw['seed_evidence_handles']=tuple(RunHandle(kind=HandleKind.EVIDENCE,token=x) for x in raw['seed_evidence_handles'])
 call=InvestigateCall(**raw)
 effects=binder.bind_investigations((call,),admission)
 assert len(effects)==1
 results.append(dict(attempt=path.name,accepted=True))
 # Removing native-author authority must still reject a named author who is not bound.
 if path.name=='physical-002':
  stripped=admission.model_copy(update={'evidence':tuple(x.model_copy(update={'author_object_id':None}) for x in admission.evidence)})
  try:binder.bind_investigations((call,),stripped)
  except Exception as error:
   assert 'person_identity_not_authorized' in str(error),str(error)
   results.append(dict(control='author authority removed',rejected=str(error)))
  else:raise AssertionError('Unauthorised person admitted')
print(json.dumps(results,indent=2))
