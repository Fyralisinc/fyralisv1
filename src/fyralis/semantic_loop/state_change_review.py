"""One ephemeral authoritative draft and a bounded, non-authoritative impact review.

Matching and textual differences nominate questions for model judgment; neither establishes
contradiction nor requires preserving obsolete words. Existing normalization/admission still
owns writes. Only the current authorized request is inspected; no global KEEP is introduced.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from difflib import SequenceMatcher
from typing import Any

from fyralis.semantic_loop import question_review
from fyralis.semantic_loop.belief_reconciliation import BeliefReconciliationRequest

_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "has",
        "have",
        "had",
        "on",
        "in",
        "of",
        "to",
        "for",
        "and",
        "or",
        "with",
        "by",
        "as",
        "at",
        "what",
        "who",
        "how",
        "current",
        "status",
        "assignment",
        "remains",
        "remain",
        "this",
        "that",
        "its",
        "their",
        "it",
        "not",
        "only",
        "from",
    ]
)
_TICKET = re.compile(r"\b[A-Za-z][A-Za-z0-9]{1,12}-\d+\b")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text) if w.lower() not in _STOP and len(w) > 2}


def removed_text(before: str, after: str) -> list[str]:
    """Show omitted spans without interpreting whether their meaning should survive."""
    old, new = before.split(), after.split()
    return [
        " ".join(old[i:j])
        for tag, i, j, _, _ in SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes()
        if tag in {"delete", "replace"} and i != j
    ]


class StateChangeReview:
    """Session-local draft. stage is also used after authorized context expands."""

    def __init__(self) -> None:
        self._payload: dict[str, Any] | None = None
        self._request: BeliefReconciliationRequest | None = None
        self._digest = ""
        self._items: dict[str, dict[str, Any]] = {}
        self._acknowledgements: dict[str, str] = {}
        self._last_amend: tuple[str, str, dict[str, Any]] | None = None

    def stage(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, Any]:
        if self._payload is not None and payload != self._payload:
            raise ValueError("A State draft already exists; change it through amend_state_changes")
        return self._stage(payload, request)

    @property
    def has_draft(self) -> bool:
        return self._payload is not None

    def _stage(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, Any]:
        # Validate the actual candidate wire without using normalized operations as another draft.
        question_review.normalize(payload, request)
        new_items = self._review_items(payload, request)
        previous = set(self._items)
        self._payload = copy.deepcopy(payload)
        self._request = request
        self._digest = _digest({"payload": payload, "context": request.model_dump(mode="json")})
        self._items = new_items
        self._acknowledgements = {
            key: value for key, value in self._acknowledgements.items() if key in self._items
        }
        return self._packet(previous)

    def _packet(self, previous: set[str]) -> dict[str, Any]:
        pending = [item for key, item in self._items.items() if key not in self._acknowledgements]
        # Send each source and proposal once even when several sibling answers need review.
        sources: dict[str, dict[str, Any]] = {}
        proposals: dict[str, dict[str, Any]] = {}
        compact = copy.deepcopy(pending)
        for item in compact:
            for source in item.pop("evidence"):
                sources[source["handle"]] = source
            proposal = item.pop("proposed_change", None)
            if proposal is not None:
                proposal_id = "change_" + _digest(proposal)[:16]
                proposals[proposal_id] = dict(proposal, change_id=proposal_id)
                item["change_id"] = proposal_id
        return {
            "draft_digest": self._digest,
            "settled": not pending,
            "review_items": compact,
            "proposed_changes": list(proposals.values()),
            "evidence": list(sources.values()),
            "retired_review_ids": sorted(previous - self._items.keys()),
            "coverage": "Bounded candidates from issued authorized observed State; not exhaustive.",
            "instructions": "Matches nominate comparison, not contradiction or staleness. "
            "Amend this draft or explain why each answer is unaffected, historical, corrected, "
            "expired, relocated, a differing perspective, or an unresolved contradiction. "
            "Preserve attribution, time and scope; an owner label is not a speaker. "
            "Removed text is review context, not a requirement to preserve obsolete wording. "
            "Acknowledgment is a model judgment, not proof that perspectives agree.",
        }

    def amend(
        self,
        digest: str,
        replacements: list[dict[str, Any]] | None = None,
        acknowledgements: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        edits, acks = replacements or [], acknowledgements or []
        signature = _digest({"replacements": edits, "acknowledgements": acks})
        if (
            self._last_amend
            and self._last_amend[:2] == (digest, signature)
            and self._digest == self._last_amend[2]["draft_digest"]
        ):
            return copy.deepcopy(self._last_amend[2])
        self._check_digest(digest)
        assert self._payload is not None and self._request is not None
        candidate_payload = copy.deepcopy(self._payload)
        rows = {r["evidence"]: r for r in candidate_payload["source_reviews"]}
        touched: set[tuple[str, int]] = set()
        for edit in edits:
            evidence, index = edit["evidence"], edit["candidate_index"]
            if evidence not in rows or not isinstance(index, int) or isinstance(index, bool):
                raise ValueError("amendment requires an issued source and candidate index")
            key = (evidence, index)
            if key in touched:
                raise ValueError("one amendment per candidate position")
            touched.add(key)
            candidates = rows[evidence]["candidates"]
            if index < 0 or index > len(candidates):
                raise ValueError("candidate index is outside the current draft")
            replacement = copy.deepcopy(edit["candidate"])
            if replacement is None:
                # A tombstone during this operation keeps all original indexes stable.
                if index == len(candidates):
                    raise ValueError("cannot remove an absent candidate")
                candidates[index] = None
            elif index == len(candidates):
                candidates.append(replacement)
            else:
                candidates[index] = replacement
        for row in rows.values():
            row["candidates"] = [
                candidate for candidate in row["candidates"] if candidate is not None
            ]
            row["no_additional_changes_reason"] = (
                None
                if row["candidates"]
                else row.get("no_additional_changes_reason")
                or "Staged changes withdrawn during review."
            )
        # Validate every mutation before changing the authoritative draft.
        question_review.normalize(candidate_payload, self._request)
        new_items = self._review_items(candidate_payload, self._request)
        for ack in acks:
            if ack.get("review_id") not in new_items:
                raise ValueError(
                    "acknowledgement must name a current review item; amendments changed it"
                )
            if not isinstance(ack.get("reason"), str) or not ack["reason"].strip():
                raise ValueError("review acknowledgement requires a reason")
        previous = set(self._items)
        self._stage(candidate_payload, self._request)
        self._acknowledgements.update({ack["review_id"]: ack["reason"] for ack in acks})
        result = self._packet(previous)
        self._last_amend = digest, signature, copy.deepcopy(result)
        return result

    def refresh(self, request: BeliefReconciliationRequest) -> dict[str, Any]:
        if self._payload is None:
            raise ValueError("no State draft is staged")
        return self.stage(self._payload, request)

    def finish(self, digest: str) -> dict[str, Any]:
        self._check_digest(digest)
        if self._items.keys() - self._acknowledgements.keys():
            raise ValueError("State change review remains unsettled")
        assert self._payload is not None
        return copy.deepcopy(self._payload)

    def _check_digest(self, digest: str) -> None:
        if self._payload is None or digest != self._digest:
            raise ValueError("stale or unknown State draft digest")

    @staticmethod
    def _review_items(
        payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, dict[str, Any]]:
        entries = {
            b.belief.token: (o, b)
            for o in request.objects
            if o.write_scope in {"direct", "affected_existing", "referenced_close_only"}
            for b in o.beliefs
            if b.formation_mode == "observed"
        }
        evidence = {e.handle.token: e for e in request.evidence}
        changes = [
            dict(candidate, source_review=row["evidence"], candidate_index=index)
            for row in payload["source_reviews"]
            for index, candidate in enumerate(row["candidates"])
            if candidate["disposition"] == "state"
        ]
        for obj in payload["response"]["objects"]:
            changes.extend(
                dict(removal, object=obj["object"], current_answer="", question=None, removal=True)
                for removal in obj.get("remove", [])
            )
        source_checks = [
            {"source_check": handle.token, "basis_evidence_handles": [handle.token]}
            for handle in request.trigger_evidence_handles
            if handle.token in evidence
        ]
        sources = {source.handle.token: source for source in request.sources}
        items: dict[str, dict[str, Any]] = {}
        covered: set[tuple[str, str]] = set()
        for change in [*changes, *source_checks]:
            source_check = change.get("source_check")
            target = change.get("belief")
            after = change.get("current_answer") or ""
            before = entries[target][1].statement if target in entries else ""
            text = " ".join((change.get("question") or "", before, after))
            tickets = {t.lower() for t in _TICKET.findall(text)}
            words = _words(text)
            basis = [evidence[h] for h in change.get("basis_evidence_handles", []) if h in evidence]
            tickets.update(t.lower() for e in basis for t in _TICKET.findall(e.content))
            if source_check:
                words = _words(evidence[source_check].content)
            grounded = {
                h.token
                for e in basis
                for h in (
                    *e.bound_object_handles,
                    *(handle for reference in e.references for handle in reference.object_handles),
                )
            }
            ranked: list[tuple[int, str, str]] = []
            for token, (owner, belief) in entries.items():
                if owner.write_scope == "referenced_close_only" and token != target:
                    continue
                if source_check and (source_check, token) in covered:
                    continue
                other = belief.topic + " " + belief.statement
                shared = words & _words(other)
                if source_check:
                    shared -= _words(owner.canonical_name)
                exact = tickets & {t.lower() for t in _TICKET.findall(other)}
                if token == target:
                    rank, reason = 100, "proposed_revision_or_removal"
                elif exact:
                    rank, reason = 50 + len(exact), "exact_source_native_reference"
                elif len(shared) >= 2:
                    rank, reason = len(shared), "possible_lexical_overlap"
                    if owner.object.token in grounded:
                        rank, reason = rank + 5, "grounded_object_and_lexical_overlap"
                else:
                    continue
                ranked.append((rank, token, reason))
            ranked.sort(key=lambda item: (-item[0], item[1]))
            if source_check:
                # Preserve one narrow, already-grounded cross-owner connection even when
                # direct-owner word overlap dominates. This nominates review, not truth.
                linked = []
                for rank, token, _reason in ranked:
                    owner, belief = entries[token]
                    links = {h.token for h in belief.grounded_object_handles} - {owner.object.token}
                    shared_links = links & grounded
                    if owner.object.token not in grounded and shared_links:
                        linked.append((len(shared_links) / len(links), rank, token))
                linked.sort(key=lambda item: (-item[0], -item[1], item[2]))
                if linked:
                    chosen = linked[0][2]
                    exact_ranked = [item for item in ranked if item[0] >= 50]
                    bridge = [
                        item for item in ranked if item[1] == chosen and item not in exact_ranked
                    ]
                    remainder = [
                        item for item in ranked if item not in exact_ranked and item not in bridge
                    ]
                    ranked = [*exact_ranked, *bridge, *remainder]
            for _, token, reason in ranked[:7]:
                owner, belief = entries[token]
                comparison_evidence = {e.handle.token: e for e in basis}
                comparison_evidence.update(
                    {
                        h.token: evidence[h.token]
                        for h in belief.basis_evidence_handles
                        if h.token in evidence
                    }
                )
                item = {
                    "belief": token,
                    "object": owner.object.token,
                    "owner": owner.canonical_name,
                    "question": belief.topic,
                    "before": belief.statement,
                    "after": after if token == target else None,
                    "removed_text": removed_text(belief.statement, after)
                    if token == target
                    else [],
                    "match": reason,
                    "review_kind": "source_check" if source_check else "proposed_change",
                    "evidence": [
                        {
                            **e.model_dump(mode="json"),
                            "handle": e.handle.token,
                            "source": sources[e.source_handle.token].model_dump(mode="json")
                            if e.source_handle.token in sources
                            else None,
                        }
                        for e in comparison_evidence.values()
                    ],
                    "before_effective_at": belief.effective_at.isoformat()
                    if belief.effective_at is not None
                    else None,
                    "before_basis_evidence_handles": [
                        h.token for h in belief.basis_evidence_handles
                    ],
                    "grounded_object_handles": [h.token for h in belief.grounded_object_handles],
                    "candidate_shortlist_truncated": len(ranked) > 7,
                }
                if source_check:
                    item["source_check"] = source_check
                else:
                    item["proposed_change"] = change
                    covered.update((e.handle.token, token) for e in basis)
                review_id = "review_" + _digest(item)[:20]
                items[review_id] = dict(item, review_id=review_id)
        return items
