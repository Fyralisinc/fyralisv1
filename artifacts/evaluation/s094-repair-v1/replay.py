import json
from pathlib import Path
import psycopg
from fyralis.foundation import PrincipalContext, EvidenceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.retrieval.types import RetrievalSnapshot
from fyralis.semantic_loop.runtime import ObjectLocalStateSnapshot, _ExecutionState, _object_local_state_contexts, _required_state_review_entry_handles
from tests.semantic_loop.test_runtime_repair_projection import _request

def connect():
 return psycopg.connect('postgresql:///fyralis_rook_grammar188_470618fe2c',options='-c default_transaction_read_only=on')
run='assimilation-batch:2b4332724eeef06c4613797b1c1bacab:1'
with connect() as c:
 d=c.execute('select object_state_context from semantic_runs.runs where semantic_run_id=%s',(run,)).fetchone()[0]
 snap=c.execute('select retrieval_snapshot from workflow_assimilation.batch_attempts where semantic_run_id=%s',(run,)).fetchone()[0]
s=ObjectLocalStateSnapshot.model_validate_json(json.dumps(d))
snapshot=RetrievalSnapshot.model_validate_json(json.dumps(snap))
p=PrincipalContext.model_validate_json(json.dumps(dict(tenant_id='live-0dbec93b9e9c',principal_id='rook-downstream-worker',compartments=['security'],policy_version=1)))
r=PostgresRetrieval(connect)
rows=[json.loads(x) for x in Path('artifacts/evaluation/rook-grammar-resume188-v1/run/ingestion.jsonl').read_text().splitlines()][-1:]
context=r.bootstrap(p.tenant_id,p,BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=snapshot.scope_id,snapshot=snapshot,trigger_evidence_ids=tuple(EvidenceId(x['evidence_id']) for x in rows)))
request=_request(p.tenant_id,p,context)
state=_ExecutionState(exposure=r.expose(p.tenant_id,p,context),context=context,object_state_snapshot=s)


from fyralis.semantic_loop.runtime import _admission_context, _object_state_formation_context
from fyralis.semantic_loop import TrustedAdmission, SemanticLoop, SemanticTurnResponse
from fyralis.evidence import EvidenceLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import _parse_transport_response
admission=_admission_context(request,state,tuple(x.handle for x in context.visible_evidence))
evidence=EvidenceLedger(connect)
binder=TrustedAdmission(evidence,ObjectRegistry(connect,evidence))
loop=SemanticLoop(None,r,r,binder,None,None)
turn=loop._turn_request(request,state)
admission=_admission_context(request,state,tuple(turn.model_evidence_handles))
formation=_object_state_formation_context(request,state,turn,admission)
def convert(x,key=''):
 if isinstance(x,list):return [convert(v,key) for v in x]
 if isinstance(x,dict):return {k:convert(v,k) for k,v in x.items()}
 if isinstance(x,str):
  if key=='entry':return dict(token=x)
  if key in {'object','focus_objects'}:return dict(kind='object',token=x)
  if key in {'basis_evidence_handles','evidence_handles','seed_evidence_handles','reconsidered_evidence_handles'}:return dict(kind='evidence',token=x)
  if key=='investigation':return dict(token=x)
 return x

raw=json.loads(Path('artifacts/evaluation/rook-grammar-resume188-v1/run/physical-018/semantic-turn-response.json').read_text())
response=SemanticTurnResponse.model_validate_json(json.dumps(convert(raw)))
effects=binder.bind_object_states((response.calls[0],),admission,s,formation)
assert len(effects)==1
print('Original S094 two-revision State call admitted read-only:',len(effects),'Object effect')
print('No provider calls or database writes; original snapshot and security principal retained.')
