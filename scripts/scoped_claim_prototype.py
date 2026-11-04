"""Evaluation-only scoped meaning compiler. No database or production wiring."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

from fyralis.foundation import HandleKind
from fyralis.providers import CodexCliProvider
from fyralis.providers.codex_cli import (
    _handle_map,
    _parse_transport_response,
    _strict_output_schema,
)
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ENTRY_CHARACTERS,
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    object_local_state_scope_allows,
)

VERSION = "scoped-claim-prototype-v1"
NORMALIZATION = """NORMALIZE SOURCE MEANING BEFORE FORMING OR UPDATING STATE
For each material assertion, determine exactly what it describes, who asserts it, and when or
under what conditions it applies. A source's current knowledge at report time is different from
an event measurement or the company's current knowledge. Resolve that distinction before fusing
an answer, including the first time an outcome is stored. Preserve the necessary scope in the
actual answer. Source timestamps date the report; they do not automatically date its events or
establish complete company knowledge. Never invent a cutoff. Unknown material scope stays unknown.

Reuse a question's identity for its changed answer. A January measurement and knowledge about
whether other reviews exist answer different questions. An incidental source-knowledge clause
can remain in Evidence rather than be copied into the event answer. Preserve historical knowledge
when it is independently useful or already explicitly qualified in an existing useful answer.
An already explicit historical cutoff is not invalidated by a later event. Preserve it unchanged.

