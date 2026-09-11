import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql
from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, RunId, SourceInstanceId, TenantId
from fyralis.objects import AddAliasRequest, IdentityService, ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.app.compose import compose_runtime
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, RunMode, SemanticExecutionConfig, SemanticRunRequest
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from scripts.migrate import apply_migrations
from scripts.run_rook_identity import RecordedModel, source_candidate
class LiveSemantic:
    calls = 0
    def __init__(self):
        self.provider = CodexCliProvider(CodexCliConfig(timeout_seconds=240), diagnostic_sink=self.diagnostic)
    def diagnostic(self, event):
        with (OUT / 'semantic' / f'{self.calls}-progress.jsonl').open('a') as f:
            f.write(json.dumps(event, default=str) + '\n')
    def call(self, method, request):
        for attempt in range(2):
            if self.calls >= 4: raise RuntimeError('semantic call cap')
            self.calls += 1
            prefix = OUT / 'semantic' / str(self.calls)
            prefix.with_name(prefix.name+'-request.json').write_text(request.model_dump_json(indent=2))
            rendering = ('render_belief_reconciliation_' if method == 'reconcile_beliefs' else 'render_')
            prefix.with_name(prefix.name+'-prompt.txt').write_text(getattr(self.provider, rendering+'prompt')(request))
            prefix.with_name(prefix.name+'-payload.json').write_text(json.dumps(getattr(self.provider, rendering+'payload')(request), indent=2))
            start = time.monotonic()
            try:
                response = getattr(self.provider, method)(request)
                prefix.with_name(prefix.name+'-response.json').write_text(response.model_dump_json(indent=2))
                return response
            except Exception as e:
                prefix.with_name(prefix.name+'-failure.json').write_text(json.dumps(dict(type=type(e).__name__, error=str(e)), indent=2))
                raw = getattr(e, 'diagnostic_response_bytes', None)
                if raw: prefix.with_name(prefix.name+'-rejected.json').write_bytes(raw)
                if attempt or not (type(e).__name__ == 'CodexCliTimeout' or any(t in str(e).lower() for t in ('timeout','timed out'))): raise
            finally:
                prefix.with_name(prefix.name+'-timing.json').write_text(json.dumps(dict(seconds=time.monotonic()-start)))
    def deliberate(self, request): return self.call('deliberate', request)
    def reconcile_beliefs(self, request): return self.call('reconcile_beliefs', request)

ROOT=Path(__file__).parent
OUT=ROOT/'attempt-1'
OUT.mkdir()
(OUT/'semantic').mkdir()
original=Path('artifacts/identity-qualification/current-main-pilot-20260911/attempt-1')
source_receipt=json.loads((original/'receipt.json').read_text())
name='fyralis_uncertainty_'+uuid4().hex[:12]
receipt=dict(database=name, source_database=source_receipt['database'], status='running', identity_calls=0)
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2))
with psycopg.connect('postgresql:///postgres',autocommit=True) as c:
    c.execute(sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(name),sql.Identifier(source_receipt['database'])))
def connect():return psycopg.connect('postgresql:///'+name)
model=LiveSemantic()
old=SemanticRunRequest.model_validate_json((original/'S005-run-request.json').read_text(),strict=False)
config=old.config.model_copy(update=dict(prompt_version=STATE_ONLY_PROMPT_VERSION,protocol_version=STATE_ONLY_PROTOCOL_VERSION))
app=compose_runtime(connect,model,belief_reconciliation_model=model,semantic_config=config)
exposure=app.retrieval.expose(old.tenant_id,old.principal,old.context)
eid=next(e.evidence_id for e in exposure.evidence if e.handle in old.context.trigger.evidence_handles)
context=app.retrieval.bootstrap(old.tenant_id,old.principal,BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=RunId('material-uncertainty:S005'),trigger_evidence_id=eid))
request=old.model_copy(update=dict(semantic_run_id=context.snapshot.scope_id,context=context,config=config))
(OUT/'request.json').write_text(request.model_dump_json(indent=2))
(OUT/'provenance.json').write_text(json.dumps(dict(base_main=subprocess.check_output(['git','rev-parse','main'],text=True).strip(),prompt_version=STATE_ONLY_PROMPT_VERSION,protocol_version=STATE_ONLY_PROTOCOL_VERSION,scope='Approved v75 candidate derived from latest adopted main v74; S005-only fresh context over unchanged eleven-record checkpoint',runtime_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('src/fyralis').rglob('*.py')}),indent=2))
def snapshot(label):
    data={}
    with connect() as c:
        tables=c.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema IN ('objects','evidence','semantic_runs') AND table_type='BASE TABLE' ORDER BY 1,2").fetchall()
        for schema,table in tables:
            data[schema+'.'+table]=sorted(r[0] for r in c.execute(sql.SQL('SELECT row_to_json(t)::text FROM {}.{} t').format(sql.Identifier(schema),sql.Identifier(table))))
    (OUT/(label+'.json')).write_text(json.dumps(data,indent=2))
    return data
try:
    snapshot('before')
    outcome=app.semantic_loop.run(request)
    (OUT/'outcome.json').write_text(outcome.model_dump_json(indent=2))
    before=snapshot('after-run');calls=model.calls
    repeated=app.semantic_loop.run(request)
    assert repeated.model_copy(update={'replayed':False})==outcome
    after=snapshot('after-replay')
    receipt.update(status='completed_requires_semantic_review', disposition=outcome.disposition,replay=dict(unchanged=before==after,extra_model_calls=model.calls-calls))
except Exception as e:
    import traceback
    traceback.print_exc()
    receipt.update(status='failed',error=str(e),error_type=type(e).__name__)
finally:
    receipt['semantic_calls']=model.calls
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2))
    subprocess.run(['/opt/homebrew/bin/pg_dump','--dbname','postgresql:///'+name,'--file',str(OUT/'database.sql')],check=True)
    print(json.dumps(receipt,indent=2),flush=True)
