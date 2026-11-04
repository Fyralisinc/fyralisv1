"""Explicit operator recovery in a copy; preserve original failed attempts and source DB."""
import json, hashlib
from pathlib import Path
import psycopg
root=Path(__file__).parent
source='fyralis_outcome_story_44162c6d40d4'
clone='fyralis_outcome_story_recovery_0917'
run='assimilation-batch:8f7d15955706a80f285a98024366b7d1:1'
batch='c7055373f54d727d950ebd162e6abc0e'
with psycopg.connect('dbname=postgres',autocommit=True) as c:
    c.execute(f'CREATE DATABASE {clone} TEMPLATE {source}')
with psycopg.connect(dbname=clone) as c:
    from psycopg.rows import dict_row
    with c.cursor(row_factory=dict_row) as cur:
        cur.execute('SELECT * FROM semantic_runs.attempts WHERE semantic_run_id=%s ORDER BY attempt_number',(run,))
        (root/'original-attempts.json').write_text(json.dumps(cur.fetchall(),default=str,indent=2))
    c.execute('DELETE FROM semantic_runs.attempts WHERE semantic_run_id=%s',(run,))
    c.execute("UPDATE semantic_runs.runs SET status='active', terminal_outcome=NULL, semantic_calls=0, repair_count=0, lease_owner=NULL, lease_until=NULL WHERE semantic_run_id=%s",(run,))
    c.execute("UPDATE workflow_assimilation.batches SET status='running' WHERE batch_id=%s",(batch,))
    c.execute("UPDATE workflow_assimilation.batch_attempts SET status='running', outcome=NULL, error_code=NULL, finished_at=NULL WHERE batch_id=%s",(batch,))
    final=c.execute('SELECT final_json FROM workflow_assimilation.shared_identity_sessions WHERE batch_id=%s',(batch,)).fetchone()[0]
(root/'saved-final.json').write_text(json.dumps(final,indent=2,sort_keys=True))
for n in ('usage','continuation','observation'):
    (root/(n+'.json')).write_bytes((Path('artifacts/goal-outcome-story-live-20260917-10')/(n+'.json')).read_bytes())
for n in ('draft','accepted'):
    (root/(n+'.json')).write_bytes((Path('artifacts/goal-outcome-story-live-20260917-06')/(n+'.json')).read_bytes())
(root/'database.json').write_text(json.dumps({'database':clone,'preserved':True}))
(root/'manifest.json').write_text(json.dumps({'resume_from':None,'republish_observation':True,'boundary':'operator-assisted recovery; clone only; original failed DB unchanged; saved native output replayed through production admission','original_database':source,'original_run':run,'saved_final_sha256':hashlib.sha256((root/'saved-final.json').read_bytes()).hexdigest()},indent=2))
