"""Native knowledge tool bindings reuse current authorized readers."""

from typing import cast

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import Contract, EvidenceId
from fyralis.tools import ToolBinding, ToolContext, ToolRef, ToolRejected, ToolResource


class EvidenceReadInput(Contract):
    resource_id: EvidenceId


class EvidenceReadOutput(Contract):
    evidence: Evidence


def evidence_tool(
    ledger: EvidenceLedger,
    *,
    connection_id: str,
    issued_ids: frozenset[EvidenceId],
) -> ToolBinding:
    """Issuance narrows discovery; native get rechecks source access on every read."""

    def read(context: ToolContext, value: Contract) -> EvidenceReadOutput:
        resource_id = cast(EvidenceReadInput, value).resource_id
        if resource_id not in issued_ids:
            raise ToolRejected("unissued_evidence", "Select an issued original source reference.")
        evidence = ledger.get(context.principal.tenant_id, resource_id, context.principal)
        if evidence is None:
            raise ToolRejected(
                "evidence_unavailable", "The original is absent or no longer accessible."
            )
        return EvidenceReadOutput(evidence=evidence)

    def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        evidence = read(context, value).evidence
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=str(evidence.evidence_id),
                role="input",
                label=evidence.candidate.access,
                revision=evidence.candidate.revision_key,
            ),
        )

    return ToolBinding(
        ToolRef(tool_id="fyralis.evidence.read", version=1),
        "Read an issued original under current source permissions",
        "read",
        connection_id,
        EvidenceReadInput,
        EvidenceReadOutput,
        resolve,
        read,
    )
