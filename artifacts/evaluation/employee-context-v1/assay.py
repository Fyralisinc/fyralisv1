"""Read-only employee-context assay. Saved State packets, no runtime changes."""
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryRequest, LearningFrontierEntry, LearningHypothesisRequest, LearningOwnerCandidate, normalize_learning_discovery, validate_learning_discovery, render_learning_discovery_prompt, render_learning_hypothesis_prompt
from fyralis.semantic_loop.learning import LearningTrajectory, LearningStateEntryVersion
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent

def save(p,x):p.write_text(json.dumps(x,indent=2,default=str)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def sample(rows,limit):
    # First and last per stable State question, then remaining chronological versions.
    groups=defaultdict(list)
    for x in rows:groups[x['entry_id']].append(x)
    chosen={}
    for g in groups.values():
        for x in (g[0],g[-1]):chosen[x['entry_version_id']]=x
    for x in rows:
        if len(chosen)>=limit:break
        chosen[x['entry_version_id']]=x
    return sorted(chosen.values(),key=lambda x:x['learning_sequence'])[:limit]

def prepare():
    assert not (R/'manifest.json').exists()
    source=Path('artifacts/evaluation/rook-full-semantic-review-v1/learning-discovery.json')
    historical=json.loads(source.read_text())
    ordinary=LearningDiscoveryRequest.model_validate(historical[-1]['model_request'],strict=False)
    rows=json.loads((R/'snapshot-state.json').read_text());byid={x['entry_version_id']:x for x in rows}
    objects=json.loads((R/'objects.json').read_text());obj={x['object_id']:x for x in objects}
    luis=next(x['object_id'] for x in objects if x['canonical_name']=='Luis Ortega')
    linked=[x for x in rows if x['object_id']==luis or luis in x['grounded_object_ids']]
    oldids={x.entry_version_id for x in ordinary.frontier_entries}
    assert oldids <= byid.keys(), 'Historical frontier not wholly snapshot visible'
    missing=[x for x in linked if x['entry_version_id'] not in oldids]
    extra=sample(missing,64-len(oldids))
    expanded=tuple(sorted((*ordinary.frontier_entries,*(LearningFrontierEntry(learning_sequence=x['learning_sequence'],entry_id=x['entry_id'],entry_version_id=x['entry_version_id'],object_id=x['object_id'],object_name=x['canonical_name'],dimension=x['dimension'],statement=x['statement'],grounded_object_ids=tuple(x['grounded_object_ids'])) for x in extra)),key=lambda x:x.learning_sequence))
    candidate=ordinary.model_copy(update={'frontier_entries':expanded})
    metrics={}
    for arm,request in [('ordinary',ordinary),('history',candidate)]:
        (R/f'{arm}-discovery-request.json').write_text(request.model_dump_json(indent=2))
        (R/f'{arm}-discovery-prompt.txt').write_text(render_learning_discovery_prompt(request))
        ids={e.entry_version_id for e in request.frontier_entries}
        focus=[x for x in linked if x['entry_version_id'] in ids]
        groups=defaultdict(list)
        for x in focus:groups[x['object_id']].append(x)
        cases=[]
        for owner,entries in groups.items():
            selected=sample(entries,8)
            versions=tuple(sorted((LearningStateEntryVersion(object_id=x['object_id'],state_version=x['state_version'],state_effect_digest=x['state_effect_digest'],entry_version_id=x['entry_version_id'],dimension=x['dimension'],statement=x['statement'],source_lineage_ids=tuple(x['basis_evidence_ids'])) for x in selected),key=lambda x:(str(x.object_id),x.state_version,x.entry_version_id)))
            cases.append(LearningTrajectory(trajectory_id='employee-context:'+owner,episode_id=owner,access_scope_digest=entries[0]['access_scope_digest'],context_truncated=len(entries)>len(selected),entries=versions))
        owners=list(dict.fromkeys([luis,*sorted(groups)]))[:8]
        q=LearningHypothesisRequest(seed_id='controlled-employee-question',hypothesis='What bounded understanding of Luis Ortega\'s contributions and changing responsibilities across the observed company work can be established from this history?',why_useful='Connect this employee\'s observed contributions and responsibility changes across time and projects, distinguishing demonstrated work from formal ownership and identifying what the history does not establish. Do not infer personal traits, performance, or expertise from visibility alone.',trajectories=tuple(sorted(cases,key=lambda x:x.trajectory_id)),owner_candidates=tuple(LearningOwnerCandidate(object_id=o,object_name=obj[o]['canonical_name'],object_kind=obj[o]['object_kind']) for o in owners))
        (R/f'{arm}-employee-request.json').write_text(q.model_dump_json(indent=2))
        (R/f'{arm}-employee-prompt.txt').write_text(render_learning_hypothesis_prompt(q))
        metrics[arm]={'frontier_entries':len(ids),'employee_linked_frontier_entries':len(focus),'owners':sorted(groups),'hypothesis_context_entries':sum(len(t.entries) for t in cases)}
    save(R/'audit.json',{'employee':luis,'public_history_entries':len(rows),'employee_history_versions':len(linked),'ordinary_employee_versions':len([x for x in linked if x['entry_version_id'] in oldids]),'missing_versions':len(missing),'added_versions':[x['entry_version_id'] for x in extra],'metrics':metrics,'historical_discovery_counts':[{'frontier':len(h['model_request']['frontier_entries']),'employee_mentions':sum('Luis Ortega' in x['statement'] for x in h['model_request']['frontier_entries'])} for h in historical]})
    save(R/'manifest.json',{'model':'gpt-5.6-sol','effort':'medium','timeout':300,'logical_calls':4,'physical_cap':6,'runtime_sha256':sha(Path('src/fyralis/semantic_loop/scientific_learning.py')),'packets':{p.name:sha(p) for p in R.glob('*request.json')},'snapshot_sha256':sha(R/'snapshot-state.json'),'historical_source_sha256':sha(source),'caveats':['Ordinary saved frontier under current v22 prompt, not original old prompt','History arm adds selected employee history; no statement rewriting or new sources','Targeted hypothesis is evaluator supplied equally to both arms; tests capability, not autonomous selection','No production Search, persistence or QA; source lineage/access preserved at saved cutoff','More context and employee selection are a bundled intervention; not equal token or attention control']})
    (R/'rubric.md').write_text('''# Frozen evaluation criteria
Discovery: does any question explicitly examine Luis across projects/time, beyond a generic ownership rule? Count and quote first such question; no desired wording requirement. Assess retained early work, role boundaries and open-inquiry duplication.
Controlled hypothesis: assess chronological integration, concrete contribution versus role distinction, cross-project connection, preservation of proposal/effective/handback dates and appropriate uncertainty; prohibit inferred expertise rank, bottleneck, motives or causality without cases. 0/1/2 per dimension. Existing assessment must pass unchanged if a learned belief is proposed; count repeated versions as history, not independent events. No automatic insight success from a plausible proposal. Search requests are recorded as unmet retrieval needs, not answered with invented empty history.
No output-based prompt tuning. Four calls in order ordinary discovery, history discovery, history controlled test, ordinary controlled test. Timeout retry only with same request, six total attempts. No production adoption from a packet comparison.
''')
    print(json.dumps(metrics),flush=True)

def run():
    m=json.loads((R/'manifest.json').read_text());assert sha(Path('src/fyralis/semantic_loop/scientific_learning.py'))==m['runtime_sha256']
    recorder=RecordingTransport(R,limit=6);recorder.calls=len(list(R.glob('physical-*')))
    provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=recorder)
    for arm,stage in [('ordinary','discovery'),('history','discovery'),('history','employee'),('ordinary','employee')]:
        dest=R/f'{arm}-{stage}-result.json'
        if dest.exists():continue
        p=R/f'{arm}-{stage}-request.json';assert sha(p)==m['packets'][p.name]
        discovery=stage=='discovery';cls=LearningDiscoveryRequest if discovery else LearningHypothesisRequest
        req=cls.model_validate_json(p.read_text());call=provider.discover_learning if discovery else provider.test_learning_hypothesis
        print('Starting',arm,stage,flush=True);start=time.monotonic()
        try:out=call(req)
        except Exception as exc:
            save(R/f'{arm}-{stage}-error-{recorder.calls}.json',{'error':str(exc)})
            if not any(x in str(exc).lower() for x in ['timeout','timed out']):raise
            out=call(req)
        save(R/f'{arm}-{stage}-raw.json',out.model_dump(mode='json'))
        if discovery:
            out=normalize_learning_discovery(req,out);validate_learning_discovery(req,out)
        elif out.decision=='learned_belief':
            entries={e.entry_version_id:e.statement for t in req.trajectories for e in t.entries}
            assessed=assess_learning_meaning(out.assessment,observed_statements=entries,related_entry_ids=frozenset(entries),owner_ids=frozenset(o.object_id for o in req.owner_candidates),operation='add',target_entry_version_id=None,target_owner_id=None)
            save(R/f'{arm}-assessment.json',assessed.model_dump(mode='json'))
        save(dest,out.model_dump(mode='json'));save(R/f'{arm}-{stage}-timing.json',{'seconds':time.monotonic()-start,'physical_calls':recorder.calls})
        print('Completed',arm,stage,len(out.seeds) if discovery else out.decision,flush=True)
    print('COMPLETE',recorder.calls,flush=True)
if __name__=='__main__':{'prepare':prepare,'run':run}[sys.argv[1]]()
