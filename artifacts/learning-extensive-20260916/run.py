import json, hashlib, subprocess, uuid, time, traceback
from pathlib import Path
from datetime import datetime, UTC
import psycopg
from psycopg import sql
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext, RunId, FrozenClock, ObjectId
from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.providers.codex_cli import _run_process
from fyralis.retrieval import PostgresRetrieval,BootstrapRequest,BootstrapMode
from fyralis.semantic_loop.scientific_learning import ScientificLearningFrontierRequest,ScientificLearningSeedRequest
from scripts.migrate import apply_migrations
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
SOURCE='fyralis_rook_demo_session_db877fed14'
def save(p,v):p.write_text(json.dumps(v,indent=2,default=str)+'\n')
def fingerprint(db):
 with psycopg.connect('postgresql:///'+db,options='-c default_transaction_read_only=on') as c:
  out={}
  for schema,table in c.execute("select schemaname,tablename from pg_tables where schemaname not in ('pg_catalog','information_schema') order by 1,2").fetchall():
   rows=[r[0] for r in c.execute(sql.SQL('select to_jsonb(t) from {} t order by to_jsonb(t)::text').format(sql.Identifier(schema,table)))]
   out[schema+'.'+table]={'count':len(rows),'sha256':hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest()}
  return out

def clone(source=None):
 db='fyralis_learning_eval_'+uuid.uuid4().hex[:10]
 with psycopg.connect('postgresql:///postgres',autocommit=True) as c:
  c.execute(sql.SQL('create database {}').format(sql.Identifier(db)))
 if source:
  # Plain SQL preserves all source rows without altering source connections.
  dump=subprocess.run(['pg_dump','--no-owner','--no-acl','--dbname',source],check=True,capture_output=True)
  subprocess.run(['psql','-X','-v','ON_ERROR_STOP=1','-q','-d',db],input=dump.stdout,check=True,capture_output=True)
 with psycopg.connect('postgresql:///'+db) as c:apply_migrations(c)
 return db

def run_case(db,scope,name,viewer,owner,cutoff,direction=None,start=0):
 out=BASE/name;out.mkdir()
 connect=lambda:psycopg.connect('postgresql:///'+db)
 now=datetime.now(UTC)
 snapshot=PostgresRetrieval(connect).bootstrap(viewer.tenant_id,viewer,BootstrapRequest(mode=BootstrapMode.ANSWER,scope_id=RunId(name),question='Company understanding')).snapshot
 if start:
  with connect() as c:c.execute('insert into semantic_runs.learning_checkpoints (tenant_id,learning_scope,access_scope_digest,last_processed_learning_sequence,updated_at) values (%s,%s,%s,%s,%s)',(str(viewer.tenant_id),scope,snapshot.access_scope_digest,start,now))
 frontier=ScientificLearningFrontierRequest(tenant_id=viewer.tenant_id,learning_run_id=RunId(name),learning_scope=scope,principal=viewer,observed_through_sequence=cutoff,max_meaningful_transitions=64)
 seed=ScientificLearningSeedRequest(tenant_id=viewer.tenant_id,learning_scope=scope,principal=viewer,snapshot=snapshot,observed_through_sequence=cutoff,fallback_owner_object_id=ObjectId(owner))
 save(out/'config.json',dict(database=db,frontier=frontier.model_dump(mode='json'),seed=seed.model_dump(mode='json'),direction=direction))
 calls=0
 def event(file,value):
  with (out/file).open('a') as f:f.write(json.dumps(value,default=str)+'\n')
 def runner(command,prompt,workspace,timeout,environment=None):
  nonlocal calls
  budget=json.loads((BASE/'budget.json').read_text());assert budget['calls']<8 and calls<1,'Physical call cap exhausted'
  budget['calls']+=1;save(BASE/'budget.json',budget);calls+=1
  if direction:prompt+='\nDIRECTED DIAGNOSTIC CONTROL\n'+direction
  save(out/'input.json',dict(prompt=prompt,schema=json.loads(Path(command[command.index('--output-schema')+1]).read_text())))
  try:return _run_process(command,prompt,workspace,timeout,child_environment=environment,diagnostic_sink=lambda v:event('progress.jsonl',v))
  finally:
   p=Path(command[command.index('--output-last-message')+1]);save(out/'output.json',{'raw':p.read_text() if p.exists() else None})
 provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=480),tool_runner=runner,runner=runner,mcp_event_sink=lambda v:event('mcp.jsonl',v),mcp_tool_result_sink=lambda v:event('tools.jsonl',v))
 loop=compose_runtime(connect,provider,clock=FrozenClock(now),scientific_learning_model=provider).scientific_learning_loop
 started=time.monotonic();ok=False
 try:
  result=loop.run_pass_with_tools(frontier,seed);save(out/'result.json',result.model_dump(mode='json'))
  before=fingerprint(db);prior_calls=calls;replay=loop.run_pass_with_tools(frontier,seed)
  assert replay.replayed and calls==prior_calls and fingerprint(db)==before
  save(out/'replay.json',{'additional_calls':calls-prior_calls,'unchanged':True});ok=True
 except Exception as e:
  save(out/'failure.json',dict(type=type(e).__name__,message=str(e),traceback=traceback.format_exc()))
 finally:
  save(out/'timing.json',{'seconds':time.monotonic()-started,'calls':calls})
  with connect() as c:
   for table in ['learning_batches','learning_seeds','learning_pending_work','searches','object_local_state_entry_versions']:
    save(out/(table+'.json'),[r[0] for r in c.execute(sql.SQL('select to_jsonb(t) from semantic_runs.{} t').format(sql.Identifier(table)))])
 print(name,'completed' if ok else 'FAILED',round(time.monotonic()-started,1),flush=True)
 return ok

