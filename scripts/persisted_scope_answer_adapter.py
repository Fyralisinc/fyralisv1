"""Evaluation-only final-answer wire shape compiled into existing State operations."""

from __future__ import annotations

import copy
import json

from fyralis.providers import CodexCliProvider

GUIDANCE = """FINAL ANSWER OUTPUT CONTRACT
For existing entries that remain active, return resolve instead of keep/revise. First write the
complete final statement that should actually remain in State after this update, including any
necessary scope. Copy an already adequate original statement verbatim; preserve supported explicit
historical/as-of statements unchanged. Do not silently supply a missing scope in the reason.
The runtime compares proposed words with the original and generates KEEP or REVISE. You do not
choose KEEP/REVISE in the response. Supply reason for adequacy, and support_mode, epistemic_form,
and Evidence basis for a changed statement. Unchanged answers may use empty basis. Changed answers
need ordinary issued Evidence support. Do not propose metadata-only or cosmetic changes.
ADD, SUPPORT and CLOSE retain their original meanings and fields. One disposition per entry:
resolve cannot accompany support/close for the same entry. Preserve required-entry accounting,
new assertions, complete historical facts, source qualifications and existing repair boundaries.
"""


def answer_schema(schema):
    result = copy.deepcopy(schema)
    for variant in result["properties"]["calls"]["items"]["anyOf"]:
        props = variant["properties"]
        if props["tool"].get("const") != "update_object_state":
            continue
        revision = copy.deepcopy(props["revise"]["items"])
        revision["properties"]["basis_evidence_handles"]["minItems"] = 0
        revision["properties"]["reason"] = copy.deepcopy(
            props["keep"]["items"]["properties"]["reason"]
        )
        revision["required"].append("reason")
        props["resolve"] = {
            "type": "array",
            "maxItems": props["revise"].get("maxItems", 256),
            "items": revision,
        }
        del props["revise"]
        del props["keep"]
        variant["required"] = [k for k in variant["required"] if k not in ("revise", "keep")] + [
            "resolve"
        ]
    return result


def compile_answers(request, raw):
    data = json.loads(raw)
    issued = {
        (s.object_handle.token, e.entry.token): e.statement
        for s in request.object_local_states
        for e in s.entries
    }
    for call in data["calls"]:
        if call.get("tool") != "update_object_state":
            continue
        if "keep" in call or "revise" in call:
            raise ValueError("answer-first forbids parallel operation fields")
        call["keep"] = []
        call["revise"] = []
        seen = {x["entry"] for op in ("close", "support") for x in call.get(op, [])}
        for item in call.pop("resolve"):
            key = (call["object"], item["entry"])
            if key not in issued:
                raise ValueError("answer-first target entry is unissued for owner")
            if item["entry"] in seen:
                raise ValueError("duplicate entry disposition")
            seen.add(item["entry"])
            original = issued[key]
            proposed = item["statement"]
            if original == proposed:
                keep = {"entry": item["entry"], "reason": item["reason"]}
                if item["basis_evidence_handles"]:
                    keep["reconsidered_evidence_handles"] = item["basis_evidence_handles"]
                call["keep"].append(keep)
            elif " ".join(original.casefold().split()) == " ".join(proposed.casefold().split()):
                raise ValueError("cosmetic-only final-answer change")
            else:
                if not item["basis_evidence_handles"]:
                    raise ValueError("changed answer lacks Evidence")
                call["revise"].append({k: v for k, v in item.items() if k != "reason"})
    return json.dumps(data).encode()


class AnswerFirstProvider(CodexCliProvider):
    def __init__(self, config, transport):
        self.request = None

        def runner(command, prompt, workspace, timeout):
            schema_path = workspace / "semantic-turn-response.schema.json"
            schema_path.write_text(json.dumps(answer_schema(json.loads(schema_path.read_text()))))
            result = transport(command, prompt + "\n\n" + GUIDANCE, workspace, timeout)
            path = workspace / "semantic-turn-response.json"
            if result.returncode == 0 and path.exists():
                compiled = compile_answers(self.request, path.read_bytes())
                (
                    transport.root / f"physical-{transport.calls:03}" / "compiled-response.json"
                ).write_bytes(compiled)
                path.write_bytes(compiled)
            return result

        super().__init__(config, runner=runner)

    def deliberate(self, request):
        self.request = request
        return super().deliberate(request)
