"""Fail fast at the real native boundary without weakening State support.

Raw Evidence and observed State are deliberately different support views. A genuine
original quote with the right State ID is still invalid under the current contract;
the author needs local, reference-specific correction before canonical admission.
Reference-only capability support is a separate, not-yet-implemented wire contract.
"""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop.capabilities import CapabilityPublication
from fyralis.semantic_loop.errors import SemanticRunConflict
from tests.semantic_loop.conftest import evidence_ledger, object_registry  # noqa: F401
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.fixture
def support_view_flow(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    request,
):
    """Correct a real source-view mistake, preserving the entire authored program."""
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    scenario = getattr(request, "param", None)
    reference_only = scenario in {"reference_only", "reference_authority", "exact_target"}
    expected_versions = (
        5 if scenario == "exact_target" else 2 if scenario == "reference_authority" else 1
    )
    loop, frontier, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    handles = LearningHandles()
    question = discovery = None
    report = {}
    account = "Preserve the bounded reported work; execution reliability remains unproven."

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        async def invoke():
            async with client(command, environment) as sdk:
                chosen = await sdk.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                model.discover_learning(discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not chosen.is_error, chosen
                seed_id = chosen.structured_content["seed_ids"][0]
                context = question.current()
                entry = context.trajectories[0].entries[0]
                original = await sdk.call_tool(
                    "read_learning_source",
                    {"seed_id": seed_id, "source_locator": entry.source_metadata[0].source_locator},
                )
                assert not original.is_error, original
                assert original.structured_content["next_offset"] is None
                raw_quote = original.structured_content["context"]["evidence"][0]["content"]
                assert raw_quote and raw_quote not in entry.statement
                canonical = _publication(context).model_dump(mode="json")
                canonical["command_id"] = "support-view-correction"
                canonical["changes"][0]["episode"] = {
                    "key": "reported-episode",
                    "summary": "The participant reported this bounded review work.",
                    "step_status": {"report": "reported_done"},
                    "support": [
                        {"entry_version_id": entry.entry_version_id, "quote": entry.statement}
                    ],
                }
                # Validate the existing canonical shape, not an imaginary future API.
                CapabilityPublication.model_validate_json(json.dumps(canonical))
                correct_wire = handles.display(
                    authored_capability_publication(
                        CapabilityPublication.model_validate_json(json.dumps(canonical))
                    )
                )
                wrong_wire = json.loads(json.dumps(correct_wire))
                wrong_wire["changes"][0]["episode"]["support"][0]["quote"] = raw_quote
                if reference_only:
                    # Proposed capability-only wire law. This invokes today's real
                    # tool and decoder; no unimplemented runtime API is imported.
                    # Strict scientific LearningObservation remains unchanged.
                    wrong_wire = json.loads(json.dumps(correct_wire))
                    change = wrong_wire["changes"][0]
                    supports = [
                        *change["assessment"]["observations"],
                        *change["episode"]["support"],
                    ]
                    supports.extend(
                        item for step in change["definition"]["steps"] for item in step["support"]
                    )
                    for observation in supports:
                        observation.pop("quote")
                report["reference"] = wrong_wire["changes"][0]["episode"]["support"][0][
                    "entry_version_id"
                ]
                saved = await sdk.call_tool(
                    "finish_learning_explanation",
                    {"seed_id": seed_id, "explanation": account},
                )
                assert saved.structured_content["status"] == "explanation_saved", saved
                before = basis_checks.call_count
                rejected = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {"seed_id": seed_id, "publication": wrong_wire},
                )
                report["rejected"] = rejected.structured_content
                report["invalid_basis_checks"] = basis_checks.call_count - before
                report["retained_account"] = question.current().working_explanation
                with connection_factory() as connection:
                    report["versions_after_rejection"] = connection.execute(
                        "SELECT count(*) FROM semantic_runs.capability_versions"
                    ).fetchone()[0]
                if reference_only and rejected.structured_content.get("status") == "published":
                    report["published"] = rejected.structured_content
                else:
                    corrected = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {"seed_id": seed_id, "publication": correct_wire},
                    )
                    report["published"] = corrected.structured_content
                if scenario in {"exact_target", "reference_authority"}:
                    published_record = report["published"]["capabilities"][0]["record"]
                    identifier = published_record["capability_id"]
                    episode = {
                        "key": "later",
                        "summary": "Later bounded work was reported.",
                        "step_status": {"report": "reported_done"},
                        "support": [{"entry_version_id": report["reference"]}],
                    }

                    def edit(version, operation="episode", **fields):
                        return handles.display(
                            {
                                "changes": [
                                    {
                                        "key": "targeted-edit",
                                        "operation": operation,
                                        "target": {"capability_id": identifier, "version": version},
                                        **fields,
                                    }
                                ],
                            }
                        )

                    if scenario == "reference_authority":
                        import psycopg

                        proposed = edit(1, episode=episode)
                        evidence_id = handles.decode(original.structured_content)["evidence_ids"][0]
                        with connection_factory() as connection:
                            connection.execute(
                                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                                "WHERE evidence_id=%s",
                                (evidence_id,),
                            )
                        with pytest.raises((PermissionError, SemanticRunConflict)):
                            question.publish_capabilities(handles.decode(proposed))
                        with connection_factory() as connection:
                            assert connection.execute(
                                "SELECT count(*) FROM semantic_runs.capability_versions"
                            ).fetchone() == (1,)
                            connection.execute(
                                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                                "WHERE evidence_id=%s",
                                (evidence_id,),
                            )
                            connection.execute("""CREATE FUNCTION public.fail_capability_version()
                                RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
                                RAISE EXCEPTION 'injected capability version failure'; END; $$""")
                            connection.execute("""CREATE TRIGGER fail_capability_version
                                BEFORE INSERT ON semantic_runs.capability_versions FOR EACH ROW
                                EXECUTE FUNCTION public.fail_capability_version()""")
                        with pytest.raises(
                            psycopg.errors.RaiseException,
                            match="injected capability version failure",
                        ):
                            question.publish_capabilities(handles.decode(proposed))
                        with connection_factory() as connection:
                            assert connection.execute(
                                "SELECT count(*) FROM semantic_runs.capability_publications"
                            ).fetchone() == (1,)
                            assert connection.execute(
                                "SELECT count(*) FROM semantic_runs.capability_versions"
                            ).fetchone() == (1,)
                            assert connection.execute(
                                "SELECT count(*) FROM semantic_runs.goal_gap_changes "
                                "WHERE event_kind='learning_capability'"
                            ).fetchone() == (1,)
                            connection.execute(
                                "DROP TRIGGER fail_capability_version "
                                "ON semantic_runs.capability_versions"
                            )
                            connection.execute("DROP FUNCTION public.fail_capability_version()")
                        retried = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": proposed},
                        )
                        assert retried.structured_content["status"] == "published", retried
                        report["authority_and_rollback"] = True
                    else:
                        first_edit = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": edit(1, episode=episode),
                            },
                        )
                        assert first_edit.structured_content["status"] == "published", first_edit
                        # Preserve the durable writer's acknowledged-command fence
                        # using the actual host-normalized publication, never a model ID.
                        args, kwargs = publication_calls.call_args
                        changed_canonical = args[3].model_dump(mode="json")
                        changed_canonical["changes"][0]["episode"]["summary"] = (
                            "Do not replace acknowledged work."
                        )
                        from fyralis.semantic_loop.capabilities import CapabilityPublicationRejected

                        with pytest.raises(
                            CapabilityPublicationRejected,
                            match="Cannot replace an acknowledged",
                        ):
                            canonical_publish(
                                *args[:3],
                                CapabilityPublication.model_validate_json(
                                    json.dumps(changed_canonical)
                                ),
                                **kwargs,
                            )
                        replayed_edit = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": edit(1, episode=episode)},
                        )
                        assert replayed_edit.structured_content["status"] == "published", (
                            replayed_edit
                        )
                        assert (
                            replayed_edit.structured_content["capabilities"][0]["record"]["version"]
                            == 2
                        )
                        changed_ack = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": edit(
                                    1,
                                    episode={
                                        **episode,
                                        "summary": "Do not replace acknowledged work.",
                                    },
                                ),
                            },
                        )
                        assert changed_ack.structured_content["status"] == "rejected", changed_ack
                        assert "Stale capability version" in json.dumps(
                            changed_ack.structured_content
                        )
                        stale = edit(
                            1, episode={**episode, "summary": "Explicitly corrected later report."}
                        )
                        stale_result = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": stale},
                        )
                        assert stale_result.structured_content["status"] == "rejected", stale_result
                        assert "Stale capability version" in json.dumps(
                            stale_result.structured_content
                        )
                        stale["changes"][0]["target"] = handles.display(
                            {"target": {"capability_id": identifier, "version": 2}}
                        )["target"]
                        fixed = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": stale},
                        )
                        assert fixed.structured_content["status"] == "published", fixed
                        grounding = json.loads(json.dumps(correct_wire["changes"][0]["assessment"]))
                        grounding["scope"] = "Preserve the bounded account after a later report."
                        revised = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": edit(3, "revise", assessment=grounding),
                            },
                        )
                        assert revised.structured_content["status"] == "published", revised
                        retired = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": edit(4, "retire"),
                            },
                        )
                        assert retired.structured_content["status"] == "published", retired
                        report["exact_target_correction"] = True
                output = model.test_learning_hypothesis(question.current())
                effect = handles.display(native_effect(output, question.current()))
                effect.pop("capability_review", None)
                final = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": seed_id,
                        "result": effect,
                    },
                )
                report["final"] = final.structured_content
                report["authored_definition"] = canonical["changes"][0]["definition"]
                report["authored_episode"] = canonical["changes"][0]["episode"]
                report["finished"] = True

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return provider.run_learning_pass_with_tools(discovery_request, select, capture)

    canonical_publish = loop.capabilities.publish
    with (
        patch.object(loop.capabilities, "publish", wraps=canonical_publish) as publication_calls,
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        patch.object(
            loop.capabilities, "_authorize_basis", wraps=loop.capabilities._authorize_basis
        ) as basis_checks,
    ):
        result = loop.run_pass_with_tools(frontier, seed_request)

    # Check outside native completion recovery; swallowed client assertions cannot
    # turn a broken transport interaction into a successful proof.
    assert report.get("finished"), report
    if not reference_only or report["rejected"].get("status") != "published":
        assert report["rejected"]["status"] == "rejected", report
        if not reference_only:
            assert report["rejected"]["remaining_corrections"] == 2
        assert report["versions_after_rejection"] == 0
    assert report["retained_account"] == account
    assert report["published"]["status"] == "published", report
    assert report["final"]["status"] == "accepted", report
    assert result.outcomes[0].disposition == "learned_belief"
    assert len(result.outcomes[0].capability_writes) == expected_versions

    fresh_model = ScientificModel()
    fresh = restart(loop, fresh_model)
    replay = fresh.run_pass_with_tools(frontier, seed_request)
    assert replay.replayed and replay.outcomes == result.outcomes
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    ref = result.outcomes[0].capability_writes[-1]
    record = fresh.capabilities.get(seed_request.principal, ref, review=False).record
    definition = record.definition.model_dump(mode="json")
    episode = record.episodes[0].model_dump(mode="json")
    assert episode.pop("definition_version") == 1

    def selected_support(value):
        if isinstance(value, dict):
            return {key: selected_support(item) for key, item in value.items() if key != "quote"}
        if isinstance(value, list):
            return [selected_support(item) for item in value]
        return value

    if reference_only and report["rejected"].get("status") == "published":
        # A new reference-only record need not synthesize legacy quotation text.
        # Preserve every authored semantic field and exact selected support ID.
        assert selected_support(definition) == selected_support(report["authored_definition"])
        assert selected_support(episode) == selected_support(report["authored_episode"])
    else:
        assert definition == report["authored_definition"]
        assert episode == report["authored_episode"]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (expected_versions,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)
    return report


