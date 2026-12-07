"""Connect an exact Learning contact to the staff Work that already owns it."""

from fyralis.app.staff_collections_evidence import (
    STAFF_COLLECTIONS_SOURCE,
    StaffCollectionsEvidence,
)
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.semantic_loop import CapabilityHumanQuestion


def already_asked_by_collections(
    bridge: StaffCollectionsEvidence,
    principal: PrincipalContext,
    grounding: tuple[EvidenceId, ...],
    proposed: CapabilityHumanQuestion,
) -> bool:
    host = bridge.host
    mailbox = host.staff_questions
    if not grounding or principal.tenant_id != host.tenant_id or mailbox is None:
        return False
    with bridge.cases._db(principal) as connection:
        observations = connection.execute(
            """SELECT s.evidence_id, jsonb_object_agg(a.attribute_key, a.attribute_value)
               FROM evidence.document_revision_sections s
               JOIN evidence.document_revision_attributes a
               USING (tenant_id,source_instance_id,document_key,revision_key)
               WHERE s.tenant_id=%s AND s.source_instance_id=%s AND s.evidence_id=ANY(%s)
                 AND a.attribute_key IN (
                   'staff_subscription_id','staff_case_id','staff_work_question_id'
                 )
               GROUP BY s.evidence_id,s.document_key,s.revision_key HAVING count(*)=3""",
            (str(principal.tenant_id), str(STAFF_COLLECTIONS_SOURCE), list(map(str, grounding))),
        ).fetchall()
    if not observations:
        return False
    assert host.evidence is not None
    visible = host.evidence.visible_ids(
        principal.tenant_id,
        tuple(EvidenceId(row[0]) for row in observations),
        principal,
    )
    for evidence_id, attributes in observations:
        if EvidenceId(evidence_id) not in visible:
            continue
        try:
            case = next(
                (
                    case
                    for case in bridge.cases.cases(principal, attributes["staff_subscription_id"])
                    if case.case_id == attributes["staff_case_id"]
                ),
                None,
            )
            current = None if case is None else bridge.current_inquiry(principal, case)
        except PermissionError:
            continue
        if current is None or current.question_id != attributes["staff_work_question_id"]:
            continue
        obligation = " ".join(current.question.casefold().split())
        if obligation not in {
            " ".join(proposed.question.casefold().split()),
            " ".join(proposed.condition.casefold().split()),
        }:
            continue
        recipients = {
            ref.canonical_id
            for candidate in host.references.candidates(principal)
            if (ref := candidate.reference).native_kind == "staff_channel"
            and ref.native_id == mailbox.resource_id(current.recipient)
            and ref.connection_id == host.connection_id
            and host.references.current(principal, ref)
        }
        if recipients == {str(proposed.recipient_object_id)}:
            return True
    return False
