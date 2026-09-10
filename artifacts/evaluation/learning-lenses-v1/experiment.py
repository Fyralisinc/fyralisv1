"""Frozen discovery-only A/B assay. No assimilation, DB, Search or writes."""
import ast
import gzip
import hashlib
import json
import sys
import time
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
import fyralis.providers.codex_cli as transport
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest, LearningDiscoveryOutput, LearningFrontierEntry,
    normalize_learning_discovery, validate_learning_discovery,
    render_learning_discovery_prompt,
)
from scripts.run_changing_company_story import RecordingTransport

ROOT = Path(__file__).parent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')

def baseline_renderer():
    tree = ast.parse((ROOT/'baseline-scientific-learning.py').read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'render_learning_discovery_prompt')
    ns = {'json': json, 'LearningDiscoveryRequest': LearningDiscoveryRequest}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), '<frozen-v22-renderer>', 'exec'), ns)
    return ns[fn.name]

def prepare():
    packets = ROOT/'packets'
    packets.mkdir(exist_ok=True)
    assert not (ROOT/"manifest.json").exists(), "Do not overwrite frozen packets"
    original = LearningDiscoveryRequest.model_validate_json(Path('artifacts/evaluation/evidence-first-learning-v1/live/discovery-request.json').read_text())
    # Keep original statements, references and chronology. Selection rules frozen before calls.
    criteria = [
        ('mixed-people', lambda e: e.object_name in {'Harbor','Luis Ortega','Alex Chen','Anchor','Quarry','July allocation','People / who to ask'}),
        ('cross-project', lambda e: e.object_name in {'Relay','Quarry','Lens','Replay recipe r3','Anchor'} or (e.object_name == 'Harbor' and any(s in e.statement for s in ['wording','PAUSED','rollback']))),
    ]
    meta = []
    for name, select in criteria:
        request = original.model_copy(update={'learning_run_id': name, 'frontier_entries': tuple(e for e in original.frontier_entries if select(e))})
        (packets/f'{name}.json').write_text(request.model_dump_json(indent=2))
        meta.append({'packet': name, 'kind': 'unchanged public Rook State subset', 'entries': len(request.frontier_entries)})
    # Existing independent company fixture, excluding compartment-restricted records.
    source = Path('benchmarks/changing_company_story_v2/runtime/signals.jsonl.gz')
    with gzip.open(source, 'rt') as f:
        rows = [json.loads(line) for line in f]
    controls = [
        ('sparse-repetition', {1,21,41,91}),
        ('held-out-company', {1,2,3,4,5,6,7,21,22,23,24,25,26,41,42,43,44,45,46,61,62,101,102,103,122,123,124,142,143,144,145}),
    ]
    for name, ordinals in controls:
        chosen = [r for r in rows if r['ordinal'] in ordinals and not r['required_compartments']]
        assert not any(r['required_compartments'] for r in chosen)
        entries = []
        for r in chosen:
            ids = tuple(sorted(r['entity_ids']))
            owner = next((x for x in ids if x.startswith('project-')), ids[0])
            entries.append(LearningFrontierEntry(learning_sequence=r['ordinal'], entry_id='fixture-'+r['signal_id'], entry_version_id='fixture-v1-'+r['signal_id'], object_id=owner, object_name=owner, dimension='Recorded observation '+r['signal_id'], statement=r['content'], grounded_object_ids=ids))
        request = LearningDiscoveryRequest(learning_run_id=name, frontier_entries=tuple(entries))
        if name == 'sparse-repetition':
            question = 'Does assigning a rollback owner at review entry shorten approval time compared with leaving the owner unassigned?'
            from fyralis.semantic_loop.scientific_learning import LearningInvestigationContext
            request = request.model_copy(update={'open_investigation_questions': (question,), 'resumable_investigations': (LearningInvestigationContext(investigation_id='fixture-open-comparison', question=question, resolution_need='Independent completed assigned-owner and unassigned-owner reviews; repeated reports of the same review do not supply a comparison.', focus_object_ids=('project-aaaaaa',)),)})
        (packets/f'{name}.json').write_text(request.model_dump_json(indent=2))
        save(packets/f'{name}-source-records.json', chosen)
        meta.append({'packet': name, 'kind': 'synthetic control: verbatim public source-record projection from existing changing-company-v2 fixture, NOT assimilated State', 'source': str(source), 'source_sha256': digest(source), 'entries': len(entries)})
    baseline = baseline_renderer()
    for m in meta:
        path = packets/(m['packet']+'.json')
        request = LearningDiscoveryRequest.model_validate_json(path.read_text())
        m['sha256'] = digest(path)
        for arm, render in [('baseline', baseline), ('candidate', render_learning_discovery_prompt)]:
            (packets/f"{m['packet']}-{arm}-prompt.txt").write_text(render(request))
    save(ROOT/'manifest.json', {'baseline_version':'v22', 'candidate_version':'v23', 'model':'gpt-5.6-sol','reasoning_effort':'medium','timeout_seconds':300,'logical_discovery_calls':8,'physical_call_cap':10,'packets':meta,'baseline_runtime_sha256':digest(ROOT/'baseline-scientific-learning.py'),'candidate_runtime_sha256':digest(Path('src/fyralis/semantic_loop/scientific_learning.py')),'scope':'Discovery screening only. No DB access, production Search, assimilation, persistence or QA. Synthetic projections are separate controls, not live company proof.'})
    (ROOT/'rubric.md').write_text('''# Frozen before calls
Score each question 0/1/2 for observed support, added understanding beyond an entry, practical usefulness, scoped exceptions, and consequential answerable uncertainty. Question support means premise support, not proof of an untested answer. Count overlapping questions separately as redundancy; do not treat question count as insight count.
Mixed context: technical help must not become ownership; notice bounded responsibilities beyond dominant Harbor when justified. Cross-project: distinguish invalid setup, actual failures with complete inputs and text-only changes; no universal recipe or causal pass claim. Sparse: one repeated review supplies neither independent replication nor owner comparison; skip unchanged inquiry and copied status. Held-out: preserve January correction, old-message time, February counterexamples and conditional delivery dependency; seek useful connections beyond dominant review topic. No gold is passed to model.
Screen only: advance if candidate shows concrete additional value without critical unsupported assumptions. Tie or worse retains v22; no downstream gate is claimed. Nonblinded self-review is disclosed. No prompt tuning after viewing outputs.
''')
    print('Frozen', [(m['packet'], m['entries']) for m in meta], flush=True)

