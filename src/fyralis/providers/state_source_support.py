"""Exact draft/source binding for the author's explicit support assessments.

This enforces assessment coverage and freshness, not semantic entailment. Original meaning
remains the author's judgment; neither a copied quote nor a repeated summary is a truth token.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fyralis.semantic_loop import BeliefReconciliationRequest, draft_edit_targets

ASSESSMENTS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "target": {"type": "string", "minLength": 1},
            "assessment": {"type": "string", "enum": ["supported", "unsupported"]},
            "evidence": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
            },
            "reason": {"type": "string", "minLength": 1, "maxLength": 1000},
        },
        "required": ["target", "assessment", "evidence", "reason"],
    },
}

GUIDANCE = """
SOURCE SUPPORT BEFORE STATE PUBLICATION
An unchecked source connection must not become a fact by entering State or a question.
After staging, compare each source_support_checks target with its referenced originals and
prior answer. source_support_originals identifies the actual originals; use their already
delivered contents or the existing original readers, not a State paraphrase. Assess the complete
resulting question and claim, including any added line,
person, episode, time, completion, cause, approval, quantity or unit. Compare exact units
against the original reading: bare "tons" does not establish "tonnes" or a conversion. Preserve
that ambiguity until an explicit source settles the unit. In contrast, "tonnes", "metric tonnes"
and "metric tons" are equivalent unit names, not an unsupported change of unit. Recognizing this
equivalence does not verify a reported quantity, its original reading or a delivery shortage.
A work area, selected Object, storage
owner or nearby sentence does not identify an occurrence. A question or prior AI summary
does not establish its premise; a reply echoing it is not independent corroboration.
Use amend_state_changes(amendment:{support_checks:[{target:<issued choice>,
assessment:'supported'|'unsupported',evidence:[<issued original handles>],reason:<why>}]}).
Explain what supports the connection, not just the surrounding facts. If it is unsupported,
qualify or remove that claim using the existing edit targets while preserving useful supported
meaning, then assess the new target. Keep a consequential missing link as an unknown or neutral
inquiry, for example 'Which line and run was involved?', without assuming the answer.
Do not mix assessments with semantic edits: read the resulting current target first. Actual
later evidence can establish a previously missing link; update it instead of freezing uncertainty.
If a target has no original references, use the issued row edits to cite relevant accessible
Evidence first. An assessment does not add canonical support or turn an existing inquiry
into Evidence.
This is the same author's assessment, not independent verification or publication authority.
"""


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def requirements(
    payload: dict[str, Any],
    request: BeliefReconciliationRequest,
    scope: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    catalog, index = draft_edit_targets(payload, scope)
    evidence = {e.handle.token: e for e in request.evidence}
    source_versions: dict[str, str] = {}
    sources = {s.handle.token: s.model_dump(mode="json") for s in request.sources}
    people = {
        o.object.token: {"name": o.canonical_name, "kind": o.kind} for o in request.object_catalog
    }
    prior = {b.belief.token: b for o in request.objects for b in o.beliefs}
    identity = _digest(payload.get("identity_batch"))
    targets = {}
    originals = {}
    for choice in catalog:
        if choice["kind"] != "fields":
            continue
        path, _ = index[choice["target"]]
        row: Any = payload
        for part in path:
            row = row[part]
        if not isinstance(row, dict):
            continue
        fields = {}
        if isinstance(row.get("current_answer"), str) and row["current_answer"].strip():
            fields = {
                key: row[key]
                for key in ("stable_question", "question", "current_answer")
                if row.get(key) is not None
            }
        elif "open_investigations" in path or "investigation_decisions" in path:
            fields = {
                key: row[key]
                for key in (
                    "question",
                    "materiality",
                    "resolution_need",
                    "reason",
                    "working_state",
                    "next_needed",
                )
                if row.get(key)
            }
        if not fields:
            continue
        refs = (
            row.get("basis_evidence_handles")
            or row.get("evidence_handles")
            or row.get("seed_evidence_handles")
            or []
        )
        if not refs and "source_reviews" in path:
            source_row = payload["source_reviews"][path[path.index("source_reviews") + 1]]
            refs = [source_row["evidence"]]
        predecessor = prior.get(str(row.get("belief", "")))
        if predecessor is not None and not fields.get("stable_question"):
            fields["stable_question"] = predecessor.topic
        if not refs and row.get("inherit_prior_support") and predecessor is not None:
            refs = [h.token for h in predecessor.basis_evidence_handles]
        refs = list(dict.fromkeys(refs))
        for ref in refs:
            if ref in evidence:
                item = evidence[ref]
                if ref not in source_versions:
                    source_versions[ref] = _digest(item.model_dump(mode="json"))
                originals[ref] = {"evidence": ref, "signal_type": item.signal_type}
        binding = _digest(
            {
                "choice": choice,
                "row": row,
                "identity": identity,
                "owner": people.get(choice.get("owner", "")),
                "predecessor": predecessor.model_dump(mode="json") if predecessor else None,
                "sources": {h: source_versions.get(h) for h in refs},
                "source_descriptors": {
                    h: sources.get(evidence[h].source_handle.token) for h in refs if h in evidence
                },
                "signal_types": [
                    t.model_dump(mode="json")
                    for t in request.signal_types
                    if any(evidence[h].signal_type == t.signal_type for h in refs if h in evidence)
                ],
            }
        )
        targets[choice["target"]] = {
            "target": choice["target"],
            "question_and_claim": fields,
            "owner": choice.get("owner"),
            "basis_evidence_handles": refs,
            "prior_answer": predecessor.statement if predecessor else None,
            "binding": binding,
        }
    return targets, originals