def test_support_view_correction_publishes_preserved_program_and_cold_replays(support_view_flow):
    """Containment is accompanied by successful bounded native correction."""
    assert support_view_flow["final"]["status"] == "accepted"


def test_support_view_feedback_identifies_exact_path_and_issued_reference(support_view_flow):
    feedback = support_view_flow["rejected"]
    issues = feedback["issues"]
    issue = next(
        (item for item in issues if item.get("path") == "/changes/0/episode/support/0/quote"), None
    )
    assert issue is not None, feedback
    assert support_view_flow["reference"] in json.dumps(issue), issue
    assert "observed-State" in issue["message"], issue


def test_support_view_mismatch_is_rejected_before_canonical_basis_work(support_view_flow):
    assert support_view_flow["invalid_basis_checks"] == 0, support_view_flow["rejected"]


@pytest.mark.parametrize("support_view_flow", ["reference_only"], indirect=True)
def test_native_capability_support_selects_issued_state_without_retyping_quote(support_view_flow):
    """Desired new capability-only contract, exercised at the existing native tool."""
    assert support_view_flow["rejected"]["status"] == "published", support_view_flow["rejected"]


@pytest.mark.parametrize("support_view_flow", ["exact_target"], indirect=True)
def test_exact_issued_targets_bind_metadata_preserve_cas_and_complete_native_correction(
    support_view_flow,
):
    assert support_view_flow["exact_target_correction"]


@pytest.mark.parametrize("support_view_flow", ["reference_authority"], indirect=True)
def test_reference_only_support_retains_withdrawal_and_atomic_rollback_controls(support_view_flow):
    assert support_view_flow["authority_and_rollback"]
