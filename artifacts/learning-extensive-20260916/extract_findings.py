import json
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from fyralis.semantic_loop.scientific_learning import _entry_support_closure
BASE=Path(__file__).resolve().parent
info=json.loads((BASE/'databases.json').read_text())
with psycopg.connect('postgresql:///'+info['source'],options='-c default_transaction_read_only=on') as c:
 old={r[0] for r in c.execute('select entry_version_id from semantic_runs.object_local_state_entry_versions')}
for name in ['autonomous','employee_control','sparse']:
 data=[]
 with psycopg.connect('postgresql:///'+info[name],options='-c default_transaction_read_only=on',row_factory=dict_row) as c:
  with c.cursor() as cur:
   cur.execute("select e.*,o.canonical_name from semantic_runs.object_local_state_entry_versions e join objects.objects o using(tenant_id,object_id) where e.formation_mode='synthesized' order by e.learning_sequence")
   rows=cur.fetchall()
   for r in rows:
    if r['entry_version_id'] in old:continue
    ids=_entry_support_closure(cur,r['tenant_id'],r)[0]
    cur.execute('select evidence_id,content,source_item_key from evidence.items where tenant_id=%s and evidence_id=ANY(%s)',(r['tenant_id'],list(ids)))
    data.append({'owner':r['canonical_name'],'id':r['entry_version_id'],'question':r['dimension'],'statement':r['statement'],'operation':r['operation'],'sources':cur.fetchall()})
 (BASE/(name+'-new-findings.json')).write_text(json.dumps(data,indent=2,default=str)+'\n')
 print(name,len(data),'new versions')
 for r in data:print(r['owner'],r['question'],r['statement'])