def main():
 assert not (BASE/'budget.json').exists(),'Use retained receipts; do not restart campaign'
 # Freeze exact current-main runtime, including prompts, before paying for calls.
 hashes={}
 for p in subprocess.check_output(['git','ls-files','src','migrations'],text=True).splitlines():
  data=(ROOT/p).read_bytes();assert data==subprocess.check_output(['git','show','main:'+p]),p
  hashes[p]=hashlib.sha256(data).hexdigest()
 save(BASE/'provenance.json',{'main':subprocess.check_output(['git','rev-parse','main'],text=True).strip(),'hashes':hashes,'model':'gpt-5.6-sol','effort':'medium'})
 before=fingerprint(SOURCE);save(BASE/'source-before.json',before)
 if (BASE/'databases.json').exists():
  existing=json.loads((BASE/'databases.json').read_text());auto=existing['autonomous'];control=existing['employee_control'];sparse=existing['sparse']
 else:
  auto=clone(SOURCE);control=clone(auto);sparse=clone()
 save(BASE/'databases.json',dict(source=SOURCE,autonomous=auto,employee_control=control,sparse=sparse))
 viewer=PrincipalContext.model_validate_json(json.dumps(dict(tenant_id='rook-shared48',principal_id='object-test',compartments=[],policy_version=1)))
 with psycopg.connect('postgresql:///'+auto) as c:
  owner=c.execute("select object_id from objects.objects where canonical_name='Rook Systems'").fetchone()[0]
  cutoff=c.execute("select max(learning_sequence) from semantic_runs.object_local_state_entry_versions where formation_mode='observed' and access_scope_digest=%s",(PostgresRetrieval(lambda:psycopg.connect('postgresql:///'+auto)).bootstrap(viewer.tenant_id,viewer,BootstrapRequest(mode=BootstrapMode.ANSWER,scope_id=RunId('eval-cutoff'),question='Company')).snapshot.access_scope_digest,)).fetchone()[0]
 save(BASE/'budget.json',{'calls':0,'cap':8})
 for i in range(1,7):
  if not run_case(auto,'extensive-autonomous-20260916','autonomous-'+str(i),viewer,owner,cutoff):break
 run_case(control,'extensive-employee-control-20260916','employee-control',viewer,owner,cutoff,direction='Investigate employee evolution where supported by the issued material. Use State-history Search to discover relevant project-owned history when needed. Distinguish technical contributions, formal ownership, temporary coverage and their dated boundaries. Do not infer personality or invent a finding from sparse evidence.',start=180)
 from tests.providers.unified_learning_fixture import LearningFixture
 f=LearningFixture(lambda:psycopg.connect('postgresql:///'+sparse),datetime.now(UTC),sparse=True)
 with psycopg.connect('postgresql:///'+sparse) as c:sc=c.execute("select max(learning_sequence) from semantic_runs.object_local_state_entry_versions where formation_mode='observed'").fetchone()[0]
 run_case(sparse,'extensive-sparse-20260916','sparse-control',f.viewer,str(f.company.object_id),sc)
 after=fingerprint(SOURCE);save(BASE/'source-after.json',after);assert after==before
 save(BASE/'complete.json',{'source_unchanged':True,'calls':json.loads((BASE/'budget.json').read_text())['calls']})
if __name__=='__main__':main()
