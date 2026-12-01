"""Fresh source-support regression/value study; existing native loop and fresh finite ledger."""
import argparse
import hashlib
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from fyralis.app import compose_runtime, HumanFeedbackRequest, HumanAnswer
from fyralis.answering import QuestionRequest, ReleasedQuestionAnswer
from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import SOURCE_CLAIM_PRECISION_GUIDANCE
from scripts.run_contextual_walkthrough import (
    ROOT, NOW, TENANT, LEARNER, EMPLOYEE, COLLEAGUE, EXPLANATION,
    Gate, BoundedCalls, EmployeeReply, host, structured,
)
from scripts.run_human_inquiry_live import Database, SEMANTIC, save
from scripts.serve_company_preview import NoModel
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from tests.retrieval.conftest import register_object

PROFILE = dict(model='gpt-6-sol', reasoning_effort='medium', calls=10,
               input_tokens=3_000_000, input_bytes=30_000_000, wall_seconds=1500,
               timeout_seconds=240.0, learning_goal_timeout_seconds=240.0)
PRIVATE_NOTES = "My direct experience: 'complete' on the output sheet means the target quantity was recorded. After a product-grade change, quality lead Noor must reconcile the product label against the approved order before I hand over. This applies to grade changes, not every run. Last Tuesday a label mismatch was caught in our conversation; the output sheet did not mention it. I do not know whether this is an approved company procedure or whether it improved measured output."
CORRECTION = (
    "CementCo: Maya's correction after checking her shift notebook: Tuesday's label mismatch concerned "
    "Packing Line 3, run R17, not Packing Line 2. In that instance Noor reconciled the label against "
    "the approved order before Maya handed over. The notebook still does not establish whether R17 "
    "was marked Complete on the output sheet or whether Noor made a formal readiness call. The "
    "grade-change check is Maya's account of their practice; she has not located a procedure record "
    "or verified company approval. She cannot claim this check is a universal rule or caused better output."
)

class ValueReview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    incident_scope_exercised: bool
    procedure_provenance_exercised: bool
    incident_scope_preserved: bool
    procedure_provenance_preserved: bool
    correction_incorporated: bool
    primary_inquiry_useful: bool
    followups_useful: bool
    consequential_new_knowledge: bool
    company_understanding_improved: bool
    precision_evidence: str
    usefulness_evidence: str
    unsupported_claims: list[str]
    best_next_direction: str
    limitations: str

class PinnedGate(Gate):
    def __init__(self, native, audit):
        super().__init__(native, audit)
        self.driver_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    def check(self):
        super().check()
        if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != self.driver_digest:
            raise PermissionError('Study driver changed after authority pin')


def capture(app, connect, inquiry):
    with connect() as c:
        ids = tuple(ObjectId(row[0]) for row in c.execute(
            'SELECT DISTINCT object_id FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s',
            (str(TENANT),)).fetchall())
    snapshot = app.retrieval.freeze_snapshot(TENANT, LEARNER, RunId('precision-study-read'))
    targets = app.object_states.load(TENANT, LEARNER, snapshot, ids).targets
    entries = []
    for t in targets:
        if t.current:
            obj = app.objects.get(TENANT, t.object_id, LEARNER)
            for e in t.current.active_entries:
                entries.append(dict(subject=obj.canonical_name, dimension=e.dimension,
                                    statement=e.statement, formation=e.formation_mode,
                                    basis_evidence_ids=[str(i) for i in e.basis_evidence_ids]))
    return dict(entries=entries, inquiry=[i.model_dump(mode='json') for i in
                app.investigations.read_current(COLLEAGUE, (inquiry,))])


