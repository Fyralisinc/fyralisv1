"""Source-only identity ingestion. Does not invoke assimilation or a semantic worker."""

from dataclasses import dataclass

from fyralis.evidence import EvidenceCandidate, EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, SourceInstanceId
from fyralis.objects import (
    DirectoryIdentity,
    IdentityResult,
    IdentityService,
    IdentityValidationError,
)


@dataclass(frozen=True)
class IdentityIngestionResult:
    evidence_id: EvidenceId
    identities: IdentityResult
    reconsidered: tuple[tuple[EvidenceId, IdentityResult], ...] = ()


class SourceIdentityIngestor:
    def __init__(
        self,
        evidence: EvidenceLedger,
        identities: IdentityService,
        *,
        directory_source: SourceInstanceId | None = None,
    ) -> None:
        self.evidence = evidence
        self.identities = identities
        self.directory_source = directory_source

    def ingest(
        self,
        candidate: EvidenceCandidate,
        principal: PrincipalContext,
        command_id: str,
        *,
        context_ids: tuple[EvidenceId, ...] = (),
        directory_entries: tuple[DirectoryIdentity, ...] | None = None,
        identity_command_id: str | None = None,
    ) -> IdentityIngestionResult:
        if candidate.tenant_id != principal.tenant_id:
            raise IdentityValidationError("ingestion principal mismatch")
        appended = self.evidence.append_for_identity(candidate, command_id + ":evidence")
        affected: tuple[str, ...] = ()
        if (
            appended.old_head_evidence_id is not None
            and appended.new_head_evidence_id is not None
            and appended.old_head_evidence_id != appended.new_head_evidence_id
        ):
            affected = self.identities.invalidate_support(
                candidate.tenant_id,
                principal,
                appended.old_head_evidence_id,
                command_id + ":invalidate",
            )
        decision_command = (
            identity_command_id if identity_command_id is not None else command_id + ":identity"
        )
        if directory_entries is not None:
            result = self.identities.register_directory(
                candidate.tenant_id,
                principal,
                appended.evidence.evidence_id,
                command_id,
                directory_entries,
            )
        if self.directory_source is not None:
            self.identities.bind_native_author(
                candidate.tenant_id,
                principal,
                appended.evidence.evidence_id,
                self.directory_source,
                command_id,
            )
        if directory_entries is None:
            result = self.identities.resolve(
                candidate.tenant_id,
                principal,
                appended.evidence.evidence_id,
                decision_command,
                context_ids=context_ids,
            )
        late = (
            ()
            if directory_entries is not None
            else self.identities.reconsideration_targets(
                candidate.tenant_id, principal, decision_command
            )
        )
        reconsidered = []
        for key in dict.fromkeys((*affected, *(str(k) for k in late))):
            source = self.evidence.get(candidate.tenant_id, EvidenceId(key), principal)
            if source is None:
                raise IdentityValidationError("affected source is no longer visible")
            head = self.evidence.head(
                candidate.tenant_id,
                source.candidate.source_instance_id,
                source.candidate.source_item_key,
            )
            if head is None or str(head.evidence_id) != key:
                continue  # Superseded source decisions remain historical.
            updated = self.identities.reconsider(
                candidate.tenant_id,
                principal,
                source.evidence_id,
                appended.old_head_evidence_id or source.evidence_id,
                appended.evidence.evidence_id,
                command_id + ":reconsider:" + key,
                as_of_sequence=appended.evidence.evidence_sequence,
            )
            reconsidered.append((source.evidence_id, updated))
        self.evidence.release_identity_route(candidate.tenant_id, command_id + ":evidence")
        return IdentityIngestionResult(appended.evidence.evidence_id, result, tuple(reconsidered))
