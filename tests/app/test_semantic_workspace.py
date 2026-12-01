"""Small executable contract for rebased, execution-local context."""

import json

import pytest

from fyralis.app.semantic_workspace import (
    initial_workspace,
    prompt,
    response_schema,
    transition,
    validate_response,
)
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from tests.support.app_shared_identity_batch import CONFIG, decision, staged

PROJECT_SOURCE = "Start Project Lantern, our continuing cancellation-safe recovery project."
NO_EXTRA_STATE = "The project identity is established; no further State change is asserted."


def _response(workspace):
    return {
        "expected_revision": workspace["revision"],
        "expected_digest": workspace["context_digest"],
        "working_account": "The milestone is explicit; identity needs checking.",
        "open_needs": [
            {
                "id": "identity",
                "question": "Check existing Project Lantern identity.",
                "reason": "Avoid a duplicate Object.",
                "status": "open",
            }
        ],
        "pin_requests": [],
        "actions": [{"kind": "identity_lookup", "arguments_json": '{"sources":[]}'}],
    }


def test_pending_journal_changes_cas_digest_but_not_model_context():
    workspace = initial_workspace("access", ("evidence-1",))
    rendered = prompt(workspace, {"evidence": [{"handle": "h_1", "content": "fact"}]})
    pending = transition(workspace, pending_turn={"request_digest": "request", "response": None})
    assert pending["digest"] != workspace["digest"]
    assert pending["context_digest"] == workspace["context_digest"]
    assert prompt(pending, {"evidence": [{"handle": "h_1", "content": "fact"}]}) == rendered
    assert validate_response(_response(pending), pending)["parsed_actions"][0]["arguments"] == {
        "sources": []
    }


def test_old_turn_transcript_does_not_enter_next_prompt():
    workspace = initial_workspace("access", ("evidence-1",))
    later = transition(
        workspace,
        revision=1,
        phase="semantic",
        working_account="Current tentative account",
        new_material={"settled": True},
        turns=[{"private_prior_transcript": "MUST_NOT_REAPPEAR"}],
    )
    rendered = prompt(later, {"evidence": []}, staging_schema={"type": "object"})
    body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
    assert "MUST_NOT_REAPPEAR" not in rendered
    assert body["identity_sources"] is None
    assert body["workspace"]["new_material"] == {"settled": True}
    assert "search_memory before persisting its absence" in rendered
    assert "Each entry is one independently maintained" in rendered
    assert "a settled draft is finalized by the host" in rendered


def test_stale_response_and_oversized_account_are_rejected():
    workspace = initial_workspace("access", ("evidence-1",))
    stale = _response(workspace)
    stale["expected_digest"] = "old"
    with pytest.raises(ValueError, match="stale"):
        validate_response(stale, workspace)
    oversized = _response(workspace)
    oversized["working_account"] = "x" * 4_001
    with pytest.raises(ValueError, match="budget"):
        validate_response(oversized, workspace)
    assert response_schema()["properties"]["actions"]["items"]["properties"]["kind"]["enum"]


def test_read_only_actions_can_share_a_turn_but_mutations_cannot():
    workspace = initial_workspace("access", ("evidence-1",))
    response = _response(workspace)
    response["actions"].append(
        {"kind": "search_memory", "arguments_json": '{"questions":["milestone"]}'}
    )
    assert len(validate_response(response, workspace)["parsed_actions"]) == 2
    response["actions"][1]["kind"] = "apply_identity"
    with pytest.raises(ValueError, match="mutating actions"):
        validate_response(response, workspace)


def test_pin_passage_is_rehydrated_from_current_evidence_and_revocation_fails_closed():
    workspace = initial_workspace("access", ("evidence-1",))
    response = _response(workspace)
    response["pin_requests"] = [{"evidence": "h_1", "start": 2, "end": 6}]
    validate_response(response, workspace)
    pinned = transition(workspace, pins=response["pin_requests"])
    body = json.loads(
        prompt(pinned, {"evidence": [{"handle": "h_1", "content": "abcdefgh"}]}).split(
            "\nCURRENT REBASED TURN\n", 1
        )[1]
    )
    assert body["pinned_passages"] == [{"evidence": "h_1", "start": 2, "end": 6, "text": "cdef"}]
    with pytest.raises(ValueError, match="no longer currently authorized"):
        prompt(pinned, {"evidence": []})


