"""Subject-focused discovery experiment; real read-only State Search, no publications."""
import hashlib,json,sys,time
from pathlib import Path
from collections import defaultdict
import psycopg
from fyralis.foundation.access import PrincipalContext
from fyralis.providers import CodexCliConfig,CodexCliProvider
import fyralis.providers.codex_cli as transport
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.object_states import PostgresObjectLocalStateStore
from fyralis.semantic_loop.scientific_learning import (LearningDiscoveryRequest,LearningDiscoveryOutput,LearningFrontierEntry,LearningHypothesisRequest,LearningOwnerCandidate,LearningSearchRound,PostgresScientificLearningLoop,ScientificLearningSeedRequest,normalize_learning_discovery,validate_learning_discovery,render_learning_discovery_prompt)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop import PostgresInvestigationStore
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent;OLD=R.parent/'employee-context-v1'
def save(p,x):p.write_text(json.dumps(x,indent=2,default=str)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def connect():return psycopg.connect('postgresql:///fyralis_rook_related221_c46cc323c8',options='-c default_transaction_read_only=on')
def prepare():
 assert not (R/'manifest.json').exists()
 rows=json.loads((OLD/'snapshot-state.json').read_text());objs=json.loads((OLD/'objects.json').read_text())
 subjects={}
 for name,key in [('Luis Ortega','luis'),('Mei Tan','mei')]:
  oid=next(o['object_id'] for o in objs if o['canonical_name']==name)
  if key=='luis':req=LearningDiscoveryRequest.model_validate_json((OLD/'history-discovery-request.json').read_text())
  else:
   base=LearningDiscoveryRequest.model_validate_json((OLD/'ordinary-discovery-request.json').read_text());ids={e.entry_version_id for e in base.frontier_entries}
   related=[r for r in rows if r['entry_version_id'] not in ids and (oid==r['object_id'] or oid in r['grounded_object_ids'])]
   groups=defaultdict(list)
   for r in related:groups[r['entry_id']].append(r)
   selected={}
   for g in groups.values():
    for r in [g[0],g[-1]]:selected[r['entry_version_id']]=r
   for r in related:
    if len(selected)>=64-len(ids):break
    selected[r['entry_version_id']]=r
   extra=sorted(selected.values(),key=lambda r:r['learning_sequence'])[:64-len(ids)]
   ee=[LearningFrontierEntry(learning_sequence=r['learning_sequence'],entry_id=r['entry_id'],entry_version_id=r['entry_version_id'],object_id=r['object_id'],object_name=r['canonical_name'],dimension=r['dimension'],statement=r['statement'],grounded_object_ids=tuple(r['grounded_object_ids'])) for r in extra]
   req=base.model_copy(update={'frontier_entries':tuple(sorted([*base.frontier_entries,*ee],key=lambda e:e.learning_sequence))})
  (R/f'{key}-request.json').write_text(req.model_dump_json(indent=2))
  head,payload=render_learning_discovery_prompt(req).split('FROZEN FRONTIER\n',1)
  common='For this bounded evaluation, return at most one seed. Keep the issued challenge and justified resumption priorities. If no worthwhile question is supported, return no seed.\n'
  focus=f'For novel discovery, investigate {name}\'s work across these projects. Identify one consequential connection that is not already explicitly stated. In why_useful explain which observations suggest it and what would confirm or weaken it. Return no candidate if only a role summary is warranted. Do not infer expertise, performance, motives or bottlenecks from visibility alone.\n'
  for arm in ['generic','focused']:(R/f'{key}-{arm}-prompt.txt').write_text(head+common+(focus if arm=='focused' else '')+'\nFROZEN FRONTIER\n'+payload)
  subjects[key]={'name':name,'object_id':oid,'entries':len(req.frontier_entries),'request_sha256':sha(R/f'{key}-request.json')}
 save(R/'manifest.json',{'subjects':subjects,'runtime_sha256':sha(Path('src/fyralis/semantic_loop/scientific_learning.py')),'model':'gpt-5.6-sol','effort':'medium','timeout':300,'physical_cap':10,'search':'one selected-model-question Search before testing; lexical PostgresObjectLocalStateStore.search plus production _load_trajectories, same saved snapshot; no synthetic search answer','prompt_hashes':{p.name:sha(p) for p in R.glob('*prompt.txt')}})
 print(subjects,flush=True)

def run(key):
 m=json.loads((R/'manifest.json').read_text());assert sha(Path('src/fyralis/semantic_loop/scientific_learning.py'))==m['runtime_sha256']
 rec=RecordingTransport(R,limit=10);rec.calls=len(list(R.glob('physical-*')))
 provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=rec)
 def call(fn,req,label):
  start=time.monotonic()
  try:out=fn(req)
  except Exception as e:
   save(R/f'{label}-error-{rec.calls}.json',{'type':type(e).__name__,'error':str(e)})
   if not any(t in str(e).lower() for t in ['timeout','timed out']):raise
   out=fn(req)
  save(R/f'{label}-timing.json',{'seconds':time.monotonic()-start,'physical_calls_so_far':rec.calls});return out
 req=LearningDiscoveryRequest.model_validate_json((R/f'{key}-request.json').read_text())
 order=['generic','focused'] if key=='luis' else ['focused','generic']
 # Finish paired discovery before testing; no outputs are shared across arms.
 for arm in order:
  dest=R/f'{key}-{arm}-discovery.json'
  if dest.exists():continue
  prompt=(R/f'{key}-{arm}-prompt.txt').read_text();transport.render_learning_discovery_prompt=lambda r:prompt
  print('Starting',key,arm,'discovery',flush=True)
  out=call(provider.discover_learning,req,f'{key}-{arm}-discovery')
  save(R/f'{key}-{arm}-raw.json',out.model_dump(mode='json'))
  out=normalize_learning_discovery(req,out);validate_learning_discovery(req,out)
  assert len(out.seeds)<=1,'one-seed evaluation cap violated'
  save(dest,out.model_dump(mode='json'));print('Discovery',key,arm,len(out.seeds),flush=True)
 principal=PrincipalContext(tenant_id='live-0dbec93b9e9c',principal_id='rook-downstream-worker',policy_version=1)
 snap=RetrievalSnapshot.model_validate(json.loads((OLD/'historical-job.json').read_text())['result']['snapshot'],strict=False)
 sr=ScientificLearningSeedRequest(tenant_id=principal.tenant_id,principal=principal,snapshot=snap,learning_scope='company',observed_through_sequence=196)
 store=PostgresObjectLocalStateStore(connect)
 loop=PostgresScientificLearningLoop(connect,provider,store,PostgresLearningStateWriter(connect,store),PostgresInvestigationStore(connect))
 objects={o['object_id']:o for o in json.loads((OLD/'objects.json').read_text())}
 for arm in order:
  dest=R/f'{key}-{arm}-result.json'
  if dest.exists():continue
  seeds=LearningDiscoveryOutput.model_validate_json((R/f'{key}-{arm}-discovery.json').read_text()).seeds
  if not seeds:save(dest,{'decision':'no_discovered_candidate'});continue
  seed=seeds[0]
  if seed.resume_investigation_id or seed.target_entry_version_id:
   save(dest,{'decision':'maintenance_selected','seed':seed.model_dump(mode='json')});continue
  print('Searching',key,arm,flush=True)
  # Real production State Search. No journals are written by this read-only adapter.
  found=store.search(sr.tenant_id,principal,snap,seed.hypothesis,seed_object_ids=seed.focus_object_ids,max_objects=4,max_entries=8,max_characters=8000)
  save(R/f'{key}-{arm}-search.json',{'question':seed.hypothesis,'focus_object_ids':seed.focus_object_ids,'result':found.model_dump(mode='json'),'semantic_embeddings_enabled':store.semantic_search_enabled})
  ids=tuple(dict.fromkeys(e.entry_version_id for e in [*(h.entry for h in found.discovered_entries),*(e for t in found.targets if t.current is not None for e in t.current.active_entries)] if e.formation_mode=='observed'))[:12]
  with connect() as c:
   allowed={r[0] for r in c.execute('select entry_version_id from semantic_runs.object_local_state_entry_versions where tenant_id=%s and entry_version_id=ANY(%s) and learning_sequence<=196',(str(sr.tenant_id),list(ids))).fetchall()}
  ids=tuple(x for x in ids if x in allowed)
  searched=loop._load_trajectories(sr,ids,seed.focus_object_ids) if ids else ()
  initial=loop._load_trajectories(sr,seed.source_entry_version_ids,seed.focus_object_ids)
  owners=list(dict.fromkeys([*seed.focus_object_ids,*(t.entries[0].object_id for t in initial),*(t.entries[0].object_id for t in searched)]))[:8]
  payload=[t.model_dump(mode='json') for t in searched]
  search=LearningSearchRound(ordinal=1,questions=(seed.hypothesis,),trajectories=searched,result_digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest())
  q=LearningHypothesisRequest(seed_id=f'focus-assay-{key}-{arm}',hypothesis=seed.hypothesis,why_useful=seed.why_useful,trajectories=initial,owner_candidates=tuple(LearningOwnerCandidate(object_id=o,object_name=objects[o]['canonical_name'],object_kind=objects[o]['object_kind']) for o in owners),search_rounds=(search,))
  (R/f'{key}-{arm}-test-request.json').write_text(q.model_dump_json(indent=2))
  initialids={e.entry_version_id for t in initial for e in t.entries};searchids={e.entry_version_id for t in searched for e in t.entries}
  save(R/f'{key}-{arm}-search-coverage.json',{'selected_entry_ids':ids,'initial_entries':len(initialids),'searched_entries':len(searchids),'new_entries_from_search':sorted(searchids-initialids),'searches':1,'discovery_source_ids':seed.source_entry_version_ids})
  print('Testing',key,arm,flush=True)
  out=call(provider.test_learning_hypothesis,q,f'{key}-{arm}-test');save(dest,out.model_dump(mode='json'))
  if out.decision=='learned_belief':
   entries={e.entry_version_id:e.statement for t in (*initial,*searched) for e in t.entries}
   assessment=assess_learning_meaning(out.assessment,observed_statements=entries,related_entry_ids=frozenset(entries),owner_ids=frozenset(owners),operation='add',target_entry_version_id=None,target_owner_id=None)
   save(R/f'{key}-{arm}-assessment.json',assessment.model_dump(mode='json'))
  print('Result',key,arm,out.decision,flush=True)
 print('COMPLETE',key,rec.calls,flush=True)
if __name__=='__main__':prepare() if sys.argv[1]=='prepare' else run(sys.argv[1])
