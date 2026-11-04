import json
from pathlib import Path
from types import SimpleNamespace
import psycopg
from scripts import run_changing_company_story as story
from scripts.run_practical_company_story import Embeddings
from scripts.run_world_model_prompt_comparison import load_module
from fyralis.app.companyyear import MutableCorpusClock
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import runtime
from fyralis.semantic_loop.types import SemanticTurnResponse

root=Path('/Users/rachinkalakheti/Documents/ChatGPT/fyralis-knowledge-preservation/artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint3-20260908T165854Z')
source=Path('artifacts/evaluation/practical-company-story-v1/live-revised-baseline-20260908T160010241608Z')
rows=list(map(json.loads,(source/'model-calls.jsonl').read_text().splitlines()))
request=next(r['request'] for r in rows if r['event']=='started' and r['ordinal']==25)
response=next(r['response'] for r in rows if r['event']=='completed' and r['ordinal']==25)
snapshot=RetrievalSnapshot.model_validate_json(json.dumps(request['context']['snapshot']))
frozen=json.loads((root/'frozen.json').read_text())
config=story.CorpusExecutionConfig.model_validate_json(json.dumps(frozen['config']))
state=SimpleNamespace(**json.loads((root/'state.json').read_text()))
def connect():return psycopg.connect('postgresql:///'+frozen['database'])
policy=load_module(Path('benchmarks/knowledge_preservation_v1/baseline-semantic-policy.py'),'baseline_qa_recovery')
runtime.trusted_instructions=policy.trusted_instructions
transport=story.RecordingTransport(root,limit=4)
provider=story.CodexCliProvider(story.CodexCliConfig(model='gpt-5.6-sol',reasoning_effort='medium',timeout_seconds=300),runner=transport)
model=story.RecordingModel(provider,provider,root/'qa-model-calls.jsonl',True)
class Recover:
    used=False
    def deliberate(self,turn):
        if not self.used:
            self.used=True
            (root/'saved-search-replay.json').write_text(json.dumps({'origin':'recorded baseline call25','request':turn.model_dump(mode='json'),'response':response},indent=2))
            return SemanticTurnResponse.model_validate_json(json.dumps(response))
        return model.deliberate(turn)
embeddings=Embeddings(root)
executor=story.CompanyYearCorpusExecutor.compose(connect,config=config,clock=MutableCorpusClock(snapshot.frozen_at),model=Recover(),state_embedding_transport=embeddings)
q={**json.loads((source/'KQ3-answer.json').read_text()),'bootstrap_max_characters':100000}
before=story.inspect_database(connect,state.tenant_id)
answer=story.ask_question(executor,state,q,config,snapshot=snapshot)
counts=(transport.calls,embeddings.calls)
replay=story.ask_question(executor,state,q,config,snapshot=answer.snapshot)
assert replay.replayed and counts==(transport.calls,embeddings.calls)
after=story.inspect_database(connect,state.tenant_id)
assert before['state_versions']==after['state_versions']
receipt={'completed':True,'physical_calls':transport.calls,'embedding_calls':embeddings.calls,'replayed_search_call':25,'replay_call_free':True,'state_unchanged':True,'runtime_digest':story.source_digest(),'answer':answer.model_dump(mode='json')}
(root/'KQ3-recovery-answer.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({k:v for k,v in receipt.items() if k!='answer'}),flush=True)
