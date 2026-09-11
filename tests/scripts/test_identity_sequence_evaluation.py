import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.check_identity_sequences import evaluate

FIXTURE = Path("benchmarks/identity_sequences_v3")


def expected_mentions(gold, row, release):
    mentions = row["mentions"]
    order = {r["record_id"]: i for i, r in enumerate(gold)}
    for update in row["updates"]:
        if order[update["at_release"]] <= order[release]:
            mentions = update["mentions"]
    return mentions


def ideal_observations():
    gold = json.loads((FIXTURE / "expected.json").read_text())
    observed = []
    created = set()
    records = {}
    for row in gold:
        snapshots = [row]
        snapshots += [
            g for g in gold if any(u["at_release"] == row["record_id"] for u in g["updates"])
        ]
        for g in snapshots:
            decisions = []
            new = []
            for m in expected_mentions(gold, g, row["record_id"]):
                entities = m["entities"]
                action = "not_entity"
                if entities:
                    action = (
                        "create"
                        if len(entities) == 1 and entities[0] not in created
                        else "match"
                        if "match" in m["actions"]
                        else "ambiguous"
                    )
                    if action == "create":
                        new.extend(entities)
                        created.update(entities)
                decisions.append(
                    dict(
                        start=m["spans"][0][0],
                        end=m["spans"][0][1],
                        action=action,
                        object_ids=entities,
                        kinds=[m["kind"]] * len(entities),
                    )
                )
            records[g["record_id"]] = dict(decisions=decisions, created_object_ids=new)
        observed.append(dict(release_id=row["record_id"], records=copy.deepcopy(records)))
    return gold, observed


def test_frozen_fixture_and_complete_evaluator():
    manifest = json.loads((FIXTURE / "manifest.json").read_text())
    for name, digest in manifest["sha256"].items():
        assert hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest() == digest
    gold, observed = ideal_observations()
    assert evaluate(gold, observed)["passed"]
    assert evaluate(gold, observed)["releases_scored"] == 18
    assert not evaluate(gold, [])["passed"]


@pytest.mark.parametrize(
    "failure",
    [
        "false_merge",
        "false_split",
        "kind",
        "extra",
        "unsupported_creation",
        "missing",
        "early_wrong_then_repaired",
        "creation_accounting",
        "overbroad",
    ],
)
def test_evaluator_detects_bad_decisions_even_with_correct_final_graph(failure):
    gold, observed = ideal_observations()
    if failure in ("false_merge", "false_split", "kind"):
        d = observed[3]["records"]["r04"]["decisions"][1]
        if failure == "kind":
            d["kinds"] = ["project"]
        else:
            d["object_ids"] = ["research_book" if failure == "false_merge" else "duplicate"]
        if failure == "false_split":
            observed[3]["records"]["r02"]["decisions"][1]["object_ids"] = ["duplicate"]
    elif failure == "extra":
        observed[0]["records"]["r01"]["decisions"].append(
            dict(start=0, end=1, action="create", object_ids=["junk"], kinds=["other"])
        )
        observed[0]["records"]["r01"]["created_object_ids"].append("junk")
    elif failure in ("unsupported_creation", "early_wrong_then_repaired"):
        rid, index = ("r06", 5) if failure == "unsupported_creation" else ("r13", 12)
        record = observed[index]["records"][rid]
        record["decisions"][0].update(action="create", object_ids=["premature"], kinds=["document"])
        record["created_object_ids"] = ["premature"]
    elif failure == "creation_accounting":
        observed[0]["records"]["r01"]["created_object_ids"].append("ghost")
    elif failure == "overbroad":
        observed[0]["records"]["r01"]["decisions"][0]["end"] = 150
    else:
        observed[0]["records"]["r01"]["decisions"] = []
    result = evaluate(gold, observed)
    assert not result["passed"]
    assert result["errors"] or result["unadjudicated"]
    if failure in ("extra", "overbroad"):
        assert result["unadjudicated"]


