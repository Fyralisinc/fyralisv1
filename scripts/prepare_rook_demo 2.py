"""Freeze source-only Rook inputs and supplied identities; never runs models or assimilation."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "benchmarks/rook_company_two_month_v1"
STAGE = ROOT / "benchmarks/rook_known_identity_v4"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def source_rows(source=SOURCE):
    allow = json.loads((source / "runtime-inputs.json").read_text())
    rows = []
    for entry in allow["inputs"]:
        path = source / entry["path"]
        if path.parent != source / "sources" or digest(path) != entry["sha256"]:
            raise ValueError("Source allowlist or digest mismatch")
        rows.extend(json.loads(line) for line in path.read_text().splitlines())
    return sorted(rows, key=lambda r: (r["available_at"], r["source_updated_at"], r["record_id"]))


def build(source=SOURCE, stage=STAGE):
    """Author-time matching of a declared catalog; execution reads frozen spans only."""
    if stage.exists():
        raise ValueError("Stage exists; validate it or create a new version, never overwrite")
    rows = source_rows(source)
    by_id = {r["record_id"]: r for r in rows}
    catalog = []

    def add(key, name, kind, definition, surfaces):
        catalog.append(
            dict(
                key=key,
                name=name,
                kind=kind,
                definition_record=definition,
                available_at=by_id[definition]["available_at"],
                surfaces=surfaces,
            )
        )

    for uid, handle, name in re.findall(
        r"^- (U\d+) \| (@\w+) \| ([^|]+) \|", by_id["N001"]["content"], re.M
    ):
        name = name.strip()
        surfaces = [name, handle, uid]
        if not name.startswith("Alex "):
            surfaces.append(name.split()[0])
        add(uid, name, "person", "N001", surfaces)
    add("morgan-bell", "Morgan Bell", "person", "N002", ["Morgan Bell", "Morgan"])
    add("rhea", "Rhea", "person", "N020", ["Rhea"])
    add("rook", "Rook Systems", "organization", "N002", ["Rook Systems", "Rook"])
    add("juniper", "Juniper Fleet", "organization", "N002", ["Juniper Fleet", "Juniper"])
    add("tidal", "Tidal Instruments", "organization", "J002", ["Tidal Instruments", "Tidal"])
    for name in ("Harbor", "Anchor", "Quarry", "Loom", "Lens", "Relay", "Cedar"):
        definition = "N002" if name in ("Harbor", "Anchor", "Loom", "Lens") else "N003"
        add(name.lower(), name, "project", definition, [name])
    pages = set()
    for row in rows:
        if row["source"] == "notion" and row["source_item_id"] not in pages:
            pages.add(row["source_item_id"])
            title = row["content"].splitlines()[0].removeprefix("# ")
            add("page:" + row["source_item_id"], title, "document", row["record_id"], [title])

    objects = {obj["key"]: obj for obj in catalog}
    ledger = []
    uncovered = []
    for row in rows:
        candidates = []
        for obj in catalog:
            if obj["available_at"] > row["available_at"]:
                continue
            for surface in obj["surfaces"]:
                for match in re.finditer(
                    r"(?<![\w])" + re.escape(surface) + r"(?![\w])", row["content"], re.I
                ):
                    candidates.append((match.start(), match.end(), obj["key"]))
        occupied = set()
        bindings = []
        for start, end, key in sorted(set(candidates), key=lambda x: (x[0], -(x[1] - x[0]), x[2])):
            # Document identity does not consume mentions of referents in its title.
            if objects[key]["kind"] != "document":
                if occupied.intersection(range(start, end)):
                    continue
                occupied.update(range(start, end))
            bindings.append(dict(key=key, start=start, end=end, text=row["content"][start:end]))
        # Reviewed fixture references, not an automatic coreference rule. These messages
        # use an unquoted first-person statement by their native author.
        reviewed_author_spans = {
            "S004": "I said I'd check.",
            "S005": "I can stop",
            "S104": "I stare at this again",
        }
        if row["record_id"] in reviewed_author_spans:
            start = row["content"].index(reviewed_author_spans[row["record_id"]])
            bindings.append(
                dict(
                    key=row["author_id"],
                    start=start,
                    end=start + 1,
                    text="I",
                    context_author=row["author_id"],
                )
            )
        project_key = (
            row["surface"].split(" / ", 1)[0].lower()
            if row["source"] == "notion" and " / " in row["surface"]
            else row["surface"].removeprefix("#proj-")
        )
        if (
            (row["surface"].startswith("#proj-") or row["source"] == "notion")
            and project_key in objects
            and objects[project_key]["kind"] == "project"
            and objects[project_key]["available_at"] <= row["available_at"]
            and project_key not in {b["key"] for b in bindings}
        ):
            # Reference authority is the source channel, not a lexical mention in the body.
            bindings.append(
                dict(
                    key=project_key,
                    start=0,
                    end=len(row["content"]),
                    text=row["content"],
                    context_surface=row["surface"],
                )
            )
        ledger.append(
            dict(record_id=row["record_id"], author_key=row["author_id"], bindings=bindings)
        )
        if not bindings:
            uncovered.append(row["record_id"])
    # Source content and native context remain unchanged in the frozen source pack.
    write(stage / "identities.json", catalog)
    write(stage / "bindings.json", ledger)
    questions = [
        json.loads(line) for line in (source / "evaluator/questions.jsonl").read_text().splitlines()
    ]
    write(
        stage / "questions.json",
        [
            {
                key: q[key]
                for key in (
                    "question_id",
                    "cutoff",
                    "principal_compartments",
                    "temporal_mode",
                    "question",
                )
            }
            for q in questions
        ],
    )
    cutoffs = sorted({q["cutoff"] for q in questions})
    write(
        stage / "schedule.json",
        [
            dict(
                cutoff=cutoff,
                record_ids=[r["record_id"] for r in rows if r["available_at"] <= cutoff],
                question_ids=[q["question_id"] for q in questions if q["cutoff"] == cutoff],
            )
            for cutoff in cutoffs
        ],
    )
    write(
        stage / "manifest.json",
        dict(
            version="rook-known-identity-v4",
            base_commit="4eded8255397e51eeb45d9a50bb3e15d84c701cf",
            source_inputs=json.loads((source / "runtime-inputs.json").read_text())["inputs"],
            files={p.name: digest(p) for p in sorted(stage.glob("*.json"))},
            record_count=len(rows),
            object_count=len(catalog),
            question_count=len(questions),
            source_counts=dict(Counter(r["source"] for r in rows)),
            no_explicit_mentions=uncovered,
            identity_mode="supplied source-span and native project-channel/page references",
            proof_boundary="offline stage only; no runtime, identity, or model quality claim",
        ),
    )
    return validate(source, stage)


def validate(source=SOURCE, stage=STAGE):
    from fyralis.foundation import TenantId
    from scripts.rook_demo_inputs import candidate

    rows = source_rows(source)
    by_id = {r["record_id"]: r for r in rows}
    manifest = json.loads((stage / "manifest.json").read_text())
    for name, expected in manifest["files"].items():
        if digest(stage / name) != expected:
            raise ValueError("Frozen stage digest mismatch: " + name)
    objects = {o["key"]: o for o in json.loads((stage / "identities.json").read_text())}
    ledger = json.loads((stage / "bindings.json").read_text())
    if [x["record_id"] for x in ledger] != [r["record_id"] for r in rows]:
        raise ValueError("Binding coverage/order mismatch")
    count = 0
    for item in ledger:
        row = by_id[item["record_id"]]
        normalized = candidate(row, TenantId("rook-preflight"))
        if normalized.content != row["content"]:
            raise ValueError("Source text changed")
        if item["author_key"] != row["author_id"] or item["author_key"] not in objects:
            raise ValueError("Author mapping mismatch")
        for binding in item["bindings"]:
            obj = objects[binding["key"]]
            if (
                row["content"][binding["start"] : binding["end"]] != binding["text"]
                or obj["available_at"] > row["available_at"]
            ):
                raise ValueError("Invalid or future binding")
            if binding.get("context_surface") is not None and (
                binding["context_surface"] != row["surface"]
                or not (
                    row["surface"] == "#proj-" + obj["key"]
                    or (
                        row["source"] == "notion" and row["surface"].startswith(obj["name"] + " / ")
                    )
                )
                or obj["kind"] != "project"
                or binding["start"] != 0
                or binding["end"] != len(row["content"])
            ):
                raise ValueError("Invalid native project association")
            if binding.get("context_author") is not None and (
                binding["context_author"] != row["author_id"]
                or binding["key"] != row["author_id"]
                or obj["kind"] != "person"
            ):
                raise ValueError("Invalid supplied author reference")
            count += 1
    result = dict(
        status="prepared",
        records=len(rows),
        objects=len(objects),
        bindings=count,
        physical_model_calls=0,
        assimilation_runs=0,
        no_explicit_mentions=manifest["no_explicit_mentions"],
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build() if args.build else validate(), indent=2))
