"""Campaign fixture preflight uses actual offline import and canonical setup, no provider."""

import json
from pathlib import Path

import pytest

from scripts.support.assimilation_fail_fast_cases import load_case, prepare_case, read_case
from scripts.support.assimilation_fail_fast_oracles import structural_receipt


def _assert_seed_source_custody(prepared, rows):
    """Check the manually reviewed fixture facts against their actual cited records.

    These exact fixture quotes catch source-selection mistakes. They are not an
    automatic semantic grader for arbitrary model output.
    """
    sources = {row["evidence_id"]: row["content"] for row in rows["evidence.items"]}
    history = next(
        key
        for key, body in sources.items()
        if "North Mill release owner Mira Chen coordinates Kiln A commissioning" in body
    )
    inspection = next(
        key
        for key, body in sources.items()
        if "The completed Kiln A inspection was reviewed by Arun Rao" in body
    )
    assert "Kiln A QA is scheduled November 3, 2026." in sources[history]
    assert "Kiln A commissioning by November 20, 2026." in sources[history]
    assert "Mill B is rated 80 t/h; actual wet-feed throughput is unmeasured." in sources[history]
    assert (
        "fulfil a60 t/h Mill B wet-feed request only after actual feasibility is established"
        in sources[history]
    )
    assert (
        "reviewed by Arun Rao on October 10, 2026. Its inspection Goal is closed."
        in sources[inspection]
    )
    if prepared.case_id == "L3":
        assert "Jira NM-17 tracks this existing Kiln A commissioning outcome" in sources[history]
    for row in rows["semantic_runs.object_local_state_entry_versions"]:
        support = row["basis_evidence_ids"]
        assert len(support) == 1
        body = sources[support[0]]
        if row["entry_id"].startswith("seed-kiln-"):
            assert support == [history]
        elif row["entry_id"].startswith("seed-mill-"):
            if prepared.case_id == "L2" and row["entry_id"] != "seed-mill-0":
                assert "All Mill B configuration checks C000 through C260 are recorded" in body
                assert "none of those checks is evidence of current throughput." in body
                number = int(row["entry_id"].removeprefix("seed-mill-")) - 1
                assert 0 <= number <= 260
                assert row["statement"] == (
                    f"Mill B configuration check C{number:03} is recorded; "
                    "it is not evidence of current throughput."
                )
            else:
                assert row["statement"] in body
                if prepared.case_id != "L2":
                    assert support == [history]
        else:
            assert row["entry_id"].startswith("seed-monitoring-")
            assert "mill-watch channel carries Mill B monitoring observations" in body
            assert (
                "Monitoring controls 00 through 21 each have this recorded interpretation:" in body
            )
            assert row["statement"] in body
    for version in rows["semantic_runs.goal_versions"]:
        record = version["record"]
        inspection_goal = record["goal_id"] == prepared.goals["inspection"]
        expected = inspection if inspection_goal else history
        assert record["supporting_evidence_ids"] == [expected]
        assert record["operation_evidence_ids"] == [expected]
        assert version["contextual_object_ids"] == record.get("contextual_object_ids", [])
        assert version["contextual_object_ids"] == (
            [prepared.objects["engineer"]]
            if inspection_goal
            else [prepared.objects["release_owner"], prepared.objects["engineer"]]
            if record["goal_id"] == prepared.goals["commissioning"]
            else []
        )
        if prepared.case_id == "L3" and record["goal_id"] == prepared.goals["commissioning"]:
            assert prepared.objects["qa_issue"] in version["grounded_object_ids"]
    seeds = rows["semantic_runs.investigation_seed_evidence"]
    if prepared.case_id == "L6":
        assert len(seeds) == 1
        assert seeds[0]["investigation_id"] == prepared.inquiry_id
        assert seeds[0]["evidence_id"] == history
    else:
        assert seeds == []
    proof_root = Path(
        "artifacts/assimilation-fail-fast-live-20261027/fixture-provenance-fix/fixture-readback"
    )
    proof_root.mkdir(parents=True, exist_ok=True)
    (proof_root / (prepared.case_id + "-baseline.json")).write_text(
        json.dumps(rows, indent=2, default=str)
    )
    (proof_root / (prepared.case_id + "-case.json")).write_text(
        json.dumps(prepared.to_dict(), indent=2, default=str)
    )


def test_l1_fixture_is_native_isolated_and_has_no_model_calls(connection_factory, tmp_path):
    prepared = prepare_case(
        connection_factory, "L1", tmp_path / "l1", campaign_id="fixture-preflight"
    )
    rows = read_case(connection_factory, prepared)
    _assert_seed_source_custody(prepared, rows)
    assert len(prepared.source_ids) == 1
    assert prepared.objects["engineer"] != prepared.objects["namesake"]
    assert len(rows["semantic_runs.goal_versions"]) == 4
    assert len(rows["semantic_runs.object_local_state_entry_versions"]) == 3
    assert all(r["tenant_id"] == prepared.tenant_id for r in rows["evidence.items"])
    assert all(r["source_locator"].startswith("slack://") for r in rows["evidence.items"])
    assert (tmp_path / "l1" / "incoming" / "spool" / "capture-manifest.json").exists()
    assert load_case(tmp_path / "l1" / "case.json") == prepared
    check = structural_receipt(
        "L1",
        rows,
        rows,
        objects=prepared.objects,
        goals=prepared.goals,
        inquiry_id=prepared.inquiry_id,
    )
    assert check["structural_pass"], check
    with pytest.raises(ValueError, match="prepared receipt exists"):
        prepare_case(connection_factory, "L1", tmp_path / "l1", campaign_id="fixture-preflight")


