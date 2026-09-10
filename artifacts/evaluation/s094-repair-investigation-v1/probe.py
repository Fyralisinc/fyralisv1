import json
from pathlib import Path
import psycopg
from fyralis.semantic_loop.runtime import ObjectLocalStateSnapshot, _pending_from_error, _recombine_repair
from fyralis.semantic_loop import SemanticTurnResponse
from fyralis.semantic_loop.types import SemanticToolName
from fyralis.foundation import RunHandle,HandleKind
root=Path('artifacts/evaluation/rook-grammar-resume188-v1/run')
def turn(n):
 s=(root/f'physical-{n}/prompt.txt').read_text()
 return json.loads(s.split('SEMANTIC_TURN_REQUEST_JSON_BEGIN')[1].split('SEMANTIC_TURN_REQUEST_JSON_END')[0])
t=turn('019')
with psycopg.connect('postgresql:///fyralis_rook_grammar188_470618fe2c',options='-c default_transaction_read_only=on') as c:
 d=c.execute("select object_state_context from semantic_runs.runs where semantic_run_id='assimilation-batch:2b4332724eeef06c4613797b1c1bacab:1'").fetchone()[0]
 names=dict(c.execute('select object_id,canonical_name from objects.objects').fetchall())
 bindings=c.execute("select terminal_outcome from semantic_runs.runs where semantic_run_id='assimilation-batch:2b4332724eeef06c4613797b1c1bacab:1'").fetchone()[0]
s=ObjectLocalStateSnapshot.model_validate_json(json.dumps(d))
# S094's only bound Object is Tomas Silva; Zoe is separately its native author.
trigger={i for i,n in names.items() if n=='Tomas Silva'}
reached=set(trigger)
while True:
 following={x.object_id for x in s.targets if x.write_scope in {'direct','affected_existing','referenced_close_only'} and x.current is not None and any(e.formation_mode=='observed' and (set(e.full_support_grounded_object_ids)-{x.object_id})&reached for e in x.current.active_entries)}-reached
 if not following:break
 reached.update(following)
print('reached',[names[i] for i in sorted(reached)])
for x in s.targets:
 if x.canonical_name=='Restricted staging trace review':
  for e in x.current.active_entries:
   overlap=set(e.full_support_grounded_object_ids)&(trigger if x.object_id in trigger else reached-{x.object_id})
   print(json.dumps(dict(entry=str(e.handle.token),question=e.dimension,full_support_objects=[names[i] for i in e.full_support_grounded_object_ids],authorized_overlap=[names[i] for i in overlap])))

def convert(x,key=''):
 if isinstance(x,list):return [convert(v,key) for v in x]
 if isinstance(x,dict):return {k:convert(v,k) for k,v in x.items()}
 if isinstance(x,str):
  if key=='entry':return dict(token=x)
  if key in {'object','focus_objects'}:return dict(kind='object',token=x)
  if key in {'basis_evidence_handles','evidence_handles','seed_evidence_handles','reconsidered_evidence_handles'}:return dict(kind='evidence',token=x)
  if key=='investigation':return dict(token=x)
 return x
original=SemanticTurnResponse.model_validate_json(json.dumps(convert(json.loads((root/'physical-018/semantic-turn-response.json').read_text()))))
repair=SemanticTurnResponse.model_validate_json(json.dumps(convert(json.loads((root/'physical-019/semantic-turn-response.json').read_text()))))
pending=_pending_from_error(original.calls,'semantic_repair[1]|call_1:object_state_affected_entry_not_authorized',tuple(SemanticToolName(x) for x in t['repair_scope']['allowed_replacement_tools']))
trigger_handles=tuple(RunHandle(kind=HandleKind.EVIDENCE,token=x) for x in t['context']['trigger']['evidence_handles'])
try:_recombine_repair(pending,repair.calls,trigger_evidence_handles=trigger_handles)
except Exception as e:print('exact_repair_rejection',getattr(e,'code',str(e)))
# Protocol-only counterfactual: KEEP second entry instead of withdrawing an ADD.
from fyralis.semantic_loop import StateEntryKeep
fixed=repair.calls[0].model_copy(update={'withdraw_add':(), 'keep':(StateEntryKeep(entry=original.calls[0].revise[1].entry,reason='The current evidence does not establish a change to the retained exposure scope.',reconsidered_evidence_handles=trigger_handles),)})
combined=_recombine_repair(pending,(fixed,),trigger_evidence_handles=trigger_handles)
assert len(combined)==2 and combined[1]==original.calls[1]
print('KEEP_protocol_counterfactual','accepted; frozen investigation preserved; not a semantic entailment judgment')
print('terminal', {k:bindings.get(k) for k in ['disposition','error_code','semantic_repairs','semantic_calls']})
