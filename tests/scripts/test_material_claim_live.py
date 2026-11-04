import inspect
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.evidence.signal_types import signal_type_description
from fyralis.providers import CodexCliProvider
from fyralis.semantic_loop import (
    ObjectLocalStateRevisionSupportMode,
    StateEntryKeep,
    StateEntryRevision,
)
from scripts import run_material_claim_live as assay
from scripts import run_state_only_normal_live_canary as base

LEGACY_FIXTURE = assay.FIXTURE.parents[1] / "material_claim_v1/mixed.json"


def test_frozen_mixed_fixture_preserves_negative_and_positive_controls() -> None:
    fixture = json.loads(LEGACY_FIXTURE.read_text())
    cases = fixture["cases"]
    assert len(cases) == 20
    assert len({case["id"] for case in cases}) == 20
    assert sum(case["expected"] == "material_qualified" for case in cases) == 6
    assert [case["source_ordinal"] for case in cases if "source_ordinal" in case] == list(
        range(461, 475)
    )
    assert assay.CALL_CAP == 6


def test_cold_warm_harness_uses_real_admission_and_zero_call_replay(
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    """Scripted semantic choices prove wiring only, never live model quality."""
    fixture = json.loads(LEGACY_FIXTURE.read_text())
    cases = {case["object"]: case for case in fixture["cases"] if "seed" in case}
    records: list[int] = []

    def deliberate(turn: Any) -> Any:
        for item in turn.context.visible_evidence:
            assert item.source_item_key.startswith("record-")
            assert "material-" not in item.source_item_key
            assert "historical-" not in item.source_item_key
        records.append(1)
        states = {state.object_handle: state for state in turn.object_local_states}
        objects = {obj.canonical_name: obj.handle for obj in turn.context.resolved_objects}
        calls = []
        for name, case in cases.items():
            target = objects[name]
            if target in states and states[target].entries:
                calls.append(
                    base.UpdateObjectStateCall(
                        object=target,
                        keep=tuple(
                            StateEntryKeep(
                                entry=entry.entry,
                                reason="The exact answer remains unchanged.",
                            )
                            for entry in states[target].entries
                        ),
                    )
                )
            else:
                evidence = next(
                    item
                    for item in turn.context.visible_evidence
                    if item.content == case["content"]
                )
                calls.append(
                    base.UpdateObjectStateCall(
                        object=target,
                        add=(
                            base.StateEntryAdd(
                                dimension=case["seed"]["dimension"],
                                statement=case["seed"]["statement"],
                                epistemic_form=assay.StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                basis_evidence_handles=(evidence.handle,),
                            ),
                        ),
                    )
                )
        return base.SemanticTurnResponse(calls=tuple(calls))

    adapter = SimpleNamespace(deliberate=deliberate, records=records)
    for arm in ("cold", "warm"):
        result = assay._execute_arm(postgres_database_url, adapter, fixture, arm, tmp_path)
        assert result["operational_pass"], result["outcome"]
        assert result["semantic_pass"] is None
        active = result["after"]["active_entries"]
        assert {row["object_name"] for row in active} == set(cases)
        assert all(row["statement"].startswith("Attributed report: ") for row in active)
        if arm == "warm":
            assert active == result["before"]["active_entries"]
        assert result["physical_calls"] == 1
    assert len(records) == 2


def test_fidelity_fixture_freezes_distinct_meanings_without_format_or_gold_labels() -> None:
    fixture = json.loads(assay.FIXTURE.read_text())
    review = json.loads(assay.REVIEW_SPEC.read_text())
    cases = fixture["cases"]
    assert len(cases) == len({case["id"] for case in cases}) == 20
    assert {case["id"] for case in cases} == {
        record for question in review["questions"] for record in question["records"]
    }
    for case in cases:
        assert case["content"].startswith("Record: ")
        assert signal_type_description(case["signal_type"])
        assert not {"expected", "required", "forbidden", "question"} & case.keys()
    seeds = [case for case in cases if "seed" in case]
    assert len(seeds) == 3
    assert all(case["seed"]["content"] != case["content"] for case in seeds)
    assert "REVIEW_SPEC" not in inspect.getsource(assay._execute_arm)
    assert assay._verify_freeze()


def test_freeze_drift_stops_qualification(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assay, "file_digest", lambda path: "changed")
    with pytest.raises(ValueError, match="qualification freeze changed"):
        assay._verify_freeze()


def test_failed_cold_arm_stops_without_live_calls_and_preserves_pending_semantic_review(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    arms: list[str] = []

    def execute(url: str, adapter: Any, fixture: Any, arm: str, directory: Path) -> Any:
        arms.append(arm)
        return {"arm": arm, "operational_pass": False, "semantic_pass": None}

    monkeypatch.setattr(sys, "argv", ["assay", "--authorize-live", "--run-root", str(tmp_path)])
    monkeypatch.setattr(base, "_runtime_manifest", lambda: {"git_dirty": False})
    monkeypatch.setattr(base, "_create_database", lambda: ("scripted-database", "unused"))
    monkeypatch.setattr(assay, "_execute_arm", execute)
    monkeypatch.setattr(
        assay,
        "dump_postgres_database",
        lambda *args: SimpleNamespace(
            model_dump=lambda **kwargs: {"scripted": True},
        ),
    )

    def no_provider(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("provider execution is forbidden in this test")

    monkeypatch.setattr(assay.CodexCliProvider, "deliberate", no_provider)
    assert assay.main() == 1
    assert arms == ["cold"]
    receipt = json.loads(next(tmp_path.glob("live-*/receipt.json")).read_text())
    assert receipt["operational_pass"] is False
    assert receipt["semantic_pass"] is None
    assert receipt["physical_calls"] == 0
    assert receipt["database_dump"] == {"scripted": True}


def test_incomplete_interpretation_is_not_misreported_as_semantic_pass(
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    """Reproduce the audit's blind spot deliberately: valid writes with missing predicates."""
    fixture = json.loads(assay.FIXTURE.read_text())
    by_id = {case["id"]: case for case in fixture["cases"]}
    records: list[int] = []
    provider = CodexCliProvider(base.CodexCliConfig())  # Render only; no model/subprocess.
    submitted: list[dict[str, Any]] = []

    def deliberate(turn: Any) -> Any:
        records.append(1)
        submitted.append(provider.render_payload(turn))
        rendered = json.dumps(submitted[-1])
        for word in ("review-spec", "forbidden", "required_meaning", "q01"):
            assert word not in rendered
        for question in json.loads(assay.REVIEW_SPEC.read_text())["questions"]:
            assert question["question"] not in rendered
        assert len(turn.context.trigger.evidence_handles) == 20
        evidence = next(
            item
            for item in turn.context.visible_evidence
            if item.content == by_id["r01"]["content"]
        )
        target = next(
            obj for obj in turn.context.resolved_objects if obj.canonical_name == "Project Alder"
        )
        # Deliberately retain only the project condition; omit its visible operator.
        calls = [
            base.UpdateObjectStateCall(
                object=target.handle,
                add=(
                    base.StateEntryAdd(
                        dimension="migration acceptance dependency",
                        statement="The operations page reports that Project Alder's "
                        "customer migration "
                        "awaits completion of acceptance review.",
                        epistemic_form=assay.StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                        basis_evidence_handles=(evidence.handle,),
                    ),
                ),
            )
        ]
        for state in turn.object_local_states:
            calls.append(
                base.UpdateObjectStateCall(
                    object=state.object_handle,
                    keep=tuple(
                        StateEntryKeep(
                            entry=entry.entry,
                            reason="Scripted unchanged disposition for harness proof.",
                        )
                        for entry in state.entries
                    ),
                )
            )
        return base.SemanticTurnResponse(calls=tuple(calls))

    adapter = SimpleNamespace(deliberate=deliberate, records=records)
    for arm in ("cold", "warm"):
        result = assay._execute_arm(postgres_database_url, adapter, fixture, arm, tmp_path)
        assert result["operational_pass"], result["outcome"]
        assert result["semantic_pass"] is None
        assert result["physical_calls"] == 1
        active = result["after"]["active_entries"]
        assert all(row["object_name"] != "Vendor Rowan" for row in active)
        assert len(result["evidence_by_record"]) == (20 if arm == "cold" else 23)
        assert result["checks"]["replay_zero_calls_unchanged_state"]
        if arm == "warm":
            before = result["before"]["active_entries"]
            assert len(before) == 3
            assert all(row in active for row in before)
            # Historical setup is the earlier account, not the correcting trigger.
            pine = next(row for row in before if row["object_name"] == "Project Pine")
            assert "without an assigned recovery owner" in pine["statement"]
            assert pine["basis_evidence_ids"] == [result["evidence_by_record"]["r12-seed"]]
            assert result["evidence_by_record"]["r12-trigger"] not in pine["basis_evidence_ids"]
    assert len(records) == len(submitted) == 2


def test_runtime_accepts_scoped_authority_multi_claim_ownership_and_temporal_changes(
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    """Desired scripted choices prove they are executable, not that a live model chooses them."""
    fixture = json.loads(assay.FIXTURE.read_text())
    by_id = {case["id"]: case for case in fixture["cases"]}
    records: list[int] = []

    def deliberate(turn: Any) -> Any:
        records.append(1)
        objects = {obj.canonical_name: obj.handle for obj in turn.context.resolved_objects}
        states = {state.object_handle: state for state in turn.object_local_states}
        evidence = {
            key: next(
                item.handle
                for item in turn.context.visible_evidence
                if item.content == case["content"]
            )
            for key, case in by_id.items()
        }
        adds: dict[str, list[Any]] = {}

        def add(
            owner: str,
            dimension: str,
            statement: str,
            record: str,
            form: Any = assay.StateEntryEpistemicForm.ATTRIBUTED_REPORT,
        ) -> None:
            adds.setdefault(owner, []).append(
                base.StateEntryAdd(
                    dimension=dimension,
                    statement=statement,
                    epistemic_form=form,
                    basis_evidence_handles=(evidence[record],),
                )
            )

        for record, project in (("r01", "Project Alder"), ("r02", "Project Birch")):
            add(
                "Vendor Rowan",
                f"acceptance review operator for {project}",
                f"Operations reports that Vendor Rowan conducts {project}'s acceptance review.",
                record,
            )
            add(
                project,
                "customer migration acceptance dependency",
                f"Operations reports that {project}'s customer migration awaits acceptance review.",
                record,
            )
        add(
            "Project Cedar",
            "customer import availability",
            "The delivery document reports that Project Cedar's customer imports are suspended "
            "because Vendor Juniper's transfer endpoint is unavailable.",
            "r03",
        )
        add(
            "Flag Lark",
            "production enablement",
            "Flag Lark is enabled in production.",
            "r05",
            assay.StateEntryEpistemicForm.GOVERNING_FACT,
        )
        add(
            "Project Fir",
            "request authentication design",
            "The change description reports that Project Fir will use signed requests between "
            "ingestion and storage.",
            "r05",
        )
        add(
            "Project Oak",
            "current recovery owner",
            "Operations reports that Morgan was assigned as Project Oak's recovery owner "
            "on August 3.",
            "r11",
        )
        calls = []
        for owner, entries in adds.items():
            target = objects[owner]
            keep = ()
            if target in states:
                keep = tuple(
                    StateEntryKeep(
                        entry=entry.entry,
                        reason="The August 3 assignment does not change the August 1 "
                        "entry condition.",
                    )
                    for entry in states[target].entries
                )
            calls.append(base.UpdateObjectStateCall(object=target, add=tuple(entries), keep=keep))
        for owner, record, statement in (
            (
                "Project Pine",
                "r12",
                "Operations corrects the earlier report: Morgan was already "
                "Project Pine's recovery owner at Project Pine's August 1 review entry.",
            ),
            (
                "Project Spruce",
                "r13",
                "Operations reports that Morgan is Project Spruce's current "
                "recovery owner following the August 3 replacement of Avery.",
            ),
        ):
            target = objects[owner]
            entry = states[target].entries[0]
            calls.append(
                base.UpdateObjectStateCall(
                    object=target,
                    revise=(
                        StateEntryRevision(
                            entry=entry.entry,
                            statement=statement,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            epistemic_form=assay.StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(evidence[record],),
                        ),
                    ),
                )
            )
        return base.SemanticTurnResponse(calls=tuple(calls))

    result = assay._execute_arm(
        postgres_database_url,
        SimpleNamespace(deliberate=deliberate, records=records),
        fixture,
        "warm",
        tmp_path,
    )
    assert result["operational_pass"], result["outcome"]
    assert result["physical_calls"] == 1
    assert result["semantic_pass"] is None
    active = result["after"]["active_entries"]
    by_owner = {
        name: [row for row in active if row["object_name"] == name]
        for name in {row["object_name"] for row in active}
    }
    assert len(by_owner["Vendor Rowan"]) == 2
    assert by_owner["Project Cedar"][0]["statement"].startswith("Attributed report: ")
    assert by_owner["Project Fir"][0]["statement"].startswith("Attributed report: ")
    assert by_owner["Flag Lark"][0]["statement"] == "Flag Lark is enabled in production."
    # Same source item can ground two predicates at different warranted strengths.
    assert (
        by_owner["Project Fir"][0]["basis_evidence_ids"]
        == (by_owner["Flag Lark"][0]["basis_evidence_ids"])
    )
    before = result["before"]["active_entries"]
    oak_seed = next(row for row in before if row["object_name"] == "Project Oak")
    assert oak_seed in by_owner["Project Oak"]
    assert len(by_owner["Project Oak"]) == 2
    assert "was already" in by_owner["Project Pine"][0]["statement"]
    assert "Morgan is" in by_owner["Project Spruce"][0]["statement"]
    assert not any(row in active for row in before if row["object_name"] != "Project Oak")
    assert result["after"]["state_operations"]["revise"] == 2
