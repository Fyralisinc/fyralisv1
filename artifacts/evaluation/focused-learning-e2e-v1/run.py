"""Bounded real-worker qualification; original DB and source records remain untouched."""
import hashlib
import json
import subprocess
import time
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.run_changing_company_story import RecordingTransport

ROOT = Path(__file__).parent
DB = 'postgresql:///fyralis_focus_e2e_20260909a'
SOURCE = 'postgresql:///fyralis_rook_related221_c46cc323c8'
TENANT = 'live-0dbec93b9e9c'
OLD = 'background-learning-263900d901b9a939b4ce51d53512f2ac'
PRINCIPAL = PrincipalContext(tenant_id=TENANT, principal_id='rook-downstream-worker', policy_version=1, compartments=frozenset())
OWNER = 'obj_e3e51b6cf53051167b936aaeaaf83005'

def save(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, default=str))

def digest(db):
    result = {}
    with psycopg.connect(db) as c:
        for table in ['evidence.items', 'objects.objects', 'semantic_runs.object_local_state_entry_versions', 'semantic_runs.background_learning_jobs']:
            rows = c.execute(f'SELECT to_jsonb(t) FROM {table} t WHERE tenant_id=%s ORDER BY to_jsonb(t)::text', (TENANT,)).fetchall()
            result[table] = {'count':len(rows), 'sha256':hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest()}
    return result

def prepare():
    if (ROOT / 'prepared.json').exists():
        return
    save('source-before.json', digest(SOURCE))
    save('clone-before.json', digest(DB))
    (ROOT / 'working-tree.patch').write_bytes(subprocess.check_output(['git','diff']))
    save('manifest.json', {'head':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(), 'source_dump':'artifacts/evaluation/rook-related-resume221-v1/run/checkpoint-a2f7296b8231.dump','clone':DB,'scope':'Real worker on full assimilated checkpoint, last Learning pass removed only in clone. No ingestion, no seeded expected claims, default lexical State Search, mixed production subject candidates. Not a full end-to-end ingestion qualification.', 'physical_call_cap':20,'model':'gpt-5.6-sol','effort':'medium','timeout_seconds':300})
    (ROOT / 'plan.md').write_text('Gate: mixed-candidate discovery, substantive history and Search investigation, assessed synthesized State actually published, fresh QA demonstrably uses learned meaning with Evidence support and qualifications, replay adds no calls/effects. Merge only if all pass. Add evaluation harness and receipts; modify only cloned Learning scheduling/checkpoint/inquiry rows; no runtime/contracts/migrations/configuration changes planned. Preserve source dump, original DB, all dirty work and old receipts. No compatibility layer or retired runtime. Clone keeps complete observed State while replaying the last nine batches of Learning; this is an evaluation rewind, not chronological ingestion replay.\n')
    with psycopg.connect(DB, row_factory=dict_row) as c:
        archived = {}
        for table, condition in [('background_learning_jobs','job_id=%s'),('learning_batches','learning_run_id=%s'),('learning_seeds','learning_run_id=%s'),('investigations',"created_by_run LIKE %s"),('learning_checkpoints',"learning_scope=%s")]:
            arg = OLD+':seed:%' if table=='investigations' else ('background-learning-v1' if table=='learning_checkpoints' else OLD)
            archived[table] = c.execute(f'SELECT * FROM semantic_runs.{table} WHERE tenant_id=%s AND {condition}', (TENANT,arg)).fetchall()
        archived['investigation_seed_evidence'] = c.execute('SELECT * FROM semantic_runs.investigation_seed_evidence WHERE tenant_id=%s AND investigation_id=ANY(%s)', (TENANT,[x['investigation_id'] for x in archived['investigations']])).fetchall()
        save('rewound-rows.json', archived)
        assert all(x['state_transition'] is None for x in archived['learning_seeds'])
        c.execute('DELETE FROM semantic_runs.investigation_seed_evidence WHERE tenant_id=%s AND investigation_id=ANY(%s)', (TENANT,[x['investigation_id'] for x in archived['investigations']]))
        c.execute('DELETE FROM semantic_runs.investigations WHERE tenant_id=%s AND created_by_run LIKE %s',(TENANT, OLD+':seed:%'))
        c.execute('DELETE FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND learning_run_id=%s',(TENANT,OLD))
        c.execute('DELETE FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=%s',(TENANT,OLD))
        c.execute('DELETE FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s AND job_id=%s',(TENANT,OLD))
        c.execute("UPDATE semantic_runs.learning_checkpoints SET last_processed_learning_sequence=166 WHERE tenant_id=%s AND learning_scope='background-learning-v1'",(TENANT,))
    save('prepared.json', digest(DB))

def runtime():
    rec = RecordingTransport(ROOT, limit=20)
    rec.calls = len(list(ROOT.glob('physical-*')))
    base = CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol', reasoning_effort='medium', timeout_seconds=300), runner=rec)
    class TracedProvider:
        def __getattr__(self, name):
            method = getattr(base, name)
            if not callable(method): return method
            def invoke(request, *args, **kwargs):
                n=rec.calls+1
                save(f'call-{n:03}-{name}-request.json',request.model_dump(mode='json'))
                print(f'Start {n} {name}',flush=True)
                try:
                    out=method(request,*args,**kwargs)
                except Exception as e:
                    save(f'call-{n:03}-{name}-error.json',{'type':type(e).__name__,'error':str(e)})
                    if not any(s in str(e).lower() for s in ['timeout','timed out']): raise
                    print(f'Retry timeout {n} {name}',flush=True)
                    out=method(request,*args,**kwargs)
                save(f'call-{n:03}-{name}-result.json',out.model_dump(mode='json'))
                print(f'Completed {n} {name}',flush=True)
                return out
            return invoke
    provider=TracedProvider()
    app=compose_runtime(lambda:psycopg.connect(DB),provider,scientific_learning_model=provider)
    return app,rec

if __name__=='__main__':
    prepare()
    assert not (ROOT/'worker-result.json').exists(), 'Preserve previous outcome; explicit new run required'
    app,rec=runtime()
    start=time.monotonic()
    result=app.learning_worker.run_once(PRINCIPAL,fallback_owner_object_id=OWNER)
    save('worker-result.json',result)
    save('worker-timing.json',{'seconds':time.monotonic()-start,'physical_calls':rec.calls})
    save('source-after.json',digest(SOURCE))
    save('clone-after.json',digest(DB))
    print(json.dumps(result,default=str),flush=True)
