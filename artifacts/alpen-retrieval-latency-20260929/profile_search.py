import json,sys,time,hashlib
from pathlib import Path
import psycopg
from fyralis.foundation import PrincipalContext,TenantId
from fyralis.retrieval import PostgresRetrieval, SearchRequest
from fyralis.retrieval.query import COMPILER_VERSION
bundle=Path(sys.argv[1]);ordinal=int(sys.argv[2]);output=Path(sys.argv[3])
bid=json.loads((bundle/f'batch-{ordinal:04d}'/'result.json').read_text())['batch']['batch_id']
database='fyralis_alpen_'+bundle.name.replace('main-continuation-','main_continuation_').replace('-','_')
compiler=sys.argv[4] if len(sys.argv)>4 else COMPILER_VERSION
queries=[]
class Cursor(psycopg.Cursor):
 def execute(self,q,*args,**kwargs):
  queries.append(str(q))
  return super().execute(q,*args,**kwargs)
def connect():return psycopg.connect('postgresql:///'+database,cursor_factory=Cursor,options='-c default_transaction_read_only=on')
with connect() as c:
 saved=c.execute('SELECT request_json,searches_json FROM workflow_assimilation.shared_identity_sessions WHERE tenant_id=%s AND batch_id=%s',('tenant-alpen',bid)).fetchone()
principal=PrincipalContext.model_validate_json(json.dumps(saved[0]['principal']))
request=SearchRequest.model_validate_json(json.dumps(saved[1][0]['request']))
# New diagnostic request, same cutoffs and question; preserved request stays unchanged.
request=request.model_copy(update={'snapshot':request.snapshot.model_copy(update={'compiler_version':compiler})})
retrieval=PostgresRetrieval(connect)
queries.clear();start=time.perf_counter();result=retrieval.search(TenantId('tenant-alpen'),principal,request);elapsed=time.perf_counter()-start
receipts=[p for need in result.information_needs for p in need.program_receipts]
record={'batch':ordinal,'compiler':compiler,'seconds':elapsed,'queries':len(queries),'object_posting_queries':sum('FROM objects.evidence_object_postings AS posting' in q for q in queries),'questions':len(request.questions),'programs':len(receipts),'empty_programs':sum(p.candidate_count==0 for p in receipts),'results':len(result.results.visible_evidence),'object_posting_omission':any('Object posting' in o for o in result.results.retrieval_coverage.omissions)}
record['result_digest']=hashlib.sha256(result.model_dump_json().encode()).hexdigest()
output.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))