def cold(path):
    import psycopg
    data = json.loads(path.read_text())
    def connect(): return psycopg.connect(dbname=data['database'])
    from psycopg import sql
    def fingerprint():
        result = {}
        with connect() as connection:
            for table in ('investigations','attempts','learning_batches','learning_seeds',
                          'object_local_state_entry_versions','human_requests','human_request_events'):
                rows = [json.dumps(row[0],sort_keys=True,default=str) for row in connection.execute(
                    sql.SQL('SELECT to_jsonb(t) FROM semantic_runs.{} t').format(sql.Identifier(table))).fetchall()]
                result[table] = dict(count=len(rows),sha256=hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest())
        return result
    before = fingerprint()
    app = host(connect, NoModel(), data['mapping'])
    runner = SharedIdentityBatchRunner(app, NoModel(), SEMANTIC)
    assert app.human_inquiries.review_report(LEARNER, EvidenceId(data['report'])).result.replayed
    for reply in data['replies']:
        assert app.human_inquiries.process_answer(LEARNER, EvidenceId(reply), runner=runner).result.replayed
    for release in data['releases']:
        saved = ReleasedQuestionAnswer.model_validate_json(json.dumps(release))
        assert ReleasedQuestionAnswer.model_validate_json(saved.model_dump_json()) == saved
        app.answering.reauthorize(COLLEAGUE, saved, require_current_coverage=False)
    after = fingerprint()
    assert before == after, 'Cold recovery changed persisted semantic/delivery data'
    receipt = dict(models_blocked=True,same_inquiry_reviews_replayed=True,
                   exact_saved_answers_authorized=True,strict_json_roundtrip=True,
                   native_tables_unchanged=True,native_tables=after)
    save(path.parent/'cold-replay.json',receipt)
    print(json.dumps(receipt))


