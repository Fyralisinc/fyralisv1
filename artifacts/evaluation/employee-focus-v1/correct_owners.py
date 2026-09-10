"""Repeat assessment only with an equal company/employee owner pool per paired packet."""
import json,time,hashlib
from pathlib import Path
from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest,LearningOwnerCandidate
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from fyralis.semantic_loop.learning_reference_repair import LearningReferenceRepair,LearningReferenceIssue,prepare_reference_repair
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent;C=R/'owner-corrected';C.mkdir(exist_ok=True)
def save(p,x):p.write_text(json.dumps(x,indent=2,default=str)+'\n')
objects=json.loads((R.parent/'employee-context-v1/objects.json').read_text());obj={o['object_id']:o for o in objects};company=next(o['object_id'] for o in objects if o['canonical_name']=='Rook Systems')
man=json.loads((R/'manifest.json').read_text());requests={}
for key in ['luis','mei']:
 original={arm:LearningHypothesisRequest.model_validate_json((R/f'{key}-{arm}-test-request.json').read_text()) for arm in ['generic','focused']}
 # Equal pool in the pair; preserve previously chosen owner plus employee and company.
 priority=[company,man['subjects'][key]['object_id']]
 for arm in ['generic','focused']:
  result=json.loads((R/f'{key}-{arm}-result.json').read_text());a=result.get('assessment') or {};owner=a.get('owner_object_id')
  if owner:priority.append(owner)
 priority.extend(sorted({o.object_id for q in original.values() for o in q.owner_candidates}))
 owners=list(dict.fromkeys(priority))[:8]
 pool=tuple(LearningOwnerCandidate(object_id=o,object_name=obj[o]['canonical_name'],object_kind=obj[o]['object_kind']) for o in owners)
 for arm,q in original.items():
  fixed=q.model_copy(update={'owner_candidates':pool});requests[key,arm]=fixed
  path=C/f'{key}-{arm}-request.json'
  if path.exists():assert path.read_text()==fixed.model_dump_json(indent=2)
  else:path.write_text(fixed.model_dump_json(indent=2))
  x=q.model_dump(mode='json');y=fixed.model_dump(mode='json');x.pop('owner_candidates');y.pop('owner_candidates');assert x==y
save(C/'manifest.json',{'reason':'Initial generic Mei declined solely for absent company owner. Cannot score that as semantic failure. Repeat all paired hypothesis calls with shared owner pools including company and subject; no discovery or Search rerun.','changed_fields':['owner_candidates'],'max_total_physical_calls':14,'request_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in C.glob('*request.json')}})
rec=RecordingTransport(R,limit=14);rec.calls=len(list(R.glob('physical-*')))
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=rec)
for key,arm in [('luis','generic'),('luis','focused'),('mei','focused'),('mei','generic')]:
 dest=C/f'{key}-{arm}-result.json'
 if dest.exists():continue
 q=requests[key,arm];print('Testing corrected',key,arm,flush=True);start=time.monotonic()
 # On restart, repair the preserved rejected response rather than regenerate its claims.
 failed_number=9 if arm=='generic' else 11
 rejected=R/f'physical-{failed_number:03}/learning-hypothesis-response.json'
 if key=='luis' and (C/f'luis-{arm}-error-{failed_number}.json').exists():
  raw=rejected.read_text();payload=json.loads(raw)
  entries={e.entry_version_id:e.statement for t in (*q.trajectories,*(t for r in q.search_rounds for t in r.trajectories)) for e in t.entries}
  issues=[]
  for i,case in enumerate(payload['assessment']['cases']):
   for j,ob in enumerate(case['observations']):
    source=entries[ob['entry_version_id']]
    if ob['quote'] not in source:
     issues.append(LearningReferenceIssue(path=f'/assessment/cases/{i}/observations/{j}/quote',rejected_reference=ob['quote'],issued_references=(source,)))
  assert len(issues)==1
  repair=prepare_reference_repair(q,raw.encode()) or LearningReferenceRepair(rejected_response_json=raw,issues=tuple(issues))
  q=q.model_copy(update={'repair':repair})
  (C/f'luis-{arm}-quote-repair-request.json').write_text(q.model_dump_json(indent=2))
 try:out=provider.test_learning_hypothesis(q)
 except Exception as e:
  save(C/f'{key}-{arm}-error-{rec.calls}.json',{'error':str(e)})
  if not any(t in str(e).lower() for t in ['timeout','timed out']):raise
  out=provider.test_learning_hypothesis(q)
 save(dest,out.model_dump(mode='json'));save(C/f'{key}-{arm}-timing.json',{'seconds':time.monotonic()-start,'physical_calls':rec.calls})
 if out.decision=='learned_belief':
  entries={e.entry_version_id:e.statement for t in (*q.trajectories,*(t for s in q.search_rounds for t in s.trajectories)) for e in t.entries}
  a=assess_learning_meaning(out.assessment,observed_statements=entries,related_entry_ids=frozenset(entries),owner_ids=frozenset(o.object_id for o in q.owner_candidates),operation='add',target_entry_version_id=None,target_owner_id=None)
  save(C/f'{key}-{arm}-assessment.json',a.model_dump(mode='json'))
 print('Completed corrected',key,arm,out.decision,flush=True)
print('COMPLETE',rec.calls,flush=True)
