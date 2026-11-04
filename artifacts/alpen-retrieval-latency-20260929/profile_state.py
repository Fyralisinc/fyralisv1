import hashlib, json, sys, time
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.foundation import TenantId, EvidenceId, PrincipalContext
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapRequest, BootstrapMode, RetrievalBudget, RetrievalSnapshot, ContextBundle
from fyralis.semantic_loop import SemanticExecutionConfig, RunCapability

bundle=Path(sys.argv[1]); ordinal=int(sys.argv[2]); output=Path(sys.argv[3])
bid=json.loads((bundle/f'batch-{ordinal:04d}'/'result.json').read_text())['batch']['batch_id']
database='fyralis_alpen_'+bundle.name.replace('main-continuation-', 'main_continuation_').replace('-','_')
counts={'queries':0,'sql_seconds':0.0}
class Cursor(psycopg.Cursor):
 def execute(self,*args,**kwargs):
  t=time.perf_counter()
  try: return super().execute(*args,**kwargs)
  finally:
   counts['queries']+=1; counts['sql_seconds']+=time.perf_counter()-t

def connect(): return psycopg.connect('postgresql:///'+database,cursor_factory=Cursor, options='-c default_transaction_read_only=on')
with connect() as con:
 with con.cursor(row_factory=dict_row) as c:
  c.execute('SELECT request_json AS request,snapshot_json AS snapshot,lookups_json AS lookups,searches_json AS searches,recovery_json AS recovery FROM workflow_assimilation.shared_identity_sessions WHERE tenant_id=%s AND batch_id=%s',('tenant-alpen',bid))
  saved=c.fetchone()
config=SemanticExecutionConfig.model_validate_json(json.dumps(saved['request']['config']))
principal=PrincipalContext.model_validate_json(json.dumps(saved['request']['principal']))
model=CodexCliProvider(CodexCliConfig(model='gpt-6-sol',reasoning_effort='high',timeout_seconds=1200))
def forbidden(*args,**kwargs): raise AssertionError('No provider calls in read-only profile')
model._run_structured_stage=forbidden
app=compose_runtime(connect,model,identity_model=model,semantic_config=config,normal_write_capabilities=frozenset({RunCapability.SEARCH,RunCapability.OBJECT_STATE,RunCapability.GOAL}))
runner=SharedIdentityBatchRunner(app,model,config)
sources=tuple(EvidenceId(x) for x in saved['request']['sources'])
snapshot=RetrievalSnapshot.model_validate_json(json.dumps(saved['snapshot']))
bootstrap=BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=snapshot.scope_id,trigger_evidence_ids=sources,budget=RetrievalBudget(max_results=10,max_characters=config.bootstrap_max_characters))
session=_BatchSession(runner,principal,sources,bid,bootstrap,snapshot,saved)
session.save_recovery=lambda: None
session.searches=[];session.goal_lookups=();session.retained_state_entry_handles=[]
context_file=Path(f'/tmp/alpen-profile-context-{ordinal}.json')
if context_file.exists():
 session._bootstrap_context=ContextBundle.model_validate_json(context_file.read_text())
else:
 session.request()
 context_file.write_text(session._bootstrap_context.model_dump_json())
counts.update(queries=0,sql_seconds=0.0)
t=time.perf_counter();turn=session.turn();elapsed=time.perf_counter()-t
payload=turn.model_dump(mode='json')
# Compare all projected fields; compiler version is the intentional Search contract change.
def strip_compiler(v):
 if isinstance(v,dict): return {k:strip_compiler(x) for k,x in v.items() if k!='compiler_version'}
 if isinstance(v,list): return [strip_compiler(x) for x in v]
 return v
record={'batch':ordinal,'seconds':elapsed,**counts,'turn_digest':hashlib.sha256(json.dumps(strip_compiler(payload),sort_keys=True).encode()).hexdigest(),'state_owners':len(turn.object_local_states),'retained':len(session.retained_state_entry_handles)}
output.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))
