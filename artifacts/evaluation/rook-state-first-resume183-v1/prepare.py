import hashlib
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from scripts.run_rook_demo import *
from fyralis.workflows.batch_store import _digest
from repair_config import RepairConfig
parent=ROOT/'artifacts/evaluation/rook-main-resume167-v1/run'
run=ROOT/'artifacts/evaluation/rook-state-first-resume183-v1/run'
assert not run.exists()
old=read(parent/'frozen.json'); cursor=read(parent/'cursor.json')
assert cursor['state']['next_ordinal']==184 and cursor['next_operation']==53
assert operations(*pilot_inputs())[53]['indexes'][0]==183
proof=preflight()
with psycopg.connect('postgresql:///'+old['database'],row_factory=dict_row) as c:
    failed=c.execute("SELECT * FROM workflow_assimilation.batches WHERE status='retryable'").fetchall()
    assert len(failed)==1
    batch=failed[0]
    old_versions=c.execute('SELECT retrieval_version,prompt_version,protocol_version FROM semantic_runs.runs WHERE semantic_run_id=%s',(batch['semantic_run_id'],)).fetchone()
    retrieval_version=old_versions['retrieval_version']
    members=c.execute('SELECT * FROM workflow_assimilation.batch_members WHERE batch_id=%s ORDER BY ordinal',(batch['batch_id'],)).fetchall()
    assert len(members)==5
    assert c.execute('SELECT count(*) AS n FROM evidence.items').fetchone()['n']==188
config=RepairConfig.model_validate({**old['config'],'physical_call_limit':144})
original=RepairConfig.model_validate(old['config'])
def digest(conf, historical=False):
    return _digest(dict(semantic_execution=conf.semantic_config(state_only=True).model_copy(update=(old_versions if historical else {'retrieval_version':retrieval_version})).model_dump(mode='json'),workflow_max_attempts=2,policy_id=batch['policy_id'],target_size=batch['target_size']))
assert digest(original, historical=True)==batch['config_digest']
database='fyralis_rook_state183_'+uuid.uuid4().hex[:10]
with psycopg.connect('postgresql:///postgres',autocommit=True) as c:
    c.execute(sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(database),sql.Identifier(old['database'])))
with psycopg.connect('postgresql:///'+database) as c:
    c.execute("UPDATE workflow_assimilation.batches SET status='retryable', config_digest=%s,terminal_outcome=NULL,completed_at=NULL WHERE batch_id=%s AND status='retryable'",(digest(config),batch['batch_id']))
    c.execute("UPDATE evidence.route_outbox SET status='pending',published_at=NULL,claimed_by=NULL,lease_until=NULL WHERE event_id=ANY(%s)",([m['event_id'] for m in members],))
    assert c.execute("SELECT count(*) FROM evidence.route_outbox WHERE status='pending'").fetchone()[0]==5
write(run/'preflight.json',proof)
write(run/'frozen.json',{**old,'runtime_digest':proof['runtime_digest'],'database':database,'config':config.model_dump(mode='json'),'embedding_cap':410})
write(run/'parent-cursor.json',cursor)
cursor['state'].update(configuration_digest=config.digest(),runtime_digest=proof['runtime_digest'],corpus_digest=proof['runtime_digest'],database_identity=hashlib.sha256(('postgresql:///'+database).encode()).hexdigest())
write(run/'cursor.json',cursor)
write(run/'continuation.json',dict(parent_run=str(parent),parent_database=old['database'],checkpointed_records=183,stored_evidence=188,reopened_batch=json.loads(json.dumps(batch,default=str)),exact_members=json.loads(json.dumps(members,default=str)),semantic_repairs=4,policy='User-authorized State-first continuation in a preserved database clone. Only the five pending deliveries and failed batch config are refreshed; original attempts and all completed batches preserved.',caps='144 model /410 embedding remaining; independent Learning114 model /235 embedding. Current tested State-first runtime explicitly replaces prior fingerprint.'))
print(database)