def test_thirty_turn_rebase_stays_bounded_and_keeps_only_latest_result():
    workspace = initial_workspace("access", ("evidence-1",))
    rendered_sizes = []
    for ordinal in range(30):
        workspace = transition(
            workspace,
            revision=ordinal + 1,
            phase="semantic",
            working_account="Current account only.",
            new_material={"round": ordinal, "result": "x" * 1_000},
            turns=[*workspace["turns"], {"old_result": "SECRET" * 1_000}],
        )
        rendered = prompt(workspace, {"evidence": []}, staging_schema={"type": "object"})
        rendered_sizes.append(len(rendered))
        assert "SECRET" not in rendered
    assert max(rendered_sizes) - min(rendered_sizes) < 100


@pytest.mark.parametrize(
    "fault_case",
    [
        None,
        ("after_rebased_response", 1),
        ("after_rebased_action", 1),
        ("after_rebased_response", 3),
        ("after_rebased_action", 3),
        ("after_rebased_turn", 3),
    ],
)
@pytest.mark.parametrize("with_state", [False, True])
@pytest.mark.parametrize("selectors", [False, True])
def test_rebased_no_change_runs_identity_stage_and_finish_in_fresh_calls(
    connection_factory, tenant, fault_case, with_state, selectors
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our continuing cancellation-safe recovery project.",),
    )

    class RebasedModel:
        supports_identity_selectors = selectors

        def __init__(self):
            self.prompts = []

        def rebased_identity_turn(self, request, rendered, schema):
            self.prompts.append(rendered)
            body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
            workspace = body["workspace"]
            if workspace["phase"] == "identity" and len(self.prompts) == 1:
                if selectors:
                    assert "sparse-v1" in rendered
                    assert "BATCH IDENTITY: Read every source" in rendered
                    assert "Accepted replies preserve your source/local references" not in rendered
                    assert "candidate_coverage_complete" not in body["identity_sources"][0]
                    assert "candidates" not in body["identity_sources"][0]
                    assert '"occurrence":1' in body["actions"]["apply_identity"]
                kind, arguments = (
                    "identity_lookup",
                    {"sources": [{"source": "S1", "names": ["Project Lantern"]}]},
                )
            elif workspace["phase"] == "identity":
                assert body["identity_sources"][0]["completed_name_lookups"] == ["Project Lantern"]
                assert "candidate_coverage_complete" not in body["identity_sources"][0]
                proposal = (
                    {
                        "action": "create",
                        "mention": {"text": "Project Lantern", "occurrence": 1},
                        "targets": [],
                        "local_id": "N1",
                        "name": "Project Lantern",
                        "kind": "project",
                        "support": [],
                        "reason": "The source establishes a continuing recovery project.",
                        "author_fallback": False,
                    }
                    if selectors
                    else decision("create", "Project Lantern", PROJECT_SOURCE)
                )
                kind, arguments = (
                    "apply_identity",
                    {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {"proposals": [proposal]},
                            }
                        ],
                        "finish": True,
                    },
                )
            elif len(self.prompts) == 3:
                handle = body["current_context"]["trigger_evidence_handles"][0]
                candidate = {
                    "belief": None,
                    "question": "What is Project Lantern?",
                    "inherit_prior_support": False,
                    "disposition": "state",
                    "object": body["current_context"]["objects"][0]["object"],
                    "current_answer": "Project Lantern is a continuing cancellation-safe "
                    "recovery project.",
                    "admission_path": "direct_durable",
                    "consequence": "It establishes the project's ongoing purpose.",
                    "reason": None,
                    "basis_evidence_handles": [handle],
                }
                kind, arguments = (
                    "stage_state",
                    {
                        "identity_batch": None,
                        "source_reviews": [
                            {
                                "evidence": handle,
                                "existing_answer_comparison": "No existing answer changes.",
                                "candidates": [candidate] if with_state else [],
                                "no_additional_changes_reason": None
                                if with_state
                                else "Identity creation records the project; no additional State "
                                "is established.",
                            }
                        ],
                        "response": {
                            "kind": "finalize",
                            "objects": [],
                            "open_investigations": [],
                            "investigation_decisions": [],
                            "no_change_evidence_handles": [] if with_state else [handle],
                            "investigation_assessment": {
                                "disposition": "none",
                                "reason": "No uncertainty requiring investigation.",
                                "covered_investigation": None,
                            },
                        },
                    },
                )
            else:
                pytest.fail("a settled State draft should complete without another model turn")
            return {
                "expected_revision": workspace["revision"],
                "expected_digest": workspace["context_digest"],
                "working_account": "A new project was declared.",
                "open_needs": [],
                "pin_requests": [],
                "actions": [{"kind": kind, "arguments_json": json.dumps(arguments)}],
            }

    model = RebasedModel()
    seen = []
    reached = 0

    def fault(where):
        nonlocal reached
        if fault_case is not None and where == fault_case[0]:
            reached += 1
        if fault_case is not None and where == fault_case[0] and reached == fault_case[1]:
            seen.append(where)
            raise RuntimeError("injected rebased interruption")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode="rebased", fault=fault)
    if fault_case is not None:
        with pytest.raises(RuntimeError, match="injected rebased"):
            runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert bool(result.batch.terminal_outcome.object_state_receipt) == with_state
    assert len(model.prompts) == 3
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved is not None
    assert saved["request"]["contract"] == (
        "shared-identity-batch-v5-sparse-rebased"
        if selectors
        else "shared-identity-batch-v2-rebased"
    )
    assert (
        json.loads(model.prompts[2].split("\nCURRENT REBASED TURN\n", 1)[1])["identity_sources"]
        is None
    )
    assert runner.run(viewer, ids).replayed
    assert len(model.prompts) == 3


