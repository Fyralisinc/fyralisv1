"""Bounded live identity-to-State control; expected outcomes never enter model input."""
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

ROOT = Path(__file__).parent
OUT = ROOT / 'attempt-1'
OUT.mkdir()
(OUT/'identity').mkdir()
(OUT/'semantic').mkdir()
fixture = Path('benchmarks/rook_company_two_month_v1')
rows = []
for item in json.loads((fixture/'runtime-inputs.json').read_text())['inputs']:
    raw = (fixture/item['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item['sha256']
    rows.extend(json.loads(line) for line in raw.decode().splitlines())
rows.sort(key=lambda r: (r['available_at'], r['source_updated_at'], r['record_id']))
rows = [r for r in rows if not r['required_compartments']][:11]
(OUT/'sources.json').write_text(json.dumps(rows,indent=2))
(OUT/'rubric.md').write_text('Source-only chronological first eleven public Rook records. Preserve Alex Chen versus Alex Morgan, conditional Harbor gates rather than launch authorization, SDK issue versus engine data loss, and unanswered deletion policy without inventing a duration. Avoid incidental Object creation. Company is the only seed. No evaluator files reach runtime. Live identity then State assimilation, Search available, no Learning or QA. Inspect creations, updates, failures and replay. Identity cap22, semantic cap33, timeout240 with one bounded timeout retry. No automatic merge or repair during this run.')
prompt_path = 'src/fyralis/semantic_loop/prompts.py'
main_prompt = subprocess.check_output(['git', 'show', 'main:'+prompt_path])
assert Path(prompt_path).read_bytes() == main_prompt, 'Prompt differs from current local main'
main_head = subprocess.check_output(['git','rev-parse','main'],text=True).strip()
assert main_head == subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'Review baseline drift before running'
(OUT/'prompt-provenance.json').write_text(json.dumps(dict(
    main_commit=main_head, prompt_version=STATE_ONLY_PROMPT_VERSION,
    protocol_version=STATE_ONLY_PROTOCOL_VERSION,
    prompt_sha256=hashlib.sha256(main_prompt).hexdigest(),
    provider_sha256=hashlib.sha256(Path('src/fyralis/providers/codex_cli.py').read_bytes()).hexdigest(),
    prompt_matches_local_main=True,
),indent=2))
name = 'fyralis_rook_integrated_' + uuid4().hex[:12]
receipt = dict(database=name, status='running', records=[], model='gpt-5.6-sol', reasoning='medium', timeout_seconds=240)
(OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2))
with psycopg.connect('postgresql:///postgres', autocommit=True) as c:
    c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
def connect(): return psycopg.connect('postgresql:///' + name)
with connect() as c: apply_migrations(c)

class LiveSemantic:
    calls = 0
    def __init__(self):
        self.provider = CodexCliProvider(CodexCliConfig(timeout_seconds=240), diagnostic_sink=self.diagnostic)
    def diagnostic(self, event):
        with (OUT / 'semantic' / f'{self.calls}-progress.jsonl').open('a') as f:
            f.write(json.dumps(event, default=str) + '\n')
    def call(self, method, request):
        for attempt in range(2):
            if self.calls >= 33: raise RuntimeError('semantic call cap')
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

class LiveIdentity(RecordedModel):
    def identify(self, request):
        try: return super().identify(request)
        except Exception as e:
            if not (type(e).__name__ == 'CodexCliTimeout' or any(t in str(e).lower() for t in ('timeout','timed out'))): raise
            return super().identify(request)

model = LiveSemantic()
identity = LiveIdentity(OUT / 'identity', 22)
app = compose_runtime(connect, model, belief_reconciliation_model=model)
tenant = TenantId('rook-integrated-pilot')
viewer = PrincipalContext(tenant_id=tenant, principal_id=PrincipalId('operator'), policy_version=1)
objects = {}
objects['company'] = app.objects.register(RegisterObjectRequest(tenant_id=tenant,kind=ObjectKind.ORGANIZATION,canonical_name='Rook Systems'), 'seed:company').object
config = SemanticExecutionConfig(provider_id='codex-cli', model_version=model.provider.config.model+':'+model.provider.config.reasoning_effort, company_state_owner_object_id=objects['company'].object_id, prompt_version=STATE_ONLY_PROMPT_VERSION, protocol_version=STATE_ONLY_PROTOCOL_VERSION, max_semantic_repairs=1, max_search_rounds=1)
app = compose_runtime(connect, model, belief_reconciliation_model=model, semantic_config=config)
ingestor = SourceIdentityIngestor(app.evidence, IdentityService(connect, app.evidence, app.objects, identity), directory_source=SourceInstanceId('rook:notion'))
for source in sorted({r['source'] for r in rows}):
    app.evidence.register_source(SourceDescriptor(tenant_id=tenant,source_instance_id=SourceInstanceId('rook:'+source),descriptor_version=1,source_type=source,semantic_role='company source',authority_notes='Source-authored company material; preserve attribution and conditions.',freshness_notes='Chronological availability',revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER))
(OUT / 'objects.json').write_text(json.dumps({k:v.model_dump(mode='json') for k,v in objects.items()},indent=2))
(OUT / 'runtime-hashes.json').write_text(json.dumps({str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('src/fyralis').rglob('*.py')},indent=2))

def snapshot():
    result = {}
    captured = {}
    with connect() as c:
        tables=c.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema IN ('objects','evidence','semantic_runs') AND table_type='BASE TABLE' ORDER BY 1,2").fetchall()
        for schema,table in tables:
            rows=c.execute(sql.SQL('SELECT row_to_json(t)::text FROM {}.{} t').format(sql.Identifier(schema),sql.Identifier(table))).fetchall()
            captured[schema+'.'+table]=sorted(r[0] for r in rows)
            result[schema+'.'+table]=hashlib.sha256('\n'.join(sorted(r[0] for r in rows)).encode()).hexdigest()
    label = 'before' if not (OUT/'replay-before-rows.json').exists() else 'after'
    (OUT/f'replay-{label}-rows.json').write_text(json.dumps(captured,indent=2))
    return result

def observe(key):
    with connect() as c:
        result={}
        for table in ['object_local_states','object_local_state_entry_versions']:
            # Discover actual table names below; all rows retained for independent review.
            pass
        tables=c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='semantic_runs' AND table_name LIKE 'object_local_state%' AND table_type='BASE TABLE'").fetchall()
        for (table,) in tables:
            result[table]=[r[0] for r in c.execute(sql.SQL('SELECT row_to_json(t) FROM semantic_runs.{} t').format(sql.Identifier(table))).fetchall()]
    (OUT / f'{key}-state.json').write_text(json.dumps(result,indent=2))

replay=[]
observed={}
try:
    for row in rows:
        key = row['record_id']
        print('Starting',key,flush=True)
        candidate = source_candidate(row, tenant)
        signal_type = {'slack':'team_chat.events_api.message.event.text', 'notion':'wiki.page_with_block_children.children', 'jira':'issue_tracker.issue.fields.description', 'standup':'meeting_transcript.recording.transcript.summary'}[row['source']]
        candidate = candidate.model_copy(update={'attributes': (*candidate.attributes, ('native_signal_type',signal_type))})
        parent = observed.get((row['source'], row.get('parent_item_id')))
        ingest_options = dict(context_ids=(parent,) if parent else (),
            directory=row['source']=='notion' and row['source_item_id']=='people-directory')
        identified=ingestor.ingest(candidate,viewer,key,**ingest_options)
        observed[(row['source'],row['source_item_id'])] = identified.evidence_id
        (OUT / f'{key}-identity.json').write_text(identified.identities.model_dump_json(indent=2))
        context=app.retrieval.bootstrap(tenant,viewer,BootstrapRequest(mode=BootstrapMode.ASSIMILATION,scope_id=RunId('state:'+key),trigger_evidence_id=identified.evidence_id))
        request=SemanticRunRequest(tenant_id=tenant,semantic_run_id=context.snapshot.scope_id,principal=viewer,mode=RunMode.ASSIMILATE,capabilities=frozenset({RunCapability.SEARCH,RunCapability.OBJECT_STATE}),context=context,config=config)
        (OUT / f'{key}-run-request.json').write_text(request.model_dump_json(indent=2))
        outcome=app.semantic_loop.run(request)
        (OUT / f'{key}-outcome.json').write_text(outcome.model_dump_json(indent=2))
        replay.append((candidate,key,request,outcome,ingest_options))
        observe(key)
        receipt['records'].append(dict(key=key,disposition=outcome.disposition,error_code=outcome.error_code))
        (OUT / 'receipt.json').write_text(json.dumps(receipt,indent=2))
        print('Completed',key,outcome.disposition,flush=True)
    before=snapshot(); calls_before=(identity.calls,model.calls)
    for candidate,key,request,outcome,ingest_options in replay:
        ingestor.ingest(candidate,viewer,key,**ingest_options)
        repeated=app.semantic_loop.run(request)
        assert repeated.model_copy(update={'replayed':False})==outcome.model_copy(update={'replayed':False})
    after=snapshot()
    receipt['replay']=dict(unchanged=before==after,extra_identity_calls=identity.calls-calls_before[0],extra_semantic_calls=model.calls-calls_before[1])
    (OUT/'replay-hashes.json').write_text(json.dumps(dict(before=before,after=after),indent=2))
    receipt['status']='completed_requires_semantic_review' if before==after and calls_before==(identity.calls,model.calls) else 'replay_failed'
except Exception as e:
    receipt.update(status='failed',error_type=type(e).__name__,error=str(e))
    import traceback
    traceback.print_exc()
finally:
    receipt.update(identity_calls=identity.calls,semantic_calls=model.calls)
    (OUT / 'receipt.json').write_text(json.dumps(receipt,indent=2))
    subprocess.run(['/opt/homebrew/bin/pg_dump','--dbname','postgresql:///'+name,'--file',str(OUT/'database.sql')],check=True)
    print(json.dumps(receipt,indent=2),flush=True)
