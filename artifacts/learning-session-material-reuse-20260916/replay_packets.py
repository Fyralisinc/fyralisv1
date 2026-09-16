"""Replay frozen delivery packets through the actual session projection; no model calls."""
import json
from pathlib import Path
from unittest.mock import patch
from fyralis.providers.learning_material import MaterialContext,LearningMaterialDelivery
BASE=Path(__file__).resolve().parent
SOURCE=BASE.parent/'learning-extensive-20260916'
rows=[]
for p in sorted(SOURCE.glob('*/tools.jsonl')):
 delivery=LearningMaterialDelivery();original_questions={};catalog={};before=after=packets=0
 for line in p.read_text().splitlines():
  event=json.loads(line);result=event.get('result',{});old=result.get('prepared_question',result)
  size=lambda value:len(json.dumps(value,ensure_ascii=False))
  before+=size(result)
  if 'index' not in old or 'seed_id' not in old:
   after+=size(result);continue
  seed=old['seed_id'];index={} if old['index_update']=='replace' else original_questions[seed].copy()
  index.update((e['entry_version_id'],e) for e in old['index']);original_questions[seed]=index
  full={**old,'index':list(index.values()),'index_update':'replace'}
  typed=MaterialContext.model_validate_json(json.dumps(full))
  with patch('fyralis.providers.learning_material.material_context',return_value=typed):
   changed=delivery.context(None).model_dump(mode='json')
  catalog.update((e['entry_version_id'],e) for e in changed['index'])
  assert {key:catalog[key] for key in changed['eligible_entry_version_ids']}==index
  for key in old:
   if key not in {'index','index_update'}:assert changed[key]==old[key],key
  new={**result,'prepared_question':changed} if 'prepared_question' in result else changed
  after+=size(new);packets+=1
 rows.append(dict(case=p.parent.name,packets=packets,before_characters=before,after_characters=after,saved_characters=before-after))
total_before=sum(r['before_characters'] for r in rows);total_after=sum(r['after_characters'] for r in rows)
result=dict(cases=rows,before_characters=total_before,after_characters=total_after,reduction_percent=100*(1-total_after/total_before),exact_reconstruction=True)
(BASE/'packet-replay.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
