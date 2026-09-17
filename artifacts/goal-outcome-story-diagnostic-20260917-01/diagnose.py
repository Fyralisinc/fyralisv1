"""Diagnostic clone only: replay saved native output, prohibit provider transport."""
import json, traceback
from pathlib import Path
import psycopg
from fyralis.providers import CodexCliProvider, CodexCliConfig
from fyralis_evaluation.goals.outcome_story import run_story
root=Path(__file__).parent
source='fyralis_outcome_story_44162c6d40d4'
clone='fyralis_outcome_story_diagnostic_0917'
run='assimilation-batch:8f7d15955706a80f285a98024366b7d1:1'
batch='c7055373f54d727d950ebd162e6abc0e'
with psycopg.connect('dbname=postgres',autocommit=True) as c:
    c.execute(f'CREATE DATABASE {clone} TEMPLATE {source}')
def connect(): return psycopg.connect(dbname=clone)
with connect() as c:
    c.execute('DELETE FROM semantic_runs.attempts WHERE semantic_run_id=%s',(run,))
    c.execute("UPDATE semantic_runs.runs SET status='active', terminal_outcome=NULL, semantic_calls=0, repair_count=0, lease_owner=NULL, lease_until=NULL WHERE semantic_run_id=%s",(run,))
    c.execute("UPDATE workflow_assimilation.batches SET status='running' WHERE batch_id=%s",(batch,))
    c.execute("UPDATE workflow_assimilation.batch_attempts SET status='running', outcome=NULL, error_code=NULL, finished_at=NULL WHERE batch_id=%s",(batch,))
(root/'clone.json').write_text(json.dumps({'source':source,'clone':clone,'boundary':'diagnostic only; reset clone attempts to replay saved native output; original untouched'}))
def blocked(*args,**kwargs): raise RuntimeError('DIAGNOSTIC_TRANSPORT_BLOCKED')
class Diagnostic(CodexCliProvider):
    def deliberate_with_search(self,*args,**kwargs):
        (root/'repair-turn.json').write_text(args[0].model_dump_json(indent=2))
        try: return super().deliberate_with_search(*args,**kwargs)
        except Exception:
            (root/'exception.txt').write_text(traceback.format_exc())
            raise
    def deliberate(self,*args,**kwargs):
        (root/'repair-turn.json').write_text(args[0].model_dump_json(indent=2))
        try: return super().deliberate(*args,**kwargs)
        except Exception:
            (root/'exception.txt').write_text(traceback.format_exc())
            raise
model=Diagnostic(CodexCliConfig(timeout_seconds=300),runner=blocked,tool_runner=blocked)
parents=[Path('artifacts/goal-outcome-story-live-20260917-10'),Path('artifacts/goal-outcome-story-live-20260917-09'),Path('artifacts/goal-outcome-story-live-20260917-06')]
checkpoints={}
for p in parents:
    for n in ('draft','accepted','continuation','observation'):
        f=p/(n+'.json')
        if n not in checkpoints and f.exists(): checkpoints[n]=json.loads(f.read_text())
try:
    run_story(connect,model,lambda n,v:(root/(n+'.json')).write_text(json.dumps(v.model_dump(mode='json') if hasattr(v,'model_dump') else v,default=str)),calls=lambda:0,checkpoints=checkpoints)
except Exception:
    (root/'outer-exception.txt').write_text(traceback.format_exc())
