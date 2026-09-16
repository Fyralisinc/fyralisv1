"""Compact identity orientation and reconciliation deltas for a shared conversation.

Cards are issued candidate identities, not independent Evidence for business claims.
Trusted identity preparation retains the authorization and source-support envelope.
"""

from typing import Any

from fyralis.objects import IdentityContext

COMPACT_IDENTITY_GUIDANCE = """
SHARED IDENTITY — compact-v1
Read the source once to understand both its participants and what changed. Resolve material
participants, enduring entities and meaningful ambiguity, including related people/projects and
clear introductions even when no State entry changes. Do not annotate every noun or pronoun.
OBJECT ELIGIBILITY BEFORE CREATION: require a distinguishable continuing entity established by
source purpose, responsibility or lifecycle. Employees, prospects, proposed projects, maintained
systems and shared versioned documents can qualify at introduction. A task, measurement, result,
scope change or incidental notebook does not automatically need an Object. Prefer unresolved
eligibility to speculative creation. A part/activity is neither automatically its parent nor a
separate entity. Never invent maintenance, native IDs, aliases or merge identities.
Candidate cards are source-backed identity orientation, not proof that this occurrence refers to
that candidate and not Evidence for business claims. Similar subject matter, name equality or a
single plausible candidate cannot settle ambiguity. Search source context when discrimination is
needed. lookup_objects checks names/alias tokens and issues candidates; it is not semantic Search
or proof of universal nonexistence. Before action="create", look up its proposed name unless the
context
explicitly reports complete registry coverage. Evaluate returned collisions; real namesakes can
still be distinct when supported. Lookup truncation means novelty remains unchecked.
PARTIAL AMBIGUITY: preserve known participants and unresolved references separately. Ambiguous
means competing identities (at least two targets); a known collective matches its actual members.
Company fallback may own a supported uncertainty; it is never the ambiguous referent's identity.
A pronoun retains its antecedent's uncertainty. Author metadata applies only to that author's own
unquoted narrative. I/me/my uses ordinary match. Unspecified we/us/our may associate to the issued
author with author_fallback=true; this is attribution, not group identity. Other speakers, quotes
and third-person pronouns cannot use that fallback. Otherwise author_fallback=false.
Submit material decisions with apply_identity_decisions. If none are needed, finish directly;
trusted code records the no-op without another model turn. Each proposal has one singular mention:
{text,quote}, never a mentions array. Copy a short unique trigger quote; code attaches that quote
as source support and calculates offsets. Use only
issued identity IDs or an earlier new local_id. Use support: [] when the trigger quote suffices.
Additional support quotes must come from sources you actually read; use their identity evidence_id,
not a State/Object handle. action="create" requires nonempty local_id, name and kind (never null).
Kinds: person, organization, project, system, document, other. New projects use kind="project".
action="create" has targets: []. Other actions have local_id/name/kind: null and no new definition.
Use lowercase action literals only: match, create, ambiguous, unresolved, not_entity.
match needs at least one target; ambiguous at least two alternatives; unresolved/not_entity none.
Proposal wire example (shape only; substitute actual source text and justified decisions):
```json
{
  "action": "create",
  "mention": {
    "text": "Project Cedar",
    "quote": "Project Cedar is our recovery-engine project."
  },
  "targets": [],
  "local_id": "N1",
  "name": "Project Cedar",
  "kind": "project",
  "support": [],
  "reason": "Source introduces an enduring recovery-engine project.",
  "author_fallback": false
}
```
Put proposals in decisions.proposals using the tool's single-source or batch envelope.
Match repeated new mentions to the previously created local_id.
Keep reasons brief; for create identify the actual source-established independent identity.
Reconsider only affected interpretations; preserve unrelated valid bindings. No accepted decision
may be silently replaced. Correct rejected decisions using the precise error, not the whole batch.
Accepted replies contain new mappings and context_delta: merge keyed partial upserts, remove IDs,
and apply scalar replacements to
previous context. These use the same fields as the initial context: current_beliefs with
stable_question and current_answer, and flat handle strings. A changed current_beliefs list
replaces that owner's list. Unchanged sources and State are not repeated. Continue here and
return the ordinary final belief reconciliation. Candidate IDs are not State-write handles;
use only the State handles issued after identity acceptance.
"""


def compact_identity_context(
    context: IdentityContext, evidence: list[dict[str, Any]] | tuple[dict[str, Any], ...] = ()
) -> dict[str, Any]:
    sources = []
    for source in (context.trigger, *context.context):
        item = source.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
        # Replace duplicated source text only when its mapping is unambiguous.
        matches = [e["handle"] for e in evidence if e.get("content") == source.text]
        if len(matches) == 1:
            item.pop("text", None)
            item["text_from_evidence"] = matches[0]
        sources.append(item)
    return {
        "protocol": "compact-v1",
        "trigger": sources[0],
        "context": sources[1:],
        "candidates": [
            c.model_dump(mode="json", exclude={"evidence"}, exclude_defaults=True)
            for c in context.candidates
        ],
        "candidate_coverage_complete": context.candidate_coverage_complete,
        "checked_candidate_names": list(context.checked_candidate_names),
    }


class ReconciliationDelta:
    """Session-local delivery state. Authoritative requests remain unchanged and journaled."""

    def __init__(self, initial: dict[str, Any]) -> None:
        self.previous = initial

    def update(self, current: dict[str, Any]) -> dict[str, Any]:
        delta: dict[str, Any] = {}
        # Stable State-first order matters when a tool result is projected or truncated.
        for field in dict.fromkeys(
            ("objects", "required_state_review_entry_handles", *current, *self.previous)
        ):
            old, new = self.previous.get(field), current.get(field)
            if old == new:
                continue
            key_field = {
                "evidence": "handle",
                "source_descriptors": "handle",
                "object_catalog": "handle",
                "objects": "object",
                "goals": "handle",
                "stable_question_catalog": "stable_question_id",
            }.get(field)
            if isinstance(old, list) and isinstance(new, list) and key_field is not None:

                def key(item: dict[str, Any], name: str | None = key_field) -> str:
                    assert name is not None
                    handle = item[name]
                    return str(handle["token"] if isinstance(handle, dict) else handle)

                before = {key(item): item for item in old}
                after = {key(item): item for item in new}
                changes = []
                for identifier, item in after.items():
                    previous = before.get(identifier)
                    if previous == item:
                        continue
                    if previous is None:
                        changes.append(item)
                    else:
                        changes.append(
                            {
                                key_field: item[key_field],
                                **{k: v for k, v in item.items() if previous.get(k) != v},
                                **{k: None for k in previous.keys() - item.keys()},
                            }
                        )
                delta[field] = {"remove": sorted(before.keys() - after.keys()), "upsert": changes}
            else:
                delta[field] = {"replace": new}
        self.previous = current
        return delta
