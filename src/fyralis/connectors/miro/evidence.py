from __future__ import annotations

import json

from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .types import MiroCoverageReceiptV2, MiroMcpAuthorityV2, MiroResourceSnapshotV2


def miro_evidence_candidate_v2(
    authority: MiroMcpAuthorityV2,
    coverage: MiroCoverageReceiptV2,
    record: MiroResourceSnapshotV2,
    access: AccessLabel,
) -> EvidenceCandidate:
    """Build an in-memory candidate only; this module never writes canonical Evidence."""
    if not authority.enabled:
        raise ValueError("disabled Miro authority cannot produce an Evidence candidate")
    if coverage.team_id != authority.team_id:
        raise ValueError("Miro coverage escaped Evidence authority")
    board_id = record.board_id
    if (
        record.team_id != authority.team_id
        or board_id is None
        or board_id in authority.excluded_board_ids
        or board_id not in coverage.observed_board_ids
        or board_id in coverage.excluded_board_ids
        or board_id in coverage.inaccessible_board_ids
    ):
        raise ValueError("Miro record escaped Evidence authority")
    required = frozenset({f"miro:board:{board_id}"})
    if access.tenant_id != authority.tenant_id or access.required_compartments != required:
        raise ValueError("Miro Evidence access must exactly name the discovered board")
    if record.resource_kind not in {"canvas_svg", "comment", "table", "prototype"}:
        raise ValueError("Miro resource kind is not admitted for an Evidence candidate")
    if record.resource_kind == "canvas_svg":
        content = record.payload.get("svg")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Miro canvas snapshot omitted SVG")
    else:
        content = json.dumps(record.payload, ensure_ascii=False, sort_keys=True)
    return EvidenceCandidate(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_item_key=f"board:{board_id}:{record.resource_kind}:{record.resource_id}",
        revision_key=record.revision_key,
        kind=EvidenceKind.DOCUMENT,
        content=content,
        source_created_at=None,
        source_updated_at=None,
        author_locator=None,
        source_locator=f"https://miro.com/app/board/{board_id}/",
        access=access,
        attributes=(
            ("miro_board_id", board_id),
            ("miro_resource_kind", record.resource_kind),
            ("miro_team_id", record.team_id),
        ),
    )
