"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import EvidenceId
from fyralis.objects import Mention, ObjectKind
from fyralis.objects.discovery import (
    IdentityContext,
    IdentityProposal,
    IdentitySource,
    IdentitySupport,
)


def context(text="Launch Lantern."):
    return IdentityContext(trigger=IdentitySource(evidence_id=EvidenceId("ev"), text=text))


def proposal(**kw):
    fields = dict(
        mention=Mention(text="Lantern", start=7, end=14),
        action="create",
        local_id="new:1",
        name="Lantern",
        kind=ObjectKind.PROJECT,
        support=(IdentitySupport(evidence_id=EvidenceId("ev"), quote="Launch Lantern."),),
        reason="explicit introduction",
    )
    fields.update(kw)
    return IdentityProposal(**fields)
