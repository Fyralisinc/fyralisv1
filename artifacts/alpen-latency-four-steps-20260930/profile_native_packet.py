"""Count saved request metadata only; never load responses or invoke a provider."""

import copy
import hashlib
import json
import sys
from pathlib import Path

from fyralis.providers.native_joint_wire import compact_payload, expand


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


records = []
for path in sys.argv[1:]:
    request = json.loads(Path(path).read_text())
    prompt = request["prompt"]
    original = json.loads(
        prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
            "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
        )[0]
    )
    compact = compact_payload(original)
    restored = copy.deepcopy(compact)
    defaults = restored.pop("field_defaults")
    for section, values in defaults.items():
        rows = (
            [belief for owner in restored["objects"] for belief in owner["current_beliefs"]]
            if section == "current_beliefs"
            else restored.get(section, [])
        )
        for row in rows:
            for key, value in values.items():
                row.setdefault(key, copy.deepcopy(value))
    assert restored == original
    records.append(
        {
            "input": str(Path(path).resolve()),
            "payload_before_characters": size(original),
            "payload_after_characters": size(compact),
            "saved_characters": size(original) - size(compact),
            "restored_payload_sha256": hashlib.sha256(
                json.dumps(restored, sort_keys=True).encode()
            ).hexdigest(),
            "objects": len(original["objects"]),
            "catalog_objects": len(original["object_catalog"]),
            "evidence": len(original["evidence"]),
        }
    )

# Synthetic equal-meaning output illustrates only the incremental fixed-field savings.
old = {
    "identity_batch": {"finish": True, "sources": []},
    "response": {
        "objects": [{"object": "h_owner", "beliefs": [
            {"decision": "current", "belief": f"state-{i}",
             "basis_evidence_handles": ["h_source"]}
            for i in range(20)
        ]}],
    },
}
new = copy.deepcopy(old)
new["identity_batch"].pop("finish")
for row in new["response"]["objects"][0]["beliefs"]:
    row.pop("decision")
assert expand(old) == expand(new)
print(json.dumps({"saved_inputs": records, "synthetic_output": {
    "before_characters": size(old), "after_characters": size(new),
    "expanded_equal": True,
}}, indent=2))
