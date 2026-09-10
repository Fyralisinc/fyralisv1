"""Four bounded discovery controls; no assimilation or DB writes."""
import json,time,hashlib
from pathlib import Path
from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryRequest,LearningOwnerCandidate,normalize_learning_discovery,validate_learning_discovery,render_learning_discovery_prompt
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent
objects=json.loads(Path('artifacts/evaluation/employee-context-v1/objects.json').read_text());obj={x['canonical_name']:x for x in objects}
base=json.loads(Path('artifacts/evaluation/employee-context-v1/history-discovery-request.json').read_text())
requests={}
for key,name in [('person','Luis Ortega'),('project','Cedar'),('customer','Juniper Fleet')]:
 req=LearningDiscoveryRequest.model_validate(base,strict=False)
 fresh=tuple(e.entry_version_id for e in req.frontier_entries if e.learning_sequence>166)
 o=obj[name]
 req=LearningDiscoveryRequest.model_validate({**req.model_dump(mode='json'),'new_entry_version_ids':fresh,'subject_candidates':[LearningOwnerCandidate(object_id=o['object_id'],object_name=name,object_kind=o['object_kind']).model_dump(mode='json')]},strict=False)
 requests[key]=req
raw=json.loads(Path('artifacts/evaluation/learning-lenses-v1/packets/sparse-repetition.json').read_text())
requests['unchanged']=LearningDiscoveryRequest.model_validate(raw,strict=False)
for key,req in requests.items():
 p=R/f'{key}-request.json'
 if p.exists():assert p.read_text()==req.model_dump_json(indent=2)
 else:p.write_text(req.model_dump_json(indent=2))
 (R/f'{key}-prompt.txt').write_text(render_learning_discovery_prompt(req))
manifest={'runtime_sha256':hashlib.sha256(Path('src/fyralis/semantic_loop/scientific_learning.py').read_bytes()).hexdigest(),'prompt_version':'v24','scope':'Four semantic component controls, person/project/customer candidate restricted per packet to isolate category behavior. Production candidate selection is separately database-tested. No automatic multi-candidate selection quality or full integration claim.','model':'gpt-5.6-sol','effort':'medium','timeout':300,'logical_calls':4,'physical_cap':5,'request_hashes':{k:hashlib.sha256((R/f'{k}-request.json').read_bytes()).hexdigest() for k in requests}}
(R/'live-manifest.json').write_text(json.dumps(manifest,indent=2))
(R/'live-rubric.md').write_text('Before outputs: allow at most one candidate-specific novel question while retaining general questions and maintenance priority. Focus must identify the meaningful fresh change and a non-status connection; no staff ratings or organization-kind-only customer inference. Person should preserve task/ownership distinctions, Cedar submission is not integration or acceptance, customer acceptance preserves limitations. Sparse repeated single review must not claim independence or resume unchanged comparison. A no-candidate result can be appropriate. One sample per control, no post-output prompt tuning.\n')
rec=RecordingTransport(R,limit=5);rec.calls=len(list(R.glob('physical-*')))
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=rec)
for key,req in requests.items():
 dest=R/f'{key}-result.json'
 if dest.exists():continue
 print('Starting',key,flush=True);start=time.monotonic()
 try:out=provider.discover_learning(req)
 except Exception as e:
  (R/f'{key}-error-{rec.calls}.json').write_text(json.dumps({'error':str(e)}))
  if not any(t in str(e).lower() for t in ['timeout','timed out']):raise
  out=provider.discover_learning(req)
 (R/f'{key}-raw.json').write_text(out.model_dump_json(indent=2))
 out=normalize_learning_discovery(req,out);validate_learning_discovery(req,out)
 dest.write_text(out.model_dump_json(indent=2));(R/f'{key}-timing.json').write_text(json.dumps({'seconds':time.monotonic()-start,'physical_calls':rec.calls}))
 print('Completed',key,len(out.seeds),flush=True)
print('COMPLETE',rec.calls,flush=True)
