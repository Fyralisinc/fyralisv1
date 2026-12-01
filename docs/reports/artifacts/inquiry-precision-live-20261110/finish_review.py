"""Use only the originally authorized tenth contact after provider-free exact saved replay."""
import ast
import hashlib
import importlib.util
import json
import time
from pathlib import Path

root=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('frozen_precision_driver',root/'driver.py')
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
run=root/'run';out=root/'final-review'
old=json.loads((run/'receipt.json').read_text());usage=json.loads((run/'calls/usage.json').read_text())
closed=json.loads((run/'allowance-closeout.json').read_text());cold=json.loads((root/'cold-replay-v2.json').read_text())
assert closed['closed'] and usage['physical_calls']==9
assert not usage['unknown_input_calls'] and not usage['in_flight_calls']
assert cold['passed'] and cold['native_tables_unchanged'] and cold['models_blocked']
assert cold['input_sha256']==hashlib.sha256((run/'cold-input.json').read_bytes()).hexdigest()
remaining_wall=1500-(time.time()-(run/'calls/allowance.json').stat().st_mtime)-5
assert remaining_wall>0
profile={**d.PROFILE,'calls':1,'input_tokens':min(100_000,2_000_000-usage['input_tokens']),
         'input_bytes':min(1_000_000,30_000_000-usage['prompt_bytes']-usage['response_schema_bytes']-usage['mcp_response_bytes']),
         'wall_seconds':min(300,remaining_wall)}
assert profile['input_tokens']>0 and profile['input_bytes']>0
class FinalGate(d.PinnedGate):
    def __init__(self,*args):
        super().__init__(*args);self.final_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    def check(self):
        super().check()
        assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==self.final_sha
        assert json.loads((run/'calls/usage.json').read_text())==usage
        assert time.time()-(run/'calls/allowance.json').stat().st_mtime<1500

g=d.ROOT/'docs/reports/artifacts/inquiry-precision-live-20261110/gates'
gate=FinalGate(g/'native-proof.json',g/'learning-audit.json');gate.check()
assert not out.exists();out.mkdir(mode=0o700)
d.save(out/'authority.json',dict(profile=profile,scope='Independent review only; no repeat intake, Learning or answer generation',
    authorization='The original direct user request and declared 10-contact/25-minute/2M study bounds include this final review.',
    original_allowance='Closed nine-contact ledger and retired unused entry remain unchanged; one fresh contact is capped by original aggregate authority.',
    aggregate_caps=dict(calls=10,input_tokens=2_000_000,wall_seconds=1500),previous_usage=usage,
    original_start_wall=(run/'calls/allowance.json').stat().st_mtime,
    driver_sha256=hashlib.sha256((root/'driver.py').read_bytes()).hexdigest(),finish_sha256=gate.final_sha,
    cold_replay_sha256=hashlib.sha256((root/'cold-replay-v2.json').read_bytes()).hexdigest()))
calls=d.BoundedCalls(out/'calls',gate,profile);calls.phase='independent-precision-and-value-review'
model=d.ProductAskCliProvider(d.CodexCliConfig(model=profile['model'],reasoning_effort=profile['reasoning_effort'],timeout_seconds=240.0),
    runner=calls.invoke,tool_runner=calls.invoke,stage_preflight=calls.stage_preflight)
# Reuse the predeclared, frozen review rubric; omit unrelated harness-status fields.
node=next(n for n in ast.walk(ast.parse((root/'driver.py').read_text())) if isinstance(n,ast.Call)
          and isinstance(n.func,ast.Name) and n.func.id=='structured'
          and len(n.args)>1 and isinstance(n.args[1],ast.Constant) and n.args[1].value=='precision-value-review')
assert isinstance(node.args[2],ast.BinOp) and isinstance(node.args[2].left,ast.Constant)
rubric=node.args[2].left.value
keys=('primary_question','before','employee','after_reply','first_followup','after_reply_answer',
      'after_correction','final_followup','after_correction_answer')
observed={k:old[k] for k in keys}
result=dict(passed=False,mechanical_complete=True,cold_replayed=True)
try:
    review=d.structured(model,'precision-value-review',rubric+json.dumps(dict(original=d.EXPLANATION,
          private_notes=d.PRIVATE_NOTES,later_original=d.CORRECTION,saved=observed),default=str),d.ValueReview)
    result['evaluation']=review.model_dump(mode='json')
    result['semantic_value_passed']=all((review.incident_scope_exercised,review.procedure_provenance_exercised,
        review.incident_scope_preserved,review.procedure_provenance_preserved,review.correction_incorporated,
        review.primary_inquiry_useful,review.followups_useful,review.consequential_new_knowledge,
        review.company_understanding_improved))
    result['passed']=result['semantic_value_passed']
finally:
    result['usage']=calls.budget.snapshot();result['aggregate_physical_calls']=9+result['usage']['physical_calls']
    result['aggregate_input_tokens']=usage['input_tokens']+result['usage']['input_tokens']
    result['aggregate_elapsed_seconds']=time.time()-(run/'calls/allowance.json').stat().st_mtime
    assert result['aggregate_physical_calls']<=10
    calls.close();d.save(out/'receipt.json',result)
    d.save(out/'allowance-closeout.json',dict(closed=True,used=result['usage']['physical_calls'],
        unused_retired=1-result['usage']['physical_calls'],unknown=result['usage']['unknown_input_calls'],
        in_flight=result['usage']['in_flight_calls'],original_ledger_unchanged=True))
    db=d.Database(run/'trial');db.owned=json.loads((run/'trial/databases.json').read_text());db.retire()
    print(json.dumps(result,indent=2),flush=True)
