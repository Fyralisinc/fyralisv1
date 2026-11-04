"""Shared scenario builders; contains no test cases."""

from fyralis.objects import (
    IdentityOutput,
    IdentityProposal,
    IdentitySupport,
    Mention,
    ObjectKind,
)


class NewProject:
    model_version = "test-new-v1"
    calls = 0

    def identify(self, context):
        self.calls += 1
        name = "Lantern"
        text = context.trigger.text
        start = text.index(name)
        return IdentityOutput(
            proposals=(
                IdentityProposal(
                    mention=Mention(text=name, start=start, end=start + len(name)),
                    action="create",
                    local_id="new:1",
                    name=name,
                    kind=ObjectKind.PROJECT,
                    support=(IdentitySupport(evidence_id=context.trigger.evidence_id, quote=text),),
                    reason="explicit new project",
                ),
            )
        )