@pytest.mark.parametrize("case_id", ["L2", "L3", "L4", "L5", "L6"])
def test_remaining_fixtures_use_canonical_intake_and_oracle_shape(
    connection_factory, tmp_path, case_id
):
    prepared = prepare_case(
        connection_factory, case_id, tmp_path / case_id, campaign_id="fixture-preflight"
    )
    rows = read_case(connection_factory, prepared)
    _assert_seed_source_custody(prepared, rows)
    assert load_case(tmp_path / case_id / "case.json") == prepared
    check = structural_receipt(
        case_id,
        rows,
        rows,
        objects=prepared.objects,
        goals=prepared.goals,
        inquiry_id=prepared.inquiry_id,
    )
    assert check["structural_pass"], check
    assert len(prepared.source_ids) == (20 if case_id == "L5" else 1)
    if case_id == "L2":
        assert (
            sum(
                r["object_id"] == prepared.objects["mill"]
                for r in rows["semantic_runs.object_local_state_entry_versions"]
            )
            == 262
        )
        assert (
            sum(
                r["object_id"] == prepared.objects["channel"]
                for r in rows["semantic_runs.object_local_state_entry_versions"]
            )
            == 22
        )
    if case_id == "L3":
        sections = [
            r for r in rows["evidence.items"] if r["source_instance_id"] == "notion:north-mill"
        ]
        assert len(sections) > 10
        assert any("QA interlock" in r["content"] for r in sections)
        assert any(
            "NM-17" in r["content"]
            for r in rows["evidence.items"]
            if r["source_instance_id"] == "jira:north-mill"
        )
    if case_id == "L5":
        inputs = [r for r in rows["evidence.items"] if r["evidence_id"] in prepared.source_ids]
        lineages = {r["source_item_key"] for r in inputs}
        assert len(inputs) == 20 and len(lineages) == 20
    if case_id == "L6":
        assert prepared.inquiry_id is not None


def test_slack_fixture_ids_follow_occurrences_when_canonical_append_order_differs(
    connection_factory, tmp_path
):
    from types import SimpleNamespace

    from fyralis.foundation import TenantId
    from scripts.support.assimilation_fail_fast_cases import _message, _slack

    class ReorderedReadback:
        def __init__(self):
            self.connection = connection_factory()

        def __enter__(self):
            self.connection.__enter__()
            return self

        def __exit__(self, *args):
            return self.connection.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def execute(self, query, *args, **kwargs):
            cursor = self.connection.execute(query, *args, **kwargs)
            if isinstance(query, str) and query.startswith(
                "SELECT evidence_id,source_locator,content,revision_key"
            ):
                return SimpleNamespace(
                    fetchall=lambda: sorted(cursor.fetchall(), key=lambda row: row[2], reverse=True)
                )
            return cursor

    messages = [
        _message(text, i)
        for i, text in enumerate(["A governing history", "B inspection", "C channel mapping"])
    ]
    tenant = TenantId("fixture-source-order")
    ids, _ = _slack(ReorderedReadback, tenant, tmp_path, "ordered", messages)
    with connection_factory() as connection:
        actual = dict(
            connection.execute(
                "SELECT evidence_id,content FROM evidence.items WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchall()
        )
    assert [actual[key].split("\n\n", 1)[1] for key in ids] == [
        message["text"] for message in messages
    ]


def test_thin_native_runner_serializes_and_replays_the_exact_case_without_dispatch(
    connection_factory, tmp_path
):
    from fyralis.providers.native_joint_wire import expand
    from fyralis.semantic_loop import reconciliation_request
    from scripts.support.assimilation_fail_fast_cases import cold_replay_case, run_case

    class NativeDecisions:
        model_version = "controlled-native-decisions"
        supports_identity_selectors = True
        supports_atomic_joint_submission = True
        supports_atomic_joint_staging = True
        requires_core_goal_participation_review = True

        def __init__(self):
            self.calls = 0
            self.review_calls = 0

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.calls += 1
            current = reconciliation_request(request, identity_pending=True)
            owner = next(o for o in current.objects if o.canonical_name == "Kiln A")
            belief = next(b for b in owner.beliefs if b.topic == "When is Kiln A QA scheduled?")
            return expand(
                {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": owner.object.token,
                                "remove": [],
                                "beliefs": [
                                    {
                                        "belief": belief.belief.token,
                                        "decision": "current",
                                        "stable_question": None,
                                        "current_answer": (
                                            "Kiln A QA is scheduled November 6, 2026."
                                        ),
                                        "inherit_prior_support": False,
                                        "admission_path": "direct_durable",
                                        "consequence": "The source changes the QA date.",
                                        "basis_evidence_handles": [
                                            current.trigger_evidence_handles[0].token
                                        ],
                                        "contextual_objects": [],
                                    }
                                ],
                            }
                        ],
                        "goal_updates": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    },
                }
            )

        def review_core_goal_participation(self, inputs):
            self.review_calls += 1
            raise AssertionError("Legacy model reviewer must never be dispatched")

    prepared = prepare_case(
        connection_factory, "L1", tmp_path / "runner", campaign_id="runner-mechanics"
    )
    model = NativeDecisions()
    result = run_case(connection_factory, model, prepared)
    assert result.acknowledged and result.replay_unchanged and result.replay_calls == 0
    assert model.calls == 1 and model.review_calls == 0
    receipt = cold_replay_case(connection_factory, load_case(tmp_path / "runner" / "case.json"))
    assert (
        receipt["same_batch_id"] and receipt["same_batch_count"] and receipt["provider_calls"] == 0
    )
    # Scripted decision adapter proof only; L1 semantic role completeness is a separate live oracle.