Resolve each component of existing answers against its own scope. Do not silently supply a missing
cutoff in a KEEP reason, or let the episode label date every clause. Preserve corrected historical
measurements, entry conditions and material source attribution. Add distinct later outcomes; do
not replace an earlier episode with the latest one. A delayed old record does not erase later
knowledge, but an authoritative correction can change an older measurement. Preserve uncorrected
facts. Completion of prerequisites does not establish completion of their dependent activity.
"""
WIRE = """SCOPED CLAIM PROPOSAL WIRE
Use the supplied scoped schema. For update_object_state, emit add/resolve/support/close.
resolve replaces model-output keep/revise; those names elsewhere describe the internal compiled
operations only. For ADD and RESOLVE supply claims, not a separate statement. Each claim has ordered
parts with kind assertion, attribution or applicability, and issued basis_evidence_handles.
Separate clauses with different reference frames into different claims; do not label an entire
mixed paragraph as one assertion. Put each necessary qualification into the actual literal parts.
Parts are the final words, including spaces and punctuation: the runtime concatenates all parts
and claims exactly, without another rewrite. Several claims may jointly answer one useful question;
put independently useful other questions in separate ordinary entries, respecting write authority.
An already adequate answer should be reproduced exactly through its parts. If assembled text is
identical, the runtime emits KEEP; changed text requires normal REVISE and Evidence. Unsupported
cosmetic rewriting is rejected. Unchanged claims can have empty basis only when copied verbatim
from the same existing entry; changed answers retaining such claims require extend support.
Explicitly supply reconsidered_evidence_handles for current-trigger KEEP reassessment when required;
do not confuse historical grounding with current reconsideration. A reason cannot add saved meaning.
SUPPORT/CLOSE retain existing fields and meaning. One disposition per required entry. Search is
still allowed and exclusive when necessary; it is not a State finalization.
"""


def scoped_schema(request):
    result = copy.deepcopy(_strict_output_schema(request))
    for variant in result["properties"]["calls"]["items"]["anyOf"]:
        props = variant["properties"]
        if props["tool"].get("const") != "update_object_state":
            continue
        basis = copy.deepcopy(props["revise"]["items"]["properties"]["basis_evidence_handles"])
        basis["minItems"] = 0
        part = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "kind": {"type": "string", "enum": ["assertion", "attribution", "applicability"]},
                "text": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": MAX_OBJECT_STATE_ENTRY_CHARACTERS,
                },
            },
            "required": ["kind", "text"],
        }
        claims = {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "parts": {"type": "array", "minItems": 1, "items": part},
                    "basis_evidence_handles": basis,
                },
                "required": ["parts", "basis_evidence_handles"],
            },
        }
        for item in (props["add"]["items"], props["revise"]["items"]):
            del item["properties"]["statement"]
            del item["properties"]["basis_evidence_handles"]
            item["properties"]["claims"] = copy.deepcopy(claims)
            item["required"] = [
                k for k in item["required"] if k not in ("statement", "basis_evidence_handles")
            ] + ["claims"]
        resolve = props.pop("revise")
        keep = props.pop("keep")
        # RESOLVE includes unchanged answers: inherit the uncapped KEEP capacity.
        if "maxItems" not in keep:
            resolve.pop("maxItems", None)
        else:
            resolve["maxItems"] = resolve.get("maxItems", 0) + keep["maxItems"]
        item = resolve["items"]
        item["properties"]["reason"] = keep["items"]["properties"]["reason"]
        item["properties"]["reconsidered_evidence_handles"] = copy.deepcopy(basis)
        item["required"] += ["reason", "reconsidered_evidence_handles"]
        props["resolve"] = resolve
        variant["required"] = [k for k in variant["required"] if k not in ("keep", "revise")]
        variant["required"].append("resolve")
    return result


def assemble(claims, issued, *, original=None, extend=False):
    texts, basis = [], []
    if not isinstance(claims, list) or not claims:
        raise ValueError("empty scoped answer")
    for claim in claims:
        if set(claim) != {"parts", "basis_evidence_handles"}:
            raise ValueError("invalid claim fields")
        parts = claim["parts"]
        if not parts or not any(p.get("kind") == "assertion" for p in parts):
            raise ValueError("claim lacks assertion")
        for part in parts:
            if (
                set(part) != {"kind", "text"}
                or part["kind"] not in ("assertion", "attribution", "applicability")
                or not isinstance(part["text"], str)
                or not part["text"].strip()
            ):
                raise ValueError("invalid claim part")
        text = "".join(p["text"] for p in parts)
        handles = claim["basis_evidence_handles"]
        if not isinstance(handles, list) or any(h not in issued for h in handles):
            raise ValueError("unissued claim Evidence")
        if not handles and (original is None or text not in original):
            raise ValueError("new claim lacks Evidence")
        texts.append(text)
        basis.extend(handles)
    statement = "".join(texts)
    if len(statement) > MAX_OBJECT_STATE_ENTRY_CHARACTERS:
        raise ValueError("assembled answer exceeds State limit")
    if (
        statement != original
        and original is not None
        and not extend
        and any(not c["basis_evidence_handles"] for c in claims)
    ):
        raise ValueError("retained unsupported component requires EXTEND")
    basis = list(dict.fromkeys(basis))
    if len(basis) > MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE:
        raise ValueError("assembled answer exceeds basis limit")
    return statement, basis


def compile_proposal(request, raw):
    data = json.loads(raw)
    issued = _handle_map(request, HandleKind.EVIDENCE)
    targets = {s.object_handle.token: s for s in request.object_local_states}
    trigger_handles = set(request.context.trigger.evidence_handles)
    new_owners = {
        h.token
        for e in request.context.visible_evidence
        if e.handle in trigger_handles
        for h in e.bound_object_handles
    } & {h.token for h in request.object_state_target_handles}
    for owner in new_owners - targets.keys():
        targets[owner] = SimpleNamespace(write_scope="direct", entries=())
    seen_owners = set()
    for call in data["calls"]:
        if call.get("tool") != "update_object_state":
            continue
        if set(call) != {"tool", "object", "add", "resolve", "support", "close"}:
            raise ValueError("invalid scoped update envelope")
        owner = call["object"]
        if owner in seen_owners or owner not in targets:
            raise ValueError("duplicate or unissued owner")
        seen_owners.add(owner)
        target = targets[owner]
        entries = {e.entry.token: e for e in target.entries}
        seen = set()
        for op in ("support", "close"):
            for item in call[op]:
                token = item["entry"]
                if token in seen or token not in entries:
                    raise ValueError("duplicate or unissued disposition")
                seen.add(token)
                if not object_local_state_scope_allows(target.write_scope, op):
                    raise ValueError("forbidden write scope")
        call["keep"], call["revise"] = [], []
        for item in call.pop("resolve"):
            token = item["entry"]
            if (
                token in seen
                or token not in entries
                or entries[token].formation_mode == "synthesized"
            ):
                raise ValueError("duplicate, unissued or synthesized resolution")
            seen.add(token)
            statement, basis = assemble(
                item["claims"],
                issued,
                original=entries[token].statement,
                extend=item["support_mode"] == "extend",
            )
            if statement == entries[token].statement:
                op = "keep"
                result = {
                    "entry": token,
                    "reason": item["reason"],
                    "reconsidered_evidence_handles": item["reconsidered_evidence_handles"],
                }
            else:
                if " ".join(statement.casefold().split()) == " ".join(
                    entries[token].statement.casefold().split()
                ):
                    raise ValueError("cosmetic-only revision")
                if not basis:
                    raise ValueError("revision lacks Evidence")
                op = "revise"
                result = {
                    "entry": token,
                    "statement": statement,
                    "epistemic_form": item["epistemic_form"],
                    "support_mode": item["support_mode"],
                    "basis_evidence_handles": basis,
                }
            if not object_local_state_scope_allows(target.write_scope, op):
                raise ValueError("forbidden write scope")
            call[op].append(result)
        for item in call["add"]:
            if not object_local_state_scope_allows(target.write_scope, "add"):
                raise ValueError("forbidden ADD scope")
            statement, basis = assemble(item.pop("claims"), issued)
            item.update(statement=statement, basis_evidence_handles=basis)
    compiled = json.dumps(data).encode()
    _parse_transport_response(request, compiled)
    return compiled


class ScopedClaimProvider(CodexCliProvider):
    def __init__(self, config, transport):
        self.request = None

        def runner(command, prompt, workspace, timeout):
            path = workspace / "semantic-turn-response.schema.json"
            if not path.exists():
                return transport(command, prompt, workspace, timeout)
            path.write_text(json.dumps(scoped_schema(self.request)))
            result = transport(command, prompt + "\n\n" + WIRE, workspace, timeout)
            output = workspace / "semantic-turn-response.json"
            if result.returncode == 0 and output.exists():
                compiled = compile_proposal(self.request, output.read_bytes())
                (
                    transport.root / f"physical-{transport.calls:03}" / "compiled-response.json"
                ).write_bytes(compiled)
                output.write_bytes(compiled)
            return result

        super().__init__(config, runner=runner)

    def deliberate(self, request):
        self.request = request
        return super().deliberate(request)