def test_rebased_search_receipt_recovers_without_spending_another_search_round(
    connection_factory, tenant
):
    from tests.retrieval.conftest import commit_evidence

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our continuing cancellation-safe recovery project.",),
    )
    commit_evidence(
        app.evidence,
        tenant,
        source="archive",
        item="basis",
        content="Project Lantern preserves cancellation epoch ordering.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )

    class SearchModel:
        calls = 0

        def rebased_identity_turn(self, request, rendered, schema):
            self.calls += 1
            body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
            workspace = body["workspace"]
            if self.calls == 1:
                actions = [
                    {
                        "kind": "search_memory",
                        "arguments_json": json.dumps(
                            {"questions": ["Project Lantern cancellation epoch ordering"]}
                        ),
                    },
                    {
                        "kind": "identity_lookup",
                        "arguments_json": json.dumps(
                            {"sources": [{"source": "S1", "names": ["Project Lantern"]}]}
                        ),
                    },
                ]
            elif self.calls == 2:
                assert workspace["new_material"]["action_results"][0]["search"]
                assert workspace["new_material"]["action_results"][1]["sources"]
                kind, arguments = (
                    "apply_identity",
                    {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        decision(
                                            "create",
                                            "Project Lantern",
                                            PROJECT_SOURCE,
                                        )
                                    ]
                                },
                            }
                        ],
                        "finish": True,
                    },
                )
            elif self.calls == 3:
                handle = body["current_context"]["trigger_evidence_handles"][0]
                kind, arguments = (
                    "stage_state",
                    {
                        "identity_batch": None,
                        "source_reviews": [
                            {
                                "evidence": handle,
                                "existing_answer_comparison": "No existing answer changes.",
                                "candidates": [],
                                "no_additional_changes_reason": NO_EXTRA_STATE,
                            }
                        ],
                        "response": {
                            "kind": "finalize",
                            "objects": [],
                            "open_investigations": [],
                            "investigation_decisions": [],
                            "no_change_evidence_handles": [handle],
                            "investigation_assessment": {
                                "disposition": "none",
                                "reason": "No unresolved operational question.",
                                "covered_investigation": None,
                            },
                        },
                    },
                )
            else:
                pytest.fail("a settled State draft should complete without another model turn")
            if self.calls != 1:
                actions = [{"kind": kind, "arguments_json": json.dumps(arguments)}]
            return {
                "expected_revision": workspace["revision"],
                "expected_digest": workspace["context_digest"],
                "working_account": "Project Lantern identity has been checked.",
                "open_needs": [],
                "pin_requests": [],
                "actions": actions,
            }

    seen = []

    def fault(where):
        if where == "after_rebased_action" and not seen:
            seen.append(where)
            raise RuntimeError("after durable Search receipt")

    model = SearchModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode="rebased", fault=fault)
    with pytest.raises(RuntimeError, match="durable Search"):
        runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 3
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved is not None and len(saved["searches"]) == 1


