import json,time,hashlib
from pathlib import Path
from dataclasses import asdict
from fyralis.providers import CodexCliConfig,CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest,validate_learning_assessment_references
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from scripts.run_changing_company_story import RecordingTransport
R=Path(__file__).parent
source=Path('artifacts/evaluation/focused-learning-e2e-v1')
company='obj_e3e51b6cf53051167b936aaeaaf83005'
rec=RecordingTransport(R,limit=4)
provider=CodexCliProvider(CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=rec)
summary={}
(R/'rubric.md').write_text('Frozen before calls: failed Relay/Harbor comparison should recognize issued company owner for its bounded supported relationship; Harbor control should keep Harbor as the more specific owner. Preserve scope and evidence, do not introduce universal policy or causal claims. No hard-coded owner assignment or model-output repair. Reference and meaning assessment must pass. Two single samples establish a bounded regression signal, not population reliability or actual database publication.\n')
for key,n in [('cross-project',3),('specific-project',2)]:
 raw=json.loads((source/f'call-{n:03}-test_learning_hypothesis-request.json').read_text())
 for owner in raw['owner_candidates']:
  if owner['object_id']==company:owner['is_company_fallback']=True
 req=LearningHypothesisRequest.model_validate_json(json.dumps(raw))
 restored=req.model_dump(mode='json')
 for owner in restored['owner_candidates']:owner.pop('is_company_fallback',None)
 assert restored==json.loads((source/f'call-{n:03}-test_learning_hypothesis-request.json').read_text())
 (R/f'{key}-request.json').write_text(req.model_dump_json(indent=2))
 start=time.monotonic();print('Starting',key,flush=True)
 try:
  out=provider.test_learning_hypothesis(req)
 except Exception as e:
  (R/f'{key}-error.json').write_text(json.dumps({'type':type(e).__name__,'error':str(e)}))
  if not any(x in str(e).lower() for x in ['timeout','timed out']):raise
  out=provider.test_learning_hypothesis(req)
 (R/f'{key}-result.json').write_text(out.model_dump_json(indent=2))
 validate_learning_assessment_references(req,out)
 assessment=None
 if out.assessment is not None and out.decision=='learned_belief':
  observed={e.entry_version_id:e.statement for t in req.trajectories for e in t.entries}
  a=assess_learning_meaning(out.assessment,observed_statements=observed,related_entry_ids=frozenset(observed)|frozenset(e.entry_version_id for e in req.active_synthesized_entries),owner_ids=frozenset(o.object_id for o in req.owner_candidates),operation='add')
  assessment={'rejection_reasons':a.rejection_reasons,'grounding_cases':a.assessed_grounding_case_count}
 summary[key]={'decision':out.decision,'owner':out.assessment.owner_object_id if out.assessment else None,'assessment':assessment,'seconds':time.monotonic()-start}
 (R/'live-summary.json').write_text(json.dumps(summary,indent=2))
 print('Completed',key,summary[key],flush=True)
