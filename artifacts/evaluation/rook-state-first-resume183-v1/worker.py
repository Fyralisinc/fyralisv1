import json,os,time
from datetime import datetime
from pathlib import Path
import psycopg
from fyralis.app.companyyear import CompanyYearCorpusExecutor,CorpusExecutionConfig,MutableCorpusClock
from fyralis.foundation import PrincipalContext,PrincipalId,TenantId,ObjectId
from fyralis.providers import CodexCliConfig,CodexCliProvider,OpenAIEmbeddingTransport
from scripts.run_changing_company_story import RecordingTransport,append
from scripts.run_rook_demo import Embeddings
run=Path('artifacts/evaluation/rook-state-first-resume183-v1/run')
out=Path('artifacts/evaluation/rook-state-first-resume183-v1/learning');out.mkdir(exist_ok=True)
for line in Path('../fyralisv1/.env.openai').read_text().splitlines():
 k,sep,v=line.strip().removeprefix('export ').partition('=')
 if sep and k.strip()=='OPENAI_API_KEY':os.environ[k.strip()]=v.strip().strip('\"').strip("'")
from repair_config import RepairConfig
CorpusExecutionConfig=RepairConfig
frozen=json.loads((run/'frozen.json').read_text())
connect=lambda:psycopg.connect('postgresql:///'+frozen['database'])
from fyralis.providers.codex_cli import CodexCliTimeout
class TimeoutRetryTransport(RecordingTransport):
 def __call__(self,command,prompt,workspace,timeout):
  for attempt in range(3):
   try:return super().__call__(command,prompt,workspace,timeout)
   except CodexCliTimeout:
    append(out/'timeout-retries.jsonl',dict(attempt=attempt+1,physical_calls=self.calls,retrying=attempt<2))
    if attempt==2:raise
transport=TimeoutRetryTransport(out,limit=114)
transport.calls=len(list(out.glob('physical-*')))
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=transport)
clock=MutableCorpusClock(datetime.fromisoformat('2026-07-01T08:00:00Z'))
executor=CompanyYearCorpusExecutor.compose(connect,config=CorpusExecutionConfig.model_validate(frozen['config']),clock=clock,model=provider,scientific_learning_model=provider,state_embedding_transport=Embeddings(out,235,OpenAIEmbeddingTransport()))
previous=None
existing_receipts=set(run.glob('receipt-*.json'))
while True:
 if not (run/'cursor.json').exists():
  if set(run.glob('receipt-*.json'))-existing_receipts:break
  time.sleep(5);continue
 state=json.loads((run/'cursor.json').read_text())['state'];clock.advance_to(datetime.fromisoformat(state['updated_at']))
 principal=PrincipalContext(tenant_id=TenantId(state['tenant_id']),principal_id=PrincipalId('rook-downstream-worker'),compartments=frozenset(state['worker_compartments']),policy_version=1)
 with connect() as c:
  owners=c.execute("SELECT object_id FROM objects.objects WHERE tenant_id=%s AND canonical_name='Rook Systems' AND object_kind='organization'",(state['tenant_id'],)).fetchall()
 if len(owners)!=1:raise RuntimeError('Expected unique registered company fallback')
 result=executor.application.learning_worker.run_once(principal,fallback_owner_object_id=ObjectId(owners[0][0]))
 if result!=previous:
  append(out/'worker-events.jsonl',dict(observed_at=datetime.now().astimezone().isoformat(),result=result));print(json.dumps(result,default=str),flush=True);previous=result
 if set(run.glob('receipt-*.json'))-existing_receipts:break
 time.sleep(5)
(out/'worker-final-v3.json').write_text(json.dumps(dict(last_result=previous,physical_calls=transport.calls,embedding_calls=len(list(out.glob('embedding-*.json')))),indent=2,default=str)+'\n')
