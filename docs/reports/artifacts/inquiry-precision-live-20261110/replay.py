"""Provider-free native recovery of the exact saved JSON receipts."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
import psycopg
from psycopg import sql

root=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('frozen_precision_driver',root/'driver.py')
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
path=Path(sys.argv[1]);data=json.loads(path.read_text())
def connect():return psycopg.connect(dbname=data['database'])
def fingerprint():
    result={}
    with connect() as c:
        for table in ('investigations','attempts','learning_batches','learning_seeds',
                      'object_local_state_entry_versions','human_requests','human_request_events'):
            rows=[json.dumps(r[0],sort_keys=True,default=str) for r in c.execute(
                sql.SQL('SELECT to_jsonb(t) FROM semantic_runs.{} t').format(sql.Identifier(table))).fetchall()]
            result[table]=dict(count=len(rows),sha256=hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest())
    return result
before=fingerprint();app=d.host(connect,d.NoModel(),data['mapping'])
runner=d.SharedIdentityBatchRunner(app,d.NoModel(),d.SEMANTIC)
assert app.human_inquiries.review_report(d.LEARNER,d.EvidenceId(data['report'])).result.replayed
for reply in data['replies']:
    assert app.human_inquiries.process_answer(d.LEARNER,d.EvidenceId(reply),runner=runner).result.replayed
for release in data['releases']:
    # Strict contracts distinguish JSON serialization from Python-native tuples/datetimes.
    saved=d.ReleasedQuestionAnswer.model_validate_json(json.dumps(release))
    assert d.ReleasedQuestionAnswer.model_validate_json(saved.model_dump_json())==saved
    app.answering.reauthorize(d.COLLEAGUE,saved,require_current_coverage=False)
after=fingerprint();assert before==after,'Native replay changed persisted semantic/delivery data'
receipt=dict(passed=True,models_blocked=True,source_to_same_inquiry_reviews_replayed=True,
             saved_answers_authorized=True,strict_json_roundtrip=True,native_tables_unchanged=True,
             native_tables=after,input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
             helper_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
d.save(root/'cold-replay-v2.json',receipt)
print(json.dumps(receipt,indent=2))
