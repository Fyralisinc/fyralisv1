"""Record separate reviewer judgments and retire the unproven runtime candidate."""
import difflib
import hashlib
import json
from pathlib import Path
R=Path(__file__).parent
runtime=Path('src/fyralis/semantic_loop/scientific_learning.py')
manifest=json.loads((R/'manifest.json').read_text())
assert hashlib.sha256(runtime.read_bytes()).hexdigest()==manifest['candidate_runtime_sha256']
(R/'candidate-scientific-learning.py').write_bytes(runtime.read_bytes())
(R/'candidate.patch').write_text(''.join(difflib.unified_diff((R/'baseline-scientific-learning.py').read_text().splitlines(True),runtime.read_text().splitlines(True),fromfile='a/src/fyralis/semantic_loop/scientific_learning.py',tofile='b/src/fyralis/semantic_loop/scientific_learning.py')))
# Ratings are review of questions, NOT hypothetical conclusions. No blinded/independent claim.
notes={
 ('mixed-people','baseline'):[
  ([2,2,2,1,2],'Cross-project task versus ownership distinction; because phrasing invites stronger causal interpretation than needed.'),
  ([2,1,2,2,2],'Useful handback chronology, but much is already expressed in the Harbor/person State; narrower overlap with first question.'),
  ([2,2,2,2,2],'Connects technical enablement to distinct bounded customer acceptance with limitations retained.'),
  ([2,2,2,2,2],'Separates reviewability from resource approval using quota counterexample; exact why of unit disagreement may remain unknown.')],
 ('mixed-people','candidate'):[
  ([2,2,2,2,2],'Combines task assignment and explicit handback cases across three projects; useful consolidation.'),
  ([2,2,2,2,2],'Connects evidence completeness and evaluation boundaries; keeps quota limitation.'),
  ([2,1,2,2,2],'Bounded disclosure/acceptance sequence is useful but substantially stated in existing Harbor entries.'),
  ([2,2,2,1,1],'Potential documentation-versus-runtime connection; improved interpretation in Anchor is not directly observed. Wording corrections and doc sequence changes should not become measured effectiveness.')],
 ('cross-project','baseline'):[
  ([2,2,2,2,2],'Inputs make attempts interpretable, not necessarily successful; quota counterexample explicit.'),
  ([2,2,2,2,2],'Technical acceptance, feed enablement and customer outcome acceptance kept distinct.'),
  ([2,2,2,2,2],'Connects offset terms, collector gaps and display semantics without requiring runtime change.'),
  ([2,2,2,2,2],'Bounded contributions versus standing ownership across Anchor and Quarry.')],
 ('cross-project','candidate'):[
  ([2,2,2,2,2],'Essentially equivalent handoff-versus-quota question to baseline.'),
  ([2,2,2,2,2],'Essentially equivalent task-versus-ownership question, earlier in seed order.'),
  ([2,2,2,1,2],'Useful provenance-to-wording link; how gap shaped wording invites causal inference, though why_useful asks consistency. Baseline also connects these observations.'),
  ([2,2,2,2,2],'Essentially equivalent technical/customer gating question to baseline.')],
 ('sparse-repetition','candidate'):[
  ([2,1,1,2,1],'Correctly recognizes repeated same episode and does not resume old inquiry. New ownership-at-approval question is plausible but unavailable in packet; identifying its timing would not alone prove approval depended on it. Marginal investigation, not demonstrated false conclusion.')],
 ('held-out-company','baseline'):[
  ([2,2,2,2,2],'Retains corrected January duration, February convergence and bounded association.'),
  ([2,2,2,2,2],'Finds quieter external delivery dependency; preserves conditional targets and release scope.')],
 ('held-out-company','candidate'):[
  ([2,2,2,2,2],'Same supported temporal comparison; shared February condition is merely suggested, not observed or established.'),
  ([2,2,2,2,2],'Same external release constraint and conditional target connection as baseline.')],
}
review=[]
for (packet,arm),rows in notes.items():
 seeds=json.loads((R/f'{packet}-{arm}-result.json').read_text())['seeds']
 assert len(rows)==len(seeds)
 for seed,(ratings,note) in zip(seeds,rows):
  review.append({'packet':packet,'arm':arm,'ordinal':seed['ordinal'],'hypothesis':seed['hypothesis'],'ratings':dict(zip(['premise_support','added_understanding','usefulness','scope','answerable_consequential_uncertainty'],ratings)),'judgment':note})
(R/'adjudication-v1.json').write_text(json.dumps({'method':'Nonblinded implementer review, frozen rubric; one sample per arm. Ratings judge discovery questions, not tested insights. No statistical inference or admitted-write rate.','seeds':review,'no_seed_controls':[{'packet':'sparse-repetition','arm':'baseline','judgment':'Appropriately declines; no new comparison and original inquiry remains unresolved.'}]},indent=2))
metrics={}
for arm in ['baseline','candidate']:
 metrics[arm]={'seeds':0,'elapsed_seconds':0,'prompt_characters':0}
 for p in manifest['packets']:
  name=p['packet']
  metrics[arm]['seeds']+=len(json.loads((R/f'{name}-{arm}-result.json').read_text())['seeds'])
  metrics[arm]['elapsed_seconds']+=json.loads((R/f'{name}-{arm}-timing.json').read_text())['seconds']
  metrics[arm]['prompt_characters']+=len((R/'packets'/f'{name}-{arm}-prompt.txt').read_text())
summary={'decision':'Retain v22; lens candidate not adopted because discovery screen shows no clear incremental benefit. No broader investigation run.','physical_calls':8,'logical_calls':8,'timeouts':0,'retries':0,'repairs':0,'provider_free_tests':65,'production_search_calls':0,'db_writes':0,'hypothesis_tests':0,'persisted_insights':0,'token_usage':'not captured by this recorder; characters are not tokens','metrics':metrics,'limits':['one sample per arm, nonblinded self-review','two real Rook-run State subsets; two synthetic source projections, not independent real-company observations','discovery only, no insight yield or persistence/QA quality proof']}
(R/'summary.json').write_text(json.dumps(summary,indent=2))
runtime.write_bytes((R/'baseline-scientific-learning.py').read_bytes())
assert hashlib.sha256(runtime.read_bytes()).hexdigest()==manifest['baseline_runtime_sha256']
(R/'restoration.json').write_text(json.dumps({'runtime_sha256':hashlib.sha256(runtime.read_bytes()).hexdigest(),'exact_baseline_restored':True,'candidate_retained':'candidate.patch'},indent=2))
print(json.dumps(summary,indent=2))
