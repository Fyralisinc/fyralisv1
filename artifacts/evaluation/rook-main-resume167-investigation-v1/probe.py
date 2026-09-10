import json
import psycopg
from fyralis.foundation import PrincipalContext
from fyralis.retrieval.postgres import PostgresRetrieval
from fyralis.retrieval.types import RetrievalSnapshot
from fyralis.semantic_loop.runtime import ObjectLocalStateSnapshot, _referenced_state_recall_evidence_ids, MAX_REFERENCED_STATE_RECALL_EVIDENCE, MAX_REFERENCED_STATE_RECALL_CHARACTERS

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
chosen=set(); chars=0; hydrated=0; omitted=0
# Reproduce the hydration calls preceding the failing helper, without model or writes.
for hit in s.discovered_entries:
 basis=tuple(dict.fromkeys((*(hit.entry.full_support_evidence_ids if not hit.is_current else ()),*hit.neighboring_evidence_ids)))
 if not basis:continue
 if len(chosen|set(basis))>MAX_REFERENCED_STATE_RECALL_EVIDENCE:omitted+=1;continue
 h=r.hydrate_evidence(p.tenant_id,p,snapshot,basis)
 cost=sum(len(x.content) for x in h.evidence)
 if chars+cost>MAX_REFERENCED_STATE_RECALL_CHARACTERS:omitted+=1;continue
 chosen.update(basis);chars+=cost;hydrated+=1
print('preceding_hydration',dict(successful_hits=hydrated,omitted_hits=omitted,unique_evidence=len(chosen),characters=chars))
affected=[t for t in s.targets if t.write_scope in {'affected_existing','referenced_close_only'} and t.current]
ids=tuple(dict.fromkeys(e for t in affected for entry in t.current.active_entries for e in entry.full_support_evidence_ids))
print('affected',dict(objects=len(affected),entries=sum(len(t.current.active_entries) for t in affected),unique_evidence=len(ids),limit=MAX_REFERENCED_STATE_RECALL_EVIDENCE))
print('per_object',[dict(name=t.canonical_name,entries=len(t.current.active_entries),evidence=len({e for entry in t.current.active_entries for e in entry.full_support_evidence_ids})) for t in affected])
try:_referenced_state_recall_evidence_ids(s)
except Exception as e:print('reproduced_exception',type(e).__name__,str(e))
h=r.hydrate_evidence(p.tenant_id,p,snapshot,ids)
print('all_referenced_evidence_readable',len(h.evidence),'characters',sum(len(x.content) for x in h.evidence))