def test_sparse_rebased_identity_refresh_retains_existing_state_for_update(
    connection_factory, tenant, record_property
):
    from fyralis.evidence import EvidenceCandidate
    from tests.evidence.conftest import candidate
    from tests.support.app_joint_identity_state import setup
    from tests.support.providers_shared_identity_core import final

    app, ids, viewer, _, seed = setup(connection_factory, tenant)
    assert seed.run(viewer, ids).acknowledged
    source_text = "Project Lantern's delivery milestone moved to August 9."
    later: EvidenceCandidate = candidate(
        tenant, "decisions", "later-milestone", "1", order=2, content=source_text
    )
    later = later.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    source_id = app.evidence.append_for_identity(later, "held:later").evidence.evidence_id

    class Model:
        supports_identity_selectors = True

        def __init__(self):
            self.calls = 0
            self.old_entry = None

        def rebased_identity_turn(self, request, rendered, schema):
            self.calls += 1
            body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
            workspace = body["workspace"]
            context = body["current_context"]
            trigger = context["trigger_evidence_handles"][0]
            if self.calls == 1:
                assert "candidates" not in body["identity_sources"][0]
                kind = "identity_lookup"
                args = {"sources": [{"source": "S1", "names": ["Project Lantern"]}]}
            elif self.calls == 2:
                choices = workspace["new_material"]["sources"][0]["candidates"]
                assert len(choices) == 1
                assert "object_id" not in choices[0]
                kind = "apply_identity"
                args = {
                    "sources": [
                        {
                            "source": "S1",
                            "decisions": {
                                "proposals": [
                                    {
                                        "action": "match",
                                        "mention": {"text": "Project Lantern", "occurrence": 1},
                                        "targets": [choices[0]["selector"]],
                                        "local_id": None,
                                        "name": None,
                                        "kind": None,
                                        "support": [],
                                        "reason": "The existing project owns this milestone.",
                                        "author_fallback": False,
                                    }
                                ]
                            },
                            "withdrawal_reason": None,
                        }
                    ],
                    "finish": True,
                }
            elif self.calls == 3:
                assert "local_to_object_ids" not in workspace["new_material"]
                owner = next(
                    item
                    for item in context["objects"]
                    if item["canonical_name"] == "Project Lantern"
                )
                self.old_entry = owner["current_beliefs"][0]["belief"]
                kind = "read_evidence"
                args = {"reads": [{"evidence": trigger, "start": 0, "end": 10}]}
            elif self.calls == 4:
                owner = next(
                    item
                    for item in context["objects"]
                    if item["canonical_name"] == "Project Lantern"
                )
                assert self.old_entry == owner["current_beliefs"][0]["belief"]
                result = final(owner["object"])
                result["response"]["objects"][0]["beliefs"][0].update(
                    belief=self.old_entry,
                    stable_question=None,
                    current_answer=source_text,
                    admission_path="existing_consequence",
                    basis_evidence_handles=[trigger],
                )
                kind = "stage_state"
                args = {"identity_batch": None, **result}
            else:
                pytest.fail("settled State update should finish without another turn")
            return {
                "expected_revision": workspace["revision"],
                "expected_digest": workspace["context_digest"],
                "working_account": "Project Lantern has a revised milestone.",
                "open_needs": [],
                "pin_requests": [],
                "actions": [{"kind": kind, "arguments_json": json.dumps(args)}],
            }

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode="rebased")
    result = runner.run(viewer, (source_id,))
    assert result.acknowledged
    assert model.calls == 4
    assert result.batch.terminal_outcome.object_state_receipt is not None
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved is not None
    assert model.old_entry in saved["recovery"]["retained_state_entry_handles"]
    with connection_factory() as c:
        versions = c.execute(
            "SELECT entry_version_id,entry_version,operation,statement,predecessor_version_id "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND entry_id=%s ORDER BY entry_version",
            (str(tenant), model.old_entry),
        ).fetchall()
        canonical_before_replay = c.execute(
            "SELECT to_jsonb(v) FROM semantic_runs.object_local_state_entry_versions v "
            "WHERE tenant_id=%s ORDER BY entry_id,entry_version",
            (str(tenant),),
        ).fetchall()
    assert len(versions) == 2
    assert versions[-1][1] == versions[0][1] + 1
    assert versions[-1][2:] == ("revise", source_text, versions[0][0])
    record_property(
        "rebased_state_revision_proof",
        json.dumps(
            {
                "existing_entry": model.old_entry,
                "persisted_versions": versions,
                "saved_lookup_read_selections": saved["recovery"]["state_read_selections"],
                "saved_state_context_object_ids": saved["recovery"]["state_context_object_ids"],
            }
        ),
    )

    class NoMoreModel:
        supports_identity_selectors = True
        calls = 0

        def rebased_identity_turn(self, *args, **kwargs):
            self.calls += 1
            pytest.fail("Completed rebased replay must not invoke another model")

    cold_model = NoMoreModel()
    replay = SharedIdentityBatchRunner(
        app,
        cold_model,
        CONFIG,
        execution_mode="rebased",
    ).run(viewer, (source_id,))
    assert replay.replayed and replay.batch.terminal_outcome == result.batch.terminal_outcome
    assert model.calls == 4 and cold_model.calls == 0
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT to_jsonb(v) FROM semantic_runs.object_local_state_entry_versions v "
                "WHERE tenant_id=%s ORDER BY entry_id,entry_version",
                (str(tenant),),
            ).fetchall()
            == canonical_before_replay
        )
