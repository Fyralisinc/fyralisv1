"""A prepared source's trusted identity tools for an already active model conversation.

This owns no source routing or State transaction. The batch/workflow coordinator must retain
those responsibilities; tools never invoke the identity model or release held source routes.
"""

import unicodedata

from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.objects import (
    IdentityModelOutput,
    IdentityOutput,
    IdentityProposal,
    IdentityService,
    IdentitySupport,
    IdentityValidationError,
    anchor_identity_output,
    source_spans,
    validate_identity_output,
)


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
        on_demand_candidates: bool = False,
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
            candidate_names=() if on_demand_candidates else None,
            expected_registry_version=expected_registry_version,
        )
        self.context = prepared.context
        self.result = prepared.result
        self.accepted_output = prepared.output
        self._delivered = {c.object_id for c in self.context.candidates}

    def lookup(
        self, names: tuple[str, ...], *, exact_names_only: bool = False
    ) -> dict[str, object]:
        self.context = self.identities.lookup_prepared_objects(
            self.principal.tenant_id,
            self.principal,
            self.source,
            self.command,
            names,
            exact_names_only=exact_names_only,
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
        if any(p.decision_key is not None for p in decisions.proposals) and any(
            p.decision_key is None for p in decisions.proposals
        ):
            raise IdentityValidationError("cannot mix source-key and historical mention decisions")
        if all(p.decision_key is not None for p in decisions.proposals):
            output = validate_identity_output(
                self.context,
                IdentityOutput(
                    proposals=tuple(
                        IdentityProposal(
                            **{
                                **p.model_dump(exclude={"mention", "support"}),
                                "support": tuple(
                                    dict.fromkeys(
                                        (
                                            IdentitySupport(evidence_id=self.source),
                                            *p.support,
                                        )
                                    )
                                ),
                            }
                        )
                        for p in decisions.proposals
                    )
                ),
            )
            return self.apply_anchored(output)
        enriched = decisions.model_copy(
            update={
                "proposals": tuple(
                    p.model_copy(
                        update={
                            "support": tuple(
                                dict.fromkeys(
                                    (
                                        IdentitySupport(
                                            evidence_id=self.source,
                                            quote=(
                                                p.mention.quote
                                                if p.mention is not None
                                                else None
                                            ),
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
                                "suggested_unique_quote": _unique_quote_for_mention(
                                    self.context.trigger.text, a.mention.text, start, end
                                ),
                            }
                            for start, end in source_spans(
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

    def apply_anchored(self, decisions: IdentityOutput) -> dict[str, object]:
        """Apply host-located shared-batch mentions through the same trusted validator."""
        output = validate_identity_output(self.context, decisions)
        self.result = self.identities.apply_prepared(
            self.principal.tenant_id, self.principal, self.source, self.command, output
        )
        created = [p.local_id for p in output.proposals if p.action == "create"]
        return {
            "status": "accepted",
            "local_to_object_ids": dict(zip(created, self.result.created_object_ids, strict=True)),
            "binding_ids": list(self.result.binding_ids),
            "unresolved_count": self.result.unresolved_count,
            "unanchored_mentions": [],
        }


def _unique_quote_for_mention(source: str, mention: str, start: int, end: int) -> str | None:
    """Suggest an exact, short locator; the model still chooses the intended occurrence."""
    choices = []
    for extra in (8, 16, 32, 64, 128):
        for left, right in ((extra, 0), (0, extra), (extra // 2, extra // 2)):
            quote = source[max(0, start - left) : min(len(source), end + right)]
            if (
                len(quote) <= 256
                and len(source_spans(source, quote)) == 1
                and len(source_spans(quote, mention)) == 1
            ):
                choices.append(quote)
    return min(choices, key=len) if choices else None