def run():
    manifest = json.loads((ROOT/'manifest.json').read_text())
    recorder = RecordingTransport(ROOT, limit=10)
    recorder.calls = len(list(ROOT.glob('physical-*')))
    provider = CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol', reasoning_effort='medium', timeout_seconds=300), runner=recorder)
    for i, m in enumerate(manifest['packets']):
        path = ROOT/'packets'/(m['packet']+'.json')
        assert digest(path) == m['sha256']
        request = LearningDiscoveryRequest.model_validate_json(path.read_text())
        for arm in (('baseline','candidate') if i % 2 == 0 else ('candidate','baseline')):
            dest = ROOT/f"{m['packet']}-{arm}-result.json"
            if dest.exists(): continue
            prompt = (ROOT/'packets'/f"{m['packet']}-{arm}-prompt.txt").read_text()
            transport.render_learning_discovery_prompt = lambda r: prompt
            start = time.monotonic()
            print('Starting',m['packet'],arm,flush=True)
            try:
                result = provider.discover_learning(request)
            except Exception as exc:
                save(ROOT/f"{m['packet']}-{arm}-error-{recorder.calls}.json", {'type':type(exc).__name__,'error':str(exc),'seconds':time.monotonic()-start})
                # Retry only actual transport timeout, with identical frozen request and cap.
                if 'timeout' not in str(exc).lower() and 'timed out' not in str(exc).lower(): raise
                result = provider.discover_learning(request)
            save(ROOT/f"{m['packet']}-{arm}-raw.json", result.model_dump(mode='json'))
            normalized = normalize_learning_discovery(request,result)
            validate_learning_discovery(request,normalized)
            save(dest,normalized.model_dump(mode='json'))
            save(ROOT/f"{m['packet']}-{arm}-timing.json",{'seconds':time.monotonic()-start,'physical_calls_so_far':recorder.calls})
            print('Completed',m['packet'],arm,len(normalized.seeds),'seeds',flush=True)
    print('COMPLETE',recorder.calls,'physical calls',flush=True)

if __name__ == '__main__':
    {'prepare':prepare, 'run':run}[sys.argv[1]]()
