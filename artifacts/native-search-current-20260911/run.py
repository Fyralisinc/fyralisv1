"""Bounded live native Search qualification through current application reconciliation."""
from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess
import traceback
import psycopg
from psycopg import sql
import fixture
from fyralis.app import compose_runtime
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _run_process

root=Path(__file__).resolve().parent / ('live-' + datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ'))
root.mkdir()
case='setup'; count=0; events=[]
def write(name,data):
    p=root/name;p.write_text(json.dumps(data,indent=2,default=str));p.chmod(0o600)
def append(name,data):
    p=root/name
    with p.open('a') as f:f.write(json.dumps(data,default=str)+'\n')
    p.chmod(0o600)
def event(value):
    events.append(value);append('mcp-events.jsonl',{'case':case,**value})
    print(json.dumps({'case':case,**{k:v for k,v in value.items() if k in ('event','questions','new_result_count','error_code')}}),flush=True)
def progress(value):append('provider-progress.jsonl',{'case':case,**value})
def run_process(command,prompt,workspace,timeout,environment):
    global count
    count+=1
    if count>5:raise RuntimeError('Live session cap reached')
    write(f'{case}-provider-input.json',{'prompt':prompt,'schema':json.loads(Path(command[command.index('--output-schema')+1]).read_text())})
    result=_run_process(command,prompt,workspace,timeout,child_environment=environment,diagnostic_sink=progress)
    response=Path(command[command.index('--output-last-message')+1])
    if response.exists():write(f'{case}-provider-output.json',json.loads(response.read_text()))
    return result

def snapshot(url):
    with psycopg.connect(url) as c:
        names=c.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_type='BASE TABLE' AND table_schema IN ('evidence','objects','semantic_runs') ORDER BY 1,2").fetchall()
        return {schema+'.'+name:[row[0] for row in c.execute(sql.SQL('SELECT row_to_json(t)::text FROM {}.{} t ORDER BY row_to_json(t)::text').format(sql.Identifier(schema),sql.Identifier(name))).fetchall()] for schema,name in names}

source=Path('src/fyralis')
write('provenance.json',{'base_main':subprocess.check_output(['git','rev-parse','main'],text=True).strip(),'branch':subprocess.check_output(['git','branch','--show-current'],text=True).strip(),'model':'gpt-5.6-sol','effort':'medium','timeout_seconds':240,'maximum_sessions':5,'assay_instructions':False,'runtime_hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(source.rglob('*.py'))}})
db,url=fixture._create_database('postgresql:///postgres')
data=fixture._seed(url,datetime.now(UTC));rows=[]
write('database.json',{'name':db,'retained':True})
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=240),tool_runner=run_process,mcp_event_sink=event,mcp_tool_result_sink=lambda v:append('mcp-results.jsonl',{'case':case,**v}))
try:
    for index in (1,2,3,4,5):
        case=f'case-{index}'
        if index==5:fixture._seed_lifecycle(data)
        request=fixture._request(data,case,index)
        app=compose_runtime(data['connect'],provider,clock=data['clock'],semantic_config=request.config,belief_reconciliation_model=provider)
        write(f'{case}-request.json',{'request':request.model_dump(mode='json'),'prompt_version':request.config.prompt_version,'protocol_version':request.config.protocol_version})
        before=snapshot(url);before_calls=count
        outcome=app.semantic_loop.run(request)
        after=snapshot(url);replay_calls=count;event_count=len(events)
        replayed=app.semantic_loop.run(request)
        replay_after=snapshot(url)
        row={'case':case,'outcome':outcome.model_dump(mode='json'),'sessions':count-before_calls,'replay':{'replayed':replayed.replayed,'unchanged':after==replay_after,'extra_sessions':count-replay_calls,'extra_events':len(events)-event_count},'new_state_versions':[json.loads(s) for s in after['semantic_runs.object_local_state_entry_versions'] if s not in before['semantic_runs.object_local_state_entry_versions']],'new_investigations':[json.loads(s) for s in after['semantic_runs.investigations'] if s not in before['semantic_runs.investigations']]}
        rows.append(row);write(f'{case}-result.json',row)
        print(json.dumps({'case':case,'disposition':outcome.disposition,'searches':outcome.searches,'sessions':count-before_calls}),flush=True)
    write('receipt.json',{'status':'complete_requires_semantic_review','database':db,'sessions':count,'cases':rows})
except Exception as e:
    write('failed-receipt.json',{'database':db,'sessions':count,'error_type':type(e).__name__,'error':str(e),'traceback':traceback.format_exc(),'completed':rows})
    raise
finally:
    dump=subprocess.run(['pg_dump','--no-owner','--no-privileges',url],capture_output=True)
    if dump.returncode==0:(root/'database.sql').write_bytes(dump.stdout)
print(root,flush=True)
