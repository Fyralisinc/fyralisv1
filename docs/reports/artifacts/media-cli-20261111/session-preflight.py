import hashlib,json,os,selectors,subprocess,tempfile,time
from pathlib import Path
from scripts.qualify_media_reading import require_proof
from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_media import disabled_integrations,inline_toml
from fyralis.providers.codex_transport import _terminate_process_group
proof=Path('docs/reports/artifacts/media-cli-20261111/native-proof.cli-fix.json')
require_proof(proof)
old=json.loads(Path('.fyralis-local/media-cli-20261111/live-01/01-plant-voice.wav/provider-response.json').read_text())
requests={r['method']:r for r in old['requests']}
params=requests['thread/start']['params']
settings=params['config']
settings.update(disabled_integrations(Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'config.toml'))
command=[CodexCliConfig().executable,'app-server','--stdio']
for key,value in settings.items():command.extend(['--config',key+'='+inline_toml(value)])
events=[]; sent=[]; buffer=b''; deadline=time.monotonic()+20
with tempfile.TemporaryDirectory(prefix='fyralis-media-cli-preflight-') as directory, tempfile.TemporaryFile(mode='w+') as errors:
 params['cwd']=directory
 p=subprocess.Popen(command,cwd=directory,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,text=True,start_new_session=True)
 sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
 def send(value):
  assert value['method']!='turn/start'
  sent.append(value['method']);p.stdin.write(json.dumps(value)+'\n');p.stdin.flush()
 def read(timeout):
  global buffer
  until=time.monotonic()+timeout
  while b'\n' not in buffer:
   left=min(until,deadline)-time.monotonic()
   if left<=0 or not sel.select(left):return None
   chunk=os.read(p.stdout.fileno(),65536)
   if not chunk:raise RuntimeError('CLI closed during preflight')
   buffer+=chunk
   assert len(buffer)<1000000
  line,buffer=buffer.split(b'\n',1);v=json.loads(line);events.append(v);return v
 def response(i):
  while True:
   v=read(20)
   if v is None:raise TimeoutError('CLI preflight deadline')
   if v.get('id')==i:
    assert 'error' not in v
    return v['result']
 try:
  send(requests['initialize']);response(1)
  send({'method':'initialized','params':{}})
  send({'id':2,'method':'thread/start','params':params});thread=response(2)
  until=time.monotonic()+2
  while time.monotonic()<until:
   read(max(0.01,until-time.monotonic()))
  active=[e for e in events if e.get('method')=='mcpServer/startupStatus/updated' and e.get('params',{}).get('status') in {'starting','ready'}]
  assert not active, 'Unexpected integration startup in isolated media session'
  assert thread['model']==CodexCliConfig().model and thread['approvalPolicy']=='never' and thread['sandbox']['type']=='readOnly'
  receipt={'schema_version':'media-cli-session-preflight-v1','native_proof_sha256':hashlib.sha256(proof.read_bytes()).hexdigest(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'sent_methods':sent,'model_turns_started':0,'model':thread['model'],'sandbox':thread['sandbox']['type'],'approval_policy':thread['approvalPolicy'],'active_integrations':0,'status':'passed'}
  Path('docs/reports/artifacts/media-cli-20261111/session-preflight.json').write_text(json.dumps(receipt,indent=2)+'\n')
  print(json.dumps(receipt))
 finally:
  sel.close();_terminate_process_group(p)
