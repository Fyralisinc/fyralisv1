import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
out=[]
for p in sorted(BASE.iterdir()):
 if not p.is_dir() or not (p/'config.json').exists():continue
 item={'case':p.name,'status':'running','selected':[],'results':[],'usage':{'input_tokens':0,'cached_input_tokens':0,'output_tokens':0},'tools':{}}
 if (p/'failure.json').exists():item.update(status='failed',failure=json.loads((p/'failure.json').read_text()))
 if (p/'result.json').exists():
  r=json.loads((p/'result.json').read_text());item['status']='completed';item['results']=[{k:v for k,v in o.items() if k in ['seed_id','disposition','search_count','reason','state_write']} for o in r['outcomes']]
 if (p/'timing.json').exists():item['timing']=json.loads((p/'timing.json').read_text())
 if (p/'learning_batches.json').exists():
  for b in json.loads((p/'learning_batches.json').read_text()):
   if b['learning_run_id']!=p.name:continue
   req=b['model_request'];item['from']=b['from_learning_sequence'];item['through']=b['through_learning_sequence'];item['required_subjects']=req.get('required_subjects');item['frontier_count']=len(req['frontier_entries']);item['selected']=(b['model_response'] or {}).get('seeds',[])
 if (p/'learning_pending_work.json').exists():
  scope=json.loads((p/'config.json').read_text())['frontier']['learning_scope']
  rows=[r for r in json.loads((p/'learning_pending_work.json').read_text()) if r['learning_scope']==scope];item['pending']=rows
 if (p/'progress.jsonl').exists():
  for line in (p/'progress.jsonl').read_text().splitlines():
   e=json.loads(line)
   if e.get('cli_event')=='turn.completed':
    for k in item['usage']:item['usage'][k]+=e.get('usage',{}).get(k,0)
 if (p/'tools.jsonl').exists():
  for l in (p/'tools.jsonl').read_text().splitlines():
   t=json.loads(l).get('tool','unknown');item['tools'][t]=item['tools'].get(t,0)+1
 out.append(item)
(BASE/'summary.json').write_text(json.dumps(out,indent=2)+'\n')
for i in out:print(i['case'],i['status'],i.get('from'),i.get('through'),'pending',len(i.get('pending',[])),i['tools'],i['usage'])
