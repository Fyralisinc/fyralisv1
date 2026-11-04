import json,psycopg
from pathlib import Path
from fyralis.foundation import TenantId,PrincipalContext,PrincipalId,HandleKind,ObjectId
from fyralis.retrieval import ContextBundle,SearchRequest,PostgresRetrieval
from fyralis.retrieval.types import make_run_handle
from fyralis.semantic_loop import PostgresObjectLocalStateStore
from fyralis.semantic_loop.prompts import compact_search_results
root=Path('artifacts/evaluation/practical-company-story-v1/live-revised-baseline-20260908T160010241608Z')
raw=next(r for r in map(json.loads,(root/'model-calls.jsonl').read_text().splitlines()) if r['event']=='started' and r['ordinal']==25)['request']
initial=ContextBundle.model_validate(raw['context'], strict=False)
def connect():return psycopg.connect('postgresql:///fyralis_practical_story_946840e84578',options='-c default_transaction_read_only=on')
with connect() as c:
 tenant,run,ctx=c.execute("select tenant_id,semantic_run_id,object_state_context from semantic_runs.runs where semantic_run_id like '%KQ3'").fetchone()
 request=c.execute('select request_json from semantic_runs.searches where semantic_run_id=%s',(run,)).fetchone()[0]
principal=PrincipalContext(tenant_id=TenantId(tenant),principal_id=PrincipalId('story-reader-'+run),compartments=frozenset(),policy_version=1)
request=SearchRequest.model_validate(request, strict=False)
result=PostgresRetrieval(connect).search(TenantId(tenant),principal,request)
differences=[{'before':old.model_dump(mode='json'),'search':new.model_dump(mode='json')} for old in initial.resolved_objects for new in result.results.resolved_objects if old.handle==new.handle and old!=new]
try:
 compact_search_results(initial,(result,))
 raise AssertionError('original packet should fail')
except ValueError as e:original_error=str(e)
loaded=PostgresObjectLocalStateStore(connect).load(TenantId(tenant),principal,request.snapshot,tuple(ObjectId(x['object_id']) for x in ctx['targets']))
aliases={make_run_handle(TenantId(tenant),request.snapshot,HandleKind.OBJECT,str(x.object_id)):x.aliases for x in loaded.targets}
fixed=initial.model_copy(update={'resolved_objects':tuple(x.model_copy(update={'aliases':aliases[x.handle]}) if x.handle in aliases else x for x in initial.resolved_objects)})
compact_search_results(fixed,(result,))
out={'original_error':original_error,'conflicting_objects':differences,'after_loader_fix':'same recorded Search compacts successfully','provider_calls':0,'database_read_only':True}
Path('artifacts/evaluation/knowledge-preservation-v1/alias-conflict-reproduction.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
