from pathlib import Path
import json,psycopg
from psycopg.rows import dict_row
with psycopg.connect('postgresql:///fyralis_rook_related221_c46cc323c8',row_factory=dict_row,options='-c default_transaction_read_only=on') as c:
 rows=c.execute('''with latest as (select distinct on (object_id,access_scope_digest) * from semantic_runs.object_local_state_effects order by object_id,access_scope_digest,state_version desc) select o.canonical_name,e.* from latest l join objects.objects o using(tenant_id,object_id) cross join lateral unnest(l.active_entry_version_ids) a(id) join semantic_runs.object_local_state_entry_versions e on e.tenant_id=l.tenant_id and e.entry_version_id=a.id order by o.canonical_name,e.dimension''').fetchall()
 stats=c.execute("select formation_mode,count(*) from semantic_runs.object_local_state_entry_versions group by formation_mode").fetchall()
Path('artifacts/evaluation/rook-full-semantic-review-v1/state.json').write_text(json.dumps(rows,indent=2,default=str))
Path('artifacts/evaluation/rook-full-semantic-review-v1/state.txt').write_text('\n\n'.join(f"{r['canonical_name']} | {r['entry_id']} | v{r['entry_version']}\n{r['dimension']}\n{r['statement']}" for r in rows))
print('current entries',len(rows),'objects',len(set(r['object_id'] for r in rows)),'versions',stats)
