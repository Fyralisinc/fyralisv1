"""Replay actual completed journals, then exercise normal question answering."""
import json
import sys
import psycopg
from psycopg.rows import dict_row
import run
from fyralis.answering import QuestionRequest
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.scientific_learning import ScientificLearningFrontierRequest, ScientificLearningSeedRequest

def state():
    with psycopg.connect(run.DB,row_factory=dict_row) as c:
        return c.execute("SELECT * FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND formation_mode='synthesized' ORDER BY learning_sequence",(run.TENANT,)).fetchall()

def journal_digest():
    with psycopg.connect(run.DB) as c:
        result={}
        for table in ['runs','attempts','searches','object_local_state_effects','object_local_state_entry_versions','investigations','learning_batches','learning_seeds','learning_checkpoints','background_learning_jobs']:
            rows=c.execute(f'SELECT to_jsonb(t) FROM semantic_runs.{table} t WHERE tenant_id=%s ORDER BY to_jsonb(t)::text',(run.TENANT,)).fetchall()
            result[table]=run.hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest()
        return result

app,rec=run.runtime()
if '--baseline' not in sys.argv:
    result=json.loads((run.ROOT/'worker-result.json').read_text())
    assert result['status']=='completed',result
    with psycopg.connect(run.DB,row_factory=dict_row) as c:
        job=c.execute('SELECT * FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s ORDER BY through_batch_count DESC LIMIT 1',(run.TENANT,)).fetchone()
    run.save('published-state.json',state())
    before=journal_digest(); calls=rec.calls
    frontier=app.scientific_learning_loop.run_frontier_once(ScientificLearningFrontierRequest(tenant_id=run.TENANT,learning_run_id=job['job_id'],learning_scope='background-learning-v1',principal=run.PRINCIPAL,observed_through_sequence=job['observed_through_sequence']))
    assert frontier.replayed
    replayed=[]
    for seed in frontier.seed_ids:
        outcome=app.scientific_learning_loop.run_next_seed(ScientificLearningSeedRequest(tenant_id=run.TENANT,learning_scope='background-learning-v1',principal=run.PRINCIPAL,snapshot=RetrievalSnapshot.model_validate_json(json.dumps(job['snapshot'])),seed_id=seed,observed_through_sequence=job['observed_through_sequence'],fallback_owner_object_id=job['fallback_owner_object_id']))
        assert outcome.replayed
        replayed.append(outcome.model_dump(mode='json'))
    worker=app.learning_worker.run_once(run.PRINCIPAL,fallback_owner_object_id=run.OWNER)
    assert worker['status']=='not_due'
    assert rec.calls==calls and before==journal_digest()
    run.save('learning-replay.json',{'frontier':frontier.model_dump(mode='json'),'seeds':replayed,'worker':worker,'no_additional_calls':True,'journals_unchanged':True})
else:
    run.ROOT=run.ROOT/'baseline'
    run.ROOT.mkdir(exist_ok=True)
    run.DB='postgresql:///fyralis_focus_e2e_control_20260909a'
    app,rec=run.runtime()
    rec.limit=20-len(list(run.ROOT.parent.glob('physical-*')))

question=QuestionRequest(tenant_id=run.TENANT,question_run_id='focused-learning-e2e-ownership-qa',principal=run.PRINCIPAL,question='What can we conclude about project ownership from the August changes in Harbor and Quarry, and what remains uncertain?')
run.save('qa-request.json',question.model_dump(mode='json'))
answer=app.answering.ask(question)
run.save('qa-answer.json',answer.model_dump(mode='json'))
before=journal_digest();calls=rec.calls
again=app.answering.ask(question.model_copy(update={'snapshot':answer.snapshot}))
assert again.replayed and again.rendered_text==answer.rendered_text
assert calls==rec.calls and before==journal_digest()
run.save('qa-replay.json',{'no_additional_calls':True,'journals_unchanged':True,'same_answer':True,'replayed':again.replayed})
with psycopg.connect(run.DB,row_factory=dict_row) as c:
    journal=c.execute('SELECT * FROM semantic_runs.runs WHERE tenant_id=%s AND semantic_run_id=%s',(run.TENANT,question.question_run_id)).fetchone()
    run.save('qa-journal.json',journal)
print(answer.rendered_text,flush=True)