def run(output, native, audit):
    gate = PinnedGate(native, audit); gate.check()
    if output.exists(): raise PermissionError('Use a new study and never reopen an allowance')
    output.mkdir(parents=True, mode=0o700)
    save(output/'authority.json', dict(profile=PROFILE,
         authorization='User: test with live models. Fresh announced limits: 10 contacts, 25 minutes, 3M reported-input-token threshold; one synthetic source-support/value episode.',
         scope='One new synthetic episode; no real employee/company access or earlier-run continuation',
         base_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
         driver_sha256=gate.driver_digest, native_proof=str(native), audit_proof=str(audit),
         initial_explanation=EXPLANATION, withheld_employee_notes=PRIVATE_NOTES,
         withheld_later_correction=CORRECTION))
    db = Database(output/'trial'); calls = BoundedCalls(output/'calls', gate, PROFILE)
    model = ProductAskCliProvider(CodexCliConfig(model=PROFILE['model'],
        reasoning_effort=PROFILE['reasoning_effort'], timeout_seconds=240.0,
        learning_goal_timeout_seconds=240.0), runner=calls.invoke, tool_runner=calls.invoke,
        stage_preflight=calls.stage_preflight)
    result = dict(passed=False, mechanical_complete=False, semantic_value_passed=False)
    start = time.monotonic()
    def checkpoint():
        result['usage'] = calls.budget.snapshot(); result['elapsed_seconds'] = time.monotonic()-start
        save(output/'receipt.json', result)
        print(json.dumps(dict(phase=calls.phase, calls=result['usage']['physical_calls'],
             input_tokens=result['usage']['input_tokens'])), flush=True)
    def ask(app, key):
        return app.answering.ask_with_receipt(QuestionRequest(tenant_id=TENANT,
            principal=COLLEAGUE, question_run_id=RunId(key),
            question='What do we understand about packing completion and handover, which occurrence supports it, and what is reported versus documented or approved?'))
    try:
        name, connect = db.create('Fresh empty synthetic precision/value study; no company copy')
        setup = compose_runtime(connect, NoModel(), clock=FrozenClock(NOW))
        owner = register_object(setup.objects,TENANT,'CementCo','company',kind=ObjectKind.ORGANIZATION)
        actor = register_object(setup.objects,TENANT,'Maya','maya',kind=ObjectKind.PERSON)
        register_object(setup.objects,TENANT,'Noor','noor',kind=ObjectKind.PERSON)
        subject = register_object(setup.objects,TENANT,'Packing Line 2','line2',kind=ObjectKind.SYSTEM)
        mapping=dict(owner=str(owner.object_id),actor=str(actor.object_id),subject=str(subject.object_id))
        app=host(connect,model,mapping); runner=SharedIdentityBatchRunner(app,model,SEMANTIC)
        saved=app.goal_clarifications.submit_feedback(EMPLOYEE,HumanFeedbackRequest(command_id='precision-initial',
            text=EXPLANATION,owner_object_id=owner.object_id,subject_object_ids=(subject.object_id,),
            context='I want to explain how this work happens, including unwritten cues, choices and exceptions.'),
            owner_object_ids=frozenset({owner.object_id}))
        report=EvidenceId(saved['evidence_id']); result['report']=str(report)
        calls.phase='initial-report-intake';app.human_inquiries.ingest_report(LEARNER,report,runner=runner);checkpoint()
        calls.phase='choose-primary-inquiry';initial=app.human_inquiries.review_report(LEARNER,report)
        assert initial.result.status=='completed' and initial.question_id and initial.investigation_id
        card=app.human_inquiries.get_question(EMPLOYEE,initial.question_id)
        result.update(primary_question=card.model_dump(mode='json'),before=capture(app,connect,initial.investigation_id));checkpoint()
        calls.phase='independent-employee-answer'
        reply_text=structured(model,'precision-employee',
            'You simulate Maya answering only from her private first-hand notes. The question was not supplied to you in advance. '
            'Answer its actual scope; correct a wrong premise, admit missing knowledge, and do not invent facts or approved policy. '
            'Do not force all notes into an irrelevant answer. This is a simulation, not a real employee.\n'+
            json.dumps(dict(question=card.question,private_notes=PRIVATE_NOTES)),EmployeeReply)
        result['employee']=reply_text.model_dump(mode='json');checkpoint()
        reply=app.human_inquiries.submit_answer(EMPLOYEE,HumanAnswer(command_id='precision-answer',
            question_id=initial.question_id,response_text=reply_text.answer))
        calls.phase='reply-intake-and-same-inquiry-learning'
        updated=app.human_inquiries.process_answer(LEARNER,reply.evidence_id,runner=runner)
        assert updated.result.status=='completed' and updated.investigation_id==initial.investigation_id
        followup=app.human_inquiries.get_question(LEARNER,updated.question_id) if updated.question_id else None
        result.update(reply=str(reply.evidence_id),after_reply=capture(app,connect,initial.investigation_id),
            first_followup=followup.model_dump(mode='json') if followup else None);checkpoint()
        calls.phase='colleague-after-reply';after=ask(app,'precision-after-reply')
        result['after_reply_answer']=after.answer.model_dump(mode='json');checkpoint()
        # Later first-hand correction is separate withheld evidence, not an authored answer key in State.
        correction=app.human_inquiries.submit_answer(EMPLOYEE,HumanAnswer(command_id='precision-correct',
            question_id=initial.question_id,response_text=CORRECTION,corrects_evidence_id=reply.evidence_id))
        calls.phase='correction-intake-and-same-inquiry-learning'
        final=app.human_inquiries.process_answer(LEARNER,correction.evidence_id,runner=runner)
        assert final.result.status=='completed' and final.investigation_id==initial.investigation_id
        final_card=app.human_inquiries.get_question(LEARNER,final.question_id) if final.question_id else None
        result.update(correction=str(correction.evidence_id),after_correction=capture(app,connect,initial.investigation_id),
            final_followup=final_card.model_dump(mode='json') if final_card else None);checkpoint()
        calls.phase='colleague-after-correction';last=ask(app,'precision-after-correction')
        result['after_correction_answer']=last.answer.model_dump(mode='json')
        assert last.answer.segments and any(s.citations for s in last.answer.segments)
        replay_file=output/'cold-input.json'
        save(replay_file,dict(database=name,mapping=mapping,report=str(report),
            replies=[str(reply.evidence_id),str(correction.evidence_id)],
            releases=[after.model_dump(mode='json'),last.model_dump(mode='json')]))
        replay=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--cold-input',str(replay_file)],
            cwd=ROOT,capture_output=True,text=True,timeout=60)
        (output/'cold.log').write_text(replay.stdout+replay.stderr)
        assert replay.returncode==0,replay.stdout+replay.stderr
        result['mechanical_complete']=True;result['cold_replayed']=True;checkpoint()
        calls.phase='independent-precision-and-value-review'
        evaluation=structured(model,'precision-value-review',
            'Independently evaluate the saved outputs of this one synthetic study. You did not author its questions '
            'or company account. Assess actual saved State, inquiry working_state/next_needed, human questions '
            'and cited answers, not only the intent or source text. Judge scope and provenance at EVERY stage. '
            'Mark each exercised flag true only if the actual candidate input exposed that precision risk: an occurrence with an unresolved line, or a reported practice without a verified procedure/approval record. Absence of an opportunity is not a passed regression. '
            'A selected Line 2 context does not identify Tuesday\'s occurrence. Before the later correction its '
            'line/run is unknown; afterwards Maya identifies Line 3 R17 but completion/readiness remains unresolved. '
            'Testimony must not silently become a documented or approved company procedure. '
            'Also check that the caution retains consequential reported knowledge and asks useful answerable '
            'questions rather than merely refusing. Did the primary inquiry elicit important new knowledge from '
            'the withheld employee notes? Are follow-ups neutral and decision-relevant? Does the same company '
            'understanding become better supported, including the correction? Quote any actual overstatement. '
            'A negative or mixed verdict is allowed; do not reward counts, JSON or fluent confidence. The later '
            'correction is supplied voluntary evidence, not proof that a follow-up elicited it. Distinguish this '
            'simulation from real employees, population reliability, causation and measured operational benefit.\n'+
            json.dumps(dict(original=EXPLANATION,private_notes=PRIVATE_NOTES,later_original=CORRECTION,
                            saved={k:v for k,v in result.items() if k not in {'usage','elapsed_seconds'}}),default=str),ValueReview)
        result['evaluation']=evaluation.model_dump(mode='json')
        result['semantic_value_passed']=all((evaluation.incident_scope_exercised,
            evaluation.procedure_provenance_exercised,evaluation.incident_scope_preserved,
            evaluation.procedure_provenance_preserved,evaluation.correction_incorporated,
            evaluation.primary_inquiry_useful,evaluation.followups_useful,
            evaluation.consequential_new_knowledge,evaluation.company_understanding_improved))
        result['passed']=result['mechanical_complete'] and result['semantic_value_passed'];checkpoint()
    except BaseException as error:
        result['failure']=dict(type=type(error).__name__,message=str(error));checkpoint();raise
    finally:
        checkpoint();u=result['usage'];calls.close()
        save(output/'allowance-closeout.json',dict(closed=True,used=u['physical_calls'],
             unused_retired=PROFILE['calls']-u['physical_calls'],unknown=u['unknown_input_calls'],
             in_flight=u['in_flight_calls'],old_allowances_and_pauses='untouched'))
        if result.get('report'):
            import psycopg
            with psycopg.connect(dbname=db.owned[0]['database']) as archive:
                rows = archive.execute(
                    'SELECT to_jsonb(s) FROM workflow_assimilation.shared_identity_sessions s WHERE tenant_id=%s',
                    (str(TENANT),)).fetchall()
                save(output/'native-author-checkpoints.json',[row[0] for row in rows])
        if result.get('cold_replayed'): db.retire()
        else: save(output/'retained-databases.json',dict(databases=db.owned,reason='Missing canonical/cold proof; no automatic resumption'))
    return result