def test_never_create_and_everything_create_cannot_pass():
    gold, observed = ideal_observations()
    for snapshot in observed:
        for record in snapshot["records"].values():
            record["created_object_ids"] = []
            for d in record["decisions"]:
                d.update(action="not_entity", object_ids=[], kinds=[])
    assert not evaluate(gold, observed)["passed"]

    gold, observed = ideal_observations()
    for snapshot in observed:
        for rid, record in snapshot["records"].items():
            for i, d in enumerate(record["decisions"]):
                if d["action"] == "not_entity":
                    key = f"incidental:{rid}:{i}"
                    d.update(action="create", object_ids=[key], kinds=["other"])
                    record["created_object_ids"].append(key)
    result = evaluate(gold, observed)
    assert not result["passed"]
    assert "unsupported_creation" in {e["error"] for e in result["errors"]}


def test_sequence_runner_source_ingestion_late_discovery_and_replay(monkeypatch):
    """Gold-driven fake tests execution only, and cannot be selected by the live runner."""
    import sys

    from fyralis.objects import (
        IdentityOutput,
        IdentityProposal,
        IdentitySupport,
        Mention,
        ObjectKind,
    )
    from scripts import check_identity_sequences as runner

    rows = [json.loads(line) for line in (FIXTURE / "sources.jsonl").read_text().splitlines()]
    gold = json.loads((FIXTURE / "expected.json").read_text())
    by_text = {r["content"]: g for r, g in zip(rows, gold, strict=True)}

    class Scripted:
        model_version = "provider-free-harness-control-not-model-quality"

        def __init__(self, directory, cap):
            self.calls = 0
            self.cap = cap

        def identify(self, ctx):
            self.calls += 1
            assert self.calls <= self.cap
            row = by_text[ctx.trigger.text]
            known = {c.name: str(c.object_id) for c in ctx.candidates}
            mentions = row["mentions"]
            if row["record_id"] == "r13" and "meridian" in known:
                mentions = row["updates"][0]["mentions"]
            proposals = []
            for i, m in enumerate(mentions):
                entities = m["entities"]
                fields = dict(action="not_entity")
                if entities:
                    if len(entities) == 1 and entities[0] not in known:
                        fields = dict(
                            action="create",
                            local_id=f"new{i}",
                            name=entities[0],
                            kind=ObjectKind(m["kind"]),
                        )
                        known[entities[0]] = f"new{i}"
                    else:
                        fields = dict(
                            action="match" if "match" in m["actions"] else "ambiguous",
                            targets=tuple(known[e] for e in entities),
                        )
                start, end = m["spans"][0]
                proposals.append(
                    IdentityProposal(
                        mention=Mention(text=ctx.trigger.text[start:end], start=start, end=end),
                        support=tuple(
                            IdentitySupport(evidence_id=s.evidence_id, quote=s.text)
                            for s in (ctx.trigger, *ctx.context)
                        ),
                        reason="Scripted harness control, never model-quality evidence.",
                        **fields,
                    )
                )
            return IdentityOutput(proposals=tuple(proposals))

    monkeypatch.setattr(runner, "RecordedModel", Scripted)
    monkeypatch.setattr(sys, "argv", ["check_identity_sequences", "--live"])
    before = set(Path("artifacts/identity-sequences").glob("*/receipt.json"))
    assert runner.main() == 0
    (path,) = set(Path("artifacts/identity-sequences").glob("*/receipt.json")) - before
    receipt = json.loads(path.read_text())
    assert receipt["model_calls"] > 18
    assert receipt["replay_extra_calls"] == 0 and receipt["database_removed"]


def test_author_attribution_never_passes_as_referent_equivalence():
    gold, observed = ideal_observations()
    decision = observed[0]["records"]["r01"]["decisions"][0]
    decision.update(author_fallback=True, binding_kind="attributed")
    result = evaluate(gold, observed)
    assert not result["passed"]
    assert any("Attribution" in p["reason"] for p in result["unadjudicated"])
