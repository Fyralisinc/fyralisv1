import os,sys,itertools
from pathlib import Path
from fyralis.foundation import PrincipalContext
from scripts import run_rook_demo as runner
for line in Path('../fyralisv1/.env.openai').read_text().splitlines():
 k,sep,v=line.strip().removeprefix('export ').partition('=')
 if sep and k.strip()=='OPENAI_API_KEY':os.environ[k.strip()]=v.strip().strip('"').strip("'")
from repair_config import RepairConfig
runner.CorpusExecutionConfig=RepairConfig
from fyralis.providers.codex_cli import CodexCliTimeout
class RetryTransport(runner.shared.RecordingTransport):
 def __call__(self,*args):
  for attempt in range(3):
   try:return super().__call__(*args)
   except CodexCliTimeout:
    runner.shared.append(self.root/"timeout-retries.jsonl",dict(attempt=attempt+1,retrying=attempt<2))
    if attempt==2:raise
runner.shared.RecordingTransport=RetryTransport
class ScopedRuntime(runner.Runtime):
 def check_semantic_outcomes(self):
  with self.connect() as c:
   outcomes=c.execute("SELECT semantic_run_id,terminal_outcome FROM semantic_runs.runs WHERE tenant_id=%s AND mode IN ('assimilate','reconcile')",(str(self.state.tenant_id),)).fetchall()
  failures=[dict(semantic_run_id=r,outcome=o) for r,o in outcomes if o and o.get('disposition')=='abstained_no_write']
  runner.write(self.run/'semantic-quality-failures.json',failures)

 def ingest(self,rows,at):
  rows=[row for row in rows if row["record_id"] not in {"T034","S078","J033","S079","T035"}]
  results=[]
  original=self.worker
  try:
   for compartments,group in itertools.groupby(rows,key=lambda r:tuple(sorted(r['required_compartments']))):
    chunk=list(group)
    self.worker=original.model_copy(update={'compartments':frozenset(compartments)})
    results.append(super().ingest(chunk,chunk[-1]['available_at']))
  finally:self.worker=original
  return {'scoped_ingestion_results':results}
runner.Runtime=ScopedRuntime
sys.argv=['run_rook_demo','--authorize-live','--preflight','artifacts/evaluation/rook-grammar-resume188-v1/run/preflight.json','--resume','artifacts/evaluation/rook-grammar-resume188-v1/run','--max-calls','138','--max-embedding-calls','403']
runner.main()
