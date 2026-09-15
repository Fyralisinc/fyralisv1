"""A prepared source's trusted identity tools for an already active model conversation.

This owns no source routing or State transaction. The batch/workflow coordinator must retain
those responsibilities; tools never invoke the identity model or release held source routes.
"""

import unicodedata

from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.objects import (
    IdentityModelOutput,
    IdentityService,
    IdentitySupport,
    anchor_identity_output,
)
from fyralis.objects.discovery import _source_spans


class SharedIdentitySource:
    def __init__(
        self,
        identities: IdentityService,
        principal: PrincipalContext,
        source: EvidenceId,
        command: str,
        *,
        context_ids: tuple[EvidenceId, ...] = (),
        as_of_sequence: int | None = None,
        expected_registry_version: int | None = None,
    ) -> None:
        self.identities = identities
        self.principal = principal
        self.source = source
        self.command = command
        prepared = identities.prepare(
            principal.tenant_id,
            principal,
            source,
            command,
            context_ids=context_ids,
            as_of_sequence=as_of_sequence,
            compact=True,
            expected_registry_version=expected_registry_version,
        )
        self.context = prepared.context
        self.result = prepared.result
        self.accepted_output = prepared.output
        self._delivered = {c.object_id for c in self.context.candidates}

    def lookup(self, names: tuple[str, ...]) -> dict[str, object]:
        self.context = self.identities.lookup_prepared_objects(
            self.principal.tenant_id,
            self.principal,
            self.source,
            self.command,
            names,
        )
        cards = [
            c.model_dump(mode="json", exclude={"evidence"}, exclude_defaults=True)
            for c in self.context.candidates
        ]
        new = [c for c in cards if c["object_id"] not in self._delivered]
        self._delivered.update(c.object_id for c in self.context.candidates)
        checked = set(self.context.checked_candidate_names)
        unchecked = [
            name
            for name in names
            if " ".join(unicodedata.normalize("NFKC", name).casefold().split()) not in checked
        ]
        return {
            "status": "partial" if unchecked else "checked",
            "unchecked_names": unchecked,
            "new_candidates": new,
            "checked_candidate_names": list(self.context.checked_candidate_names),
            "coverage": "Visible names/alias tokens at the cutoff; not universal absence.",
        }

    def extend(self, issued_evidence_ids: tuple[EvidenceId, ...]) -> None:
        """Caller passes IDs actually issued by its authorized Search receipts."""
        self.context = self.identities.extend_prepared_context(
            self.principal.tenant_id,
            self.principal,
            self.source,
            self.command,
            issued_evidence_ids,
        )

    def apply(self, decisions: IdentityModelOutput) -> dict[str, object]:
        enriched = decisions.model_copy(
            update={
                "proposals": tuple(
                    p.model_copy(
                        update={
                            "support": tuple(
                                dict.fromkeys(
                                    (
                                        IdentitySupport(
                                            evidence_id=self.source, quote=p.mention.quote
                                        ),
                                        *p.support,
                                    )
                                )
                            )
                        }
                    )
                    for p in decisions.proposals
                )
            }
        )
        output = anchor_identity_output(self.context, enriched)
        if self.result is None and output.unanchored_mentions:
            return {
                "status": "rejected",
                "error": "ambiguous_location: select a unique source quote; "
                "identity is not yet applied",
                "unanchored_mentions": [
                    {
                        **a.model_dump(mode="json"),
                        "locations": [
                            {
                                "start": start,
                                "end": end,
                                "quote": self.context.trigger.text[max(0, start - 40) : end + 40],
                            }
                            for start, end in _source_spans(
                                self.context.trigger.text, a.mention.text
                            )
                        ],
                    }
                    for a in output.unanchored_mentions
                ],
            }
        self.result = self.identities.apply_prepared(
            self.principal.tenant_id,
            self.principal,
            self.source,
            self.command,
            output,
        )
        created = [p.local_id for p in output.proposals if p.action == "create"]
        return {
            "status": "accepted",
            "local_to_object_ids": dict(zip(created, self.result.created_object_ids, strict=True)),
            "binding_ids": list(self.result.binding_ids),
            "unresolved_count": self.result.unresolved_count,
            "unanchored_mentions": [a.model_dump(mode="json") for a in output.unanchored_mentions],
        }
