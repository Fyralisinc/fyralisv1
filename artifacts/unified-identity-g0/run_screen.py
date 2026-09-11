"""Bounded G0 live screen: real provider/gateway/validators, disposable identity and retrieval."""
import hashlib
import json
import subprocess
import traceback
from datetime import UTC,datetime
from pathlib import Path
from time import monotonic

from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.providers.codex_cli import _run_process
from fyralis.objects.discovery import IdentityModelOutput,IdentityModelProposal,IdentityMention
from tests.providers.shared_identity_fixture import SharedFixture

root=Path(__file__).parent/('live-'+datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ'))
root.mkdir()
case='setup'; count=0

def write(name,value):
    p=root/name;p.write_text(json.dumps(value,indent=2,default=str));p.chmod(0o600)
def event(name,value):
    p=root/name
    with p.open('a') as out:out.write(json.dumps({'case':case,**value},default=str)+'\n')
    p.chmod(0o600)
def runner(command,prompt,workspace,timeout,environment=None):
    global count
    count+=1
    if count>9:raise RuntimeError('G0 cap: nine provider sessions')
    stage=Path(command[command.index('--output-schema')+1]).stem
    write(f'{case}-{count}-input.json',{'prompt':prompt,'schema':json.loads(Path(command[command.index('--output-schema')+1]).read_text())})
    result=_run_process(command,prompt,workspace,timeout,child_environment=environment,
                        diagnostic_sink=lambda v:event('progress.jsonl',v))
    output=Path(command[command.index('--output-last-message')+1])
    if output.exists():write(f'{case}-{count}-output.json',{'raw':output.read_text()})
    return result
p=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=240),
    runner=runner,tool_runner=runner,mcp_event_sink=lambda v:event('mcp-events.jsonl',v),
    mcp_tool_result_sink=lambda v:event('tool-results.jsonl',v))
write('provenance.json',{'base':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
    'branch':subprocess.check_output(['git','branch','--show-current'],text=True).strip(),
    'model':p.config.model,'effort':p.config.reasoning_effort,'timeout':240,'cap':9,
    'proof_boundary':'G0 disposable registry and synthetic retrieval; no real persistence or source pipeline',
    'hashes':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [
        Path('src/fyralis/providers/codex_cli.py'),Path('src/fyralis/providers/codex_search_mcp.py'),
        Path('src/fyralis/semantic_loop/belief_reconciliation.py'),Path('tests/providers/shared_identity_fixture.py')]}})
rows=[]
for scenario in ['create','match','uncertain']:
    for arm in ['combined','separate']:
        case=f'{scenario}-{arm}';f=SharedFixture(scenario);before=count;start=monotonic()
        write(case+'-initial.json',{'identity':f.context.model_dump(mode='json'),'turn':f.turn.model_dump(mode='json')})
        print(case+' starting',flush=True)
        try:
            if arm=='combined':
                output=p.reconcile_with_identity(f.turn,f.context,f.search,f.apply,lambda:f.turn)
            else:
                identity=p.identify(f.context)
                proposals=tuple(IdentityModelProposal(**i.model_dump(exclude={'mention'}),
                    mention=IdentityMention(text=i.mention.text,quote=f.context.trigger.text)) for i in identity.proposals)
                f.apply(IdentityModelOutput(proposals=proposals))
                output=p.reconcile_beliefs_with_search(f.turn,f.search,lambda:f.turn)
            compiled=f.compile(output)
            row={'case':case,'status':'compiled','sessions':count-before,'seconds':monotonic()-start,
                 'identity':f.anchored.model_dump(mode='json'),'output':output.model_dump(mode='json'),
                 'compiled':compiled.model_dump(mode='json'),'searches':f.searches,'identity_tool_calls':f.identity_calls}
        except Exception as e:
            row={'case':case,'status':'failed','sessions':count-before,'seconds':monotonic()-start,
                 'error_type':type(e).__name__,'error':str(e),'traceback':traceback.format_exc(),
                 'searches':f.searches,'identity_tool_calls':f.identity_calls}
        rows.append(row);write(case+'-result.json',row)
        print(case+' '+row['status']+' '+str(round(row['seconds'],1))+'s',flush=True)
write('results.json',rows)
print(root,flush=True)
