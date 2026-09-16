"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import RevisionCapability
from fyralis.objects import (
    IdentityMention,
    IdentityModelOutput,
    IdentityModelProposal,
    IdentitySupport,
    ObjectKind,
    anchor_identity_output,
)
from tests.evidence.conftest import source_descriptor


def output(context, mention, *, target=None, name=None, kind=ObjectKind.DOCUMENT, support=()):
    fields = (
        dict(action="match", targets=(str(target),))
        if target
        else dict(
            action="create",
            local_id="new",
            name=name or mention,
            kind=kind,
        )
    )
    return anchor_identity_output(
        context,
        IdentityModelOutput(
            proposals=(
                IdentityModelProposal(
                    mention=IdentityMention(text=mention, quote=context.trigger.text),
                    reason="Scripted interpretation for integration; not model quality proof.",
                    support=(
                        IdentitySupport(
                            evidence_id=context.trigger.evidence_id, quote=context.trigger.text
                        ),
                        *support,
                    ),
                    **fields,
                ),
            )
        ),
    )


def setup_source(ledger, tenant):
    ledger.register_source(
        source_descriptor(
            tenant,
            "source",
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
