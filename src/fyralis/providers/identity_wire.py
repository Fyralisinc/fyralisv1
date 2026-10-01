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
stable_question and current_answer, and flat handle strings. New owners have a current_beliefs
list. Existing owners receive current_beliefs:{remove:[belief handles],upsert:[complete entries]};
replace each named entry, keep other entries, and apply order when supplied. Null resets the list
to empty. Unchanged sources and State are not repeated. Continue here and
return the ordinary final belief reconciliation. Candidate IDs are not State-write handles;
use only the State handles issued after identity acceptance.
"""


SHARED_SELECTOR_GUIDANCE = (
    COMPACT_IDENTITY_GUIDANCE.split("Submit material decisions with apply_identity_decisions.")[0]
    .replace("SHARED IDENTITY — compact-v1", "SHARED IDENTITY — sparse-v1")
    .replace(
        "Resolve material\nparticipants, enduring entities and meaningful ambiguity, "
        "including related people/projects and\nclear introductions even when no State "
        "entry changes.",
        "Resolve the enduring subjects of material State and Goal changes, including a "
        "counterparty's own plans and named projects. Preserve meaningful ambiguity and "
        "clear continuing introductions. A mixed-party source may have several subjects.",
    )
    .replace(
        'Before action="create", look up its proposed name unless the\ncontext\n'
        "explicitly reports complete registry coverage.",
        "The host checks each proposed creation's exact name for collisions on submission. "
        "Use lookup_objects for related existing candidates or to review a reported collision. "
        "A missing initial candidate is not evidence against creation.",
    )
    + """Return material identity decisions with the final joint State and Goal proposal.
Use lookup_objects and lookup_goals for missing context before deciding. Use
apply_identity_decisions only for a deliberate prefix or concrete binding correction. A source
with no material identity decision needs no identity proposal. Batch independent names into
one lookup_objects call when existing-Object candidates are needed. Lookup returns
source-qualified selectors such as S2/C1; exact author and prior-binding hints may also
carry such selectors. Use only a selector issued for that source, or an
accepted new local identity such as S1/N1. State Object handles, Search Object handles and
canonical obj_ IDs are orientation, never identity targets. No initial candidate list is
complete or required for creation. If a source clearly introduces an enduring entity,
propose create even when no candidate card was supplied; the host checks its exact name
on submission.
Call lookup_objects before matching an
existing plain-text name only when its source-local selector was not issued among
initial_exact_candidates. These compact exact hits are precomputed by the host; their
absence is not a novelty proof. A name match does not prove sameness; retain uncertainty
for unresolved namesakes.
Give each supported State or Goal its source-established enduring subject. When that subject
is genuinely new, propose its creation with its State and Goals in the final joint proposal. Do not
create an incidental Object merely to give State an owner;
no separate apply call is needed merely to obtain its handle. If a material fact remains useful
but its specific owner is not established, retain that fact
under the issued company State fallback. Keep the source label and
uncertainty explicit. Company ownership is not an identity binding. A later reassessment can
resolve it.
Each proposal has a short source-local decision_key such as I1 and a subject label such as
"Alpen Bridge". The key identifies the same decision on replay or correction; keep it stable
when changing the decision. The subject describes who or what you mean. Neither needs to be
an exact substring of the source. Do not supply a quote, passage, occurrence or offset.
The issued source Evidence is automatically included as support. Additional support, when
needed, lists only Evidence IDs that were actually issued and read. Omit ordinary pronoun
decisions unless needed for material identity; a supported company State or Goal need not
bind every "we" or "our". Omit incidental entities and routine not_entity proposals;
explicitly correct an old wrong decision.
Creation uses nonempty local_id, name and kind with targets: []; later decisions may use that
local_id in the same source. Other actions use local_id/name/kind: null. Match uses at least one
target, ambiguous at least two, unresolved/not_entity none. Keep reasons brief, especially for
creation, namesake distinction, collective reference or unresolved material identity.
Accepted replies preserve your source/local references and contain context_delta. Merge
context_delta with the current State view; unchanged sources and State are not repeated.
For existing owners, current_beliefs:{remove,upsert,order?} removes named entries, replaces or
adds complete entries keyed by belief, and applies order when supplied. Other entries remain.
New owners carry a complete current_beliefs list; null restores an empty list.
Exact name lookup also issues relevant current State before submission; a bare catalog card
does not establish absent State. Identity selectors are used for matching, while issued Object
handles from that context are used for State and Goals.
Candidate selectors never become State-write handles. Preserve accepted sources when
correcting a rejected proposal.
"""
)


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


def state_entry_upserts(owner: dict[str, Any]) -> list[dict[str, Any]]:
    """Entries newly delivered by either a new owner or an existing owner's patch."""
    entries = owner.get("current_beliefs")
    return entries.get("upsert", []) if isinstance(entries, dict) else entries or []


def _entry_delta(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    old = {item["belief"]: item for item in before}
    new = {item["belief"]: item for item in after}
    natural_order = [key for key in old if key in new] + [key for key in new if key not in old]
    return {
        "remove": [key for key in old if key not in new],
        "upsert": [item for key, item in new.items() if old.get(key) != item],
        **({"order": list(new)} if natural_order != list(new) else {}),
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
                "goal_lookup_definitions": "handle",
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
                        patch = {
                            key_field: item[key_field],
                            **{k: v for k, v in item.items() if previous.get(k) != v},
                            **{k: None for k in previous.keys() - item.keys()},
                        }
                        if field == "objects" and isinstance(patch.get("current_beliefs"), list):
                            patch["current_beliefs"] = _entry_delta(
                                previous.get("current_beliefs") or [], item["current_beliefs"]
                            )
                        changes.append(patch)
                delta[field] = {"remove": sorted(before.keys() - after.keys()), "upsert": changes}
            else:
                delta[field] = {"replace": new}
        self.previous = current
        return delta
