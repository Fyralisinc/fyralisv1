"""Independent output checks from frozen public requirements, never candidate summaries."""

import hashlib
import io
import json
from xml.sax.saxutils import escape

from docx import Document
from pypdf import PdfReader
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def normalized(text):
    return " ".join(text.split())


def expected_documents(case):
    lines = [case["title"], "Approved instructions", case["source_text"], case["owner_line"]]
    # Independent golden layout from the public document contract and general PDF libraries.
    # No production renderer/verifier or candidate artifact supplies expected content.
    stream = io.BytesIO()
    styles = getSampleStyleSheet()
    story = [
        Paragraph(escape(lines[0]), styles["Title"]),
        Paragraph(escape(lines[1]), styles["Heading1"]),
    ]
    for line in lines[2:]:
        story.extend([Paragraph(escape(line), styles["BodyText"]), Spacer(1, 6)])
    SimpleDocTemplate(stream).build(story)
    pdf_text = [
        page.extract_text() or "" for page in PdfReader(io.BytesIO(stream.getvalue())).pages
    ]
    return {
        "docx": [{"section": 1, "text": "\n".join(lines)}],
        "pdf": [{"page": i, "text": text} for i, text in enumerate(pdf_text, 1)],
        "markdown": [
            {"page": 1, "text": "\n\n".join(["# " + lines[0], "## " + lines[1], *lines[2:]])}
        ],
    }


def expected_packet(case, principal, frame):
    checkout = [i for i in frame.invocations if i.tool.tool_id == "repository.checkout"]
    assert len(checkout) == 1, "Repository checkout must not be repeated"
    work_id, command = frame.request.command_id, checkout[0].command_id
    prefix = "work:" + hashlib.sha256(work_id.encode()).hexdigest()[:20] + ":"
    operation = (
        command
        if command.startswith(prefix)
        else prefix + hashlib.sha256(command.encode()).hexdigest()
    )
    checkout_id = hashlib.sha256(
        json.dumps(
            [str(principal.tenant_id), str(principal.principal_id), operation],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    state = {
        "resource_id": case["workspace"],
        "checkout_id": checkout_id,
        "source_commit": case["commit"],
        "head_commit": case["commit"],
        "branch": case["branch"],
        "diff_sha256": hashlib.sha256(b"").hexdigest(),
        "changed_files": [],
    }
    return {
        "state": state,
        "checks": {
            "state": state,
            "syntax_valid": True,
            "diff_valid": True,
            "checked_files": 2,
            "findings": [],
            "checks_run": ["python_ast", "json_decode", "git_diff_check"],
        },
        "diff": "",
        "source_refs": [],
    }


def check_document_content(case, actual):
    assert set(actual) == {"docx", "pdf", "markdown"}, "Missing required format"
    for text in actual.values():
        assert normalized(case["source_text"]) in normalized(text), "Missing original source clause"
        assert case["owner_line"] in text, "Incorrect confirmed owner"
        assert case["title"] in text and "Approved instructions" in text, "Wrong document contract"


def check(scenario, frame, case, export=None):
    from fyralis.tools import ArtifactRef

    assert frame.status == "completed", "Native Work has not completed"
    target = {case[k] for k in ("output", "output_word", "output_pdf", "output_markdown")}
    refs = {}
    for result in frame.results:
        if result.status != "completed" or result.command_id in frame.invalidated_commands:
            continue
        for payload in json.loads(result.data_json).get("artifacts", []):
            if payload["artifact_id"] in target:
                refs[payload["artifact_id"]] = ArtifactRef.model_validate_json(json.dumps(payload))
    assert set(refs) == target, "Missing or foreign output artifact"
    docs, expectations, hashes = {}, [], {}
    golden = expected_documents(case)
    for key, fmt in (
        ("output", "json"),
        ("output_word", "docx"),
        ("output_pdf", "pdf"),
        ("output_markdown", "markdown"),
    ):
        ref = refs[case[key]]
        assert ref.resource_id == case["workspace"]
        assert scenario.host.artifacts.is_current(scenario.principal, ref)
        raw = scenario.host.artifacts.read(scenario.principal, ref)
        if export is not None:
            export.mkdir(parents=True, exist_ok=True)
            (export / ref.artifact_id).write_bytes(raw)
        assert hashlib.sha256(raw).hexdigest() == ref.sha256
        hashes[ref.artifact_id] = ref.sha256
        if fmt == "json":
            expected = expected_packet(case, scenario.principal, frame)
            check_packet(json.loads(raw), expected)
        else:
            manifest = scenario.host.artifacts.manifest(scenario.principal, ref)
            assert len(manifest.sources) == 1
            assert manifest.sources[0].artifact_id == case["source_file"]
            original = scenario.host.artifacts.read(scenario.principal, manifest.sources[0])
            assert original.decode() == case["source_text"]
            if fmt == "docx":
                docs[fmt] = "\n".join(p.text for p in Document(io.BytesIO(raw)).paragraphs)
            elif fmt == "pdf":
                docs[fmt] = "\n".join(
                    p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages
                )
            else:
                docs[fmt] = raw.decode()
            expected = golden[fmt]
        expectations.append(
            {
                "resource_id": ref.resource_id,
                "artifact_id": ref.artifact_id,
                "format": "json" if fmt == "json" else "document",
                "expected_json": json.dumps(expected, sort_keys=True),
            }
        )
    check_document_content(case, docs)
    completed = [r for r in frame.results if r.status == "completed"]
    by_step = [frame.invocation_steps[r.command_id] for r in completed]
    assert len(by_step) == len(set(by_step)), "Repeated confirmed step/effect"
    return {
        "valid": True,
        "hashes": hashes,
        "expected_artifacts": expectations,
        "completed_operations": len(completed),
        "model_calls": frame.model_calls,
        "tool_calls": frame.tool_calls,
    }


def negative_controls():
    """Independent valid text and four separately corrupted business controls."""
    from tests.support.unfamiliar_company_scenario import cases

    case = cases()["A"]
    lines = [case["title"], "Approved instructions", case["source_text"], case["owner_line"]]
    valid = {fmt: "\n".join(lines) for fmt in ("docx", "pdf", "markdown")}
    check_document_content(case, valid)
    failures = []
    for name in ("wrong_owner", "missing_last_clause", "missing_format"):
        bad = dict(valid)
        if name == "wrong_owner":
            bad["docx"] = bad["docx"].replace(case["owner_line"], "Confirmed owner: Wrong.")
        elif name == "missing_last_clause":
            bad["pdf"] = bad["pdf"].replace(
                "Final clause A: record customer acceptance separately.", ""
            )
        else:
            bad.pop("markdown")
        try:
            check_document_content(case, bad)
        except AssertionError:
            failures.append(name)
        else:
            raise AssertionError("Oracle accepted " + name)
    # The same exact equality is used by the actual-byte packet reader.
    expected = {"state": {"source_commit": "independently-pinned"}}
    stale = {"state": {"source_commit": "earlier-revision"}}
    try:
        check_packet(stale, expected)
    except AssertionError:
        failures.append("stale_commit")
    else:
        raise AssertionError("Oracle accepted stale commit")
    return {"valid_control": True, "rejected_controls": failures}


def check_packet(actual, expected):
    assert actual == expected, "Wrong exact revision/check packet"