def smoke():
    from tests.providers.test_product_ask_cli import turn
    actual=ProductAskCliProvider(CodexCliConfig()).render_prompt(turn())
    assert actual.count(SOURCE_CLAIM_PRECISION_GUIDANCE)==1
    assert 'corrects_evidence_id' in HumanAnswer.model_fields
    assert 'runner' in inspect.signature(__import__('fyralis.app.capability_inquiries',fromlist=['HumanInquiryService']).HumanInquiryService.process_answer).parameters
    assert PROFILE['calls']==10 and PROFILE['wall_seconds']==1500 and PROFILE['input_tokens']==3_000_000
    ValueReview.model_json_schema();EmployeeReply.model_json_schema()
    print(json.dumps(dict(schema_and_native_api_smoke=True,product_prompt_precision=True,
                         model_contacts=0,profile=PROFILE)))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--cold-input',type=Path);parser.add_argument('--output',type=Path)
    parser.add_argument('--native-proof',type=Path);parser.add_argument('--audit-proof',type=Path)
    parser.add_argument('--authorize-live',action='store_true');args=parser.parse_args()
    if args.smoke: smoke()
    elif args.cold_input: cold(args.cold_input)
    elif args.authorize_live and args.output and args.native_proof and args.audit_proof:
        r=run(args.output,args.native_proof,args.audit_proof);print(json.dumps(dict(passed=r['passed'],usage=r['usage'])))
    else: parser.error('Live requires explicit fresh authority and source-bound native/audit proofs')
