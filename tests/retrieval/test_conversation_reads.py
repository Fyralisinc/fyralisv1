"""A selected Slack conversation includes later answers, without widening item reads."""

import pytest

from fyralis.evidence import RevisionCapability
from fyralis.foundation import RunId
from fyralis.retrieval import SourceReadPage
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_thread_context import message


def test_conversation_includes_later_replies_and_preserves_exact_item(
    evidence_ledger, retrieval, tenant
):
    root = message(evidence_ledger, tenant, "10", "Which release direction was chosen?")
    message(evidence_ledger, tenant, "20", "A branch was requested.")
    message(evidence_ledger, tenant, "30", "The branch is ready.")
    message(evidence_ledger, tenant, "40", "Front-port the changes, then follow release review.")
    message(evidence_ledger, tenant, "25", "PRIVATE", private=True)
    message(evidence_ledger, tenant, "26", "OTHER THREAD", thread="9")
    message(evidence_ledger, tenant, "27", "OTHER CHANNEL", channel="other")
    message(evidence_ledger, tenant, "28", "OTHER SOURCE", source="other")
    viewer = principal(tenant)
    cutoff = retrieval.freeze_snapshot(tenant, viewer, RunId("complete-conversation"))
    message(evidence_ledger, tenant, "50", "FUTURE")
    item = retrieval.read_source_page(tenant, viewer, cutoff, root.candidate.source_locator)
    conversation = retrieval.read_source_page(
        tenant, viewer, cutoff, root.candidate.source_locator, scope="conversation"
    )
    assert item.total_records == 1 and "read_scope" not in item.model_dump(mode="json")
    assert conversation.total_records == 4 and conversation.next_offset is None
    assert [row.content for row in conversation.context.evidence] == [
        "Which release direction was chosen?",
        "A branch was requested.",
        "The branch is ready.",
        "Front-port the changes, then follow release review.",
    ]
    assert conversation.source_scope_id != item.source_scope_id
    assert conversation.model_dump(mode="json")["read_scope"] == "conversation"


def test_conversation_pages_aliases_revocation_and_successful_correction(
    evidence_ledger, retrieval, tenant, connection_factory
):
    records = [message(evidence_ledger, tenant, str(i), f"Update {i}.") for i in range(10, 24)]
    viewer = principal(tenant)
    cutoff = retrieval.freeze_snapshot(tenant, viewer, RunId("conversation-pages"))
    root = records[0].candidate.source_locator
    first = retrieval.read_source_page(tenant, viewer, cutoff, root, scope="conversation")
    assert first.next_offset == 6 and first.total_records == 14
    assert SourceReadPage.model_validate_json(first.model_dump_json()) == first
    # An item continuation cannot be used to skip undelivered conversation pages.
    item = retrieval.read_source_page(tenant, viewer, cutoff, root)
    with pytest.raises(ValueError, match="exact next_offset"):
        retrieval.read_source_page(
            tenant, viewer, cutoff, root, scope="conversation", offset=6, _issued_pages=(item,)
        )
    second = retrieval.read_source_page(
        tenant,
        viewer,
        cutoff,
        records[3].candidate.source_locator,
        scope="conversation",
        offset=6,
        _issued_pages=(first,),
    )
    assert second.source_scope_id == first.source_scope_id and second.next_offset == 12
    last = retrieval.read_source_page(
        tenant,
        viewer,
        cutoff,
        root,
        scope="conversation",
        offset=None,
        _issued_pages=(first, second),
    )
    pages = (first, second, last)
    assert last.next_offset is None
    assert [e for p in pages for e in p.evidence_ids] == [r.evidence_id for r in records]
    assert tuple(retrieval.reauthorize_source_pages(tenant, viewer, cutoff, pages)) == pages
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(records[-1].evidence_id)),
        )
    withdrawn = tuple(
        retrieval.reauthorize_source_pages(tenant, viewer, cutoff, pages, historical=True)
    )
    assert withdrawn != pages and withdrawn[-1].total_records == 13
    assert records[-1].evidence_id not in {e for p in withdrawn for e in p.evidence_ids}
    # The native reader returns the new authorized scope; it never leaks the omitted member.
    fresh = retrieval.read_source_page(tenant, viewer, cutoff, root, scope="conversation")
    assert fresh.total_records == 13
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(records[-1].evidence_id)),
        )
    assert tuple(retrieval.reauthorize_source_pages(tenant, viewer, cutoff, pages)) == pages


def test_conversation_scope_requires_native_membership(evidence_ledger, retrieval, tenant):
    record = commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="one",
        locator="jira://offline/ISSUE-1",
        content="A qualified release record.",
    )
    viewer = principal(tenant)
    cutoff = retrieval.freeze_snapshot(tenant, viewer, RunId("wrong-conversation-kind"))
    with pytest.raises(ValueError, match="native Slack"):
        retrieval.read_source_page(
            tenant, viewer, cutoff, record.candidate.source_locator, scope="conversation"
        )
    assert (
        retrieval.read_source_page(
            tenant, viewer, cutoff, record.candidate.source_locator
        ).total_records
        == 1
    )


def test_conversation_uses_frozen_latest_revision_without_private_fallback(
    evidence_ledger, retrieval, tenant
):
    def append(item, timestamp, text, revision="1", private=False):
        return commit_evidence(
            evidence_ledger,
            tenant,
            source="revisioned-slack",
            item=item,
            revision=revision,
            order=int(revision),
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            locator=f"slack://workspace/channel/{timestamp}",
            content=text,
            compartments=frozenset({"private"}) if private else frozenset(),
            attributes=(("slack_thread_timestamp", "10"),),
        )

    root = append("root", "10", "Which release direction?")
    old = append("answer", "20", "An earlier report.")
    viewer = principal(tenant)
    first = retrieval.freeze_snapshot(tenant, viewer, RunId("before-edit"))
    new = append("answer", "20", "The later correction.", "2")
    second = retrieval.freeze_snapshot(tenant, viewer, RunId("after-edit"))
    assert retrieval.read_source_page(
        tenant, viewer, first, root.candidate.source_locator, scope="conversation"
    ).evidence_ids == (root.evidence_id, old.evidence_id)
    assert retrieval.read_source_page(
        tenant, viewer, second, root.candidate.source_locator, scope="conversation"
    ).evidence_ids == (root.evidence_id, new.evidence_id)
    append("answer", "20", "PRIVATE NEWER REVISION", "3", private=True)
    third = retrieval.freeze_snapshot(tenant, viewer, RunId("after-private-edit"))
    assert retrieval.read_source_page(
        tenant, viewer, third, root.candidate.source_locator, scope="conversation"
    ).evidence_ids == (root.evidence_id,)


def test_conversation_rechecks_native_slack_deletion(connection_factory):
    from fyralis.app.authorization import AuthorizationCoordinator
    from fyralis.app.slack_authority import SlackAuthorizationProjector
    from fyralis.foundation import FrozenClock, PrincipalContext
    from fyralis.retrieval import PostgresRetrieval, RetrievalNotFound
    from tests.app.test_slack_authority_projection_postgres import (
        _deletion,
        _ready_for_authorization,
    )
    from tests.ingestion.test_slack_adapter import NOW, _authority, _envelope

    work, _ = _ready_for_authorization(connection_factory)
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870400000000)
    projector.observe(_envelope(), _authority())
    viewer = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="semantic-worker",
        compartments=frozenset({"engineering"}),
        policy_version=1,
    )
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    assert (
        authorization.evaluate(
            tenant_id=viewer.tenant_id,
            grounding_work_id=work,
            principal=viewer,
        ).decision
        == "READY_FOR_THINK"
    )
    retrieval = PostgresRetrieval(connection_factory, clock=FrozenClock(NOW))
    snapshot = retrieval.freeze_snapshot(viewer.tenant_id, viewer, RunId("governed-thread"))
    locator = _envelope().root.payload.source_locator
    page = retrieval.read_source_page(
        viewer.tenant_id,
        viewer,
        snapshot,
        locator,
        scope="conversation",
    )
    assert page.total_records == 1
    projector.observe(_deletion(), _authority())
    with pytest.raises(RetrievalNotFound):
        tuple(
            retrieval.reauthorize_source_pages(
                viewer.tenant_id,
                viewer,
                snapshot,
                (page,),
                historical=True,
            )
        )
    # An older arrival does not restore an item deleted under newer lifecycle authority.
    projector.observe(_envelope(), _authority())
    current = retrieval.freeze_snapshot(viewer.tenant_id, viewer, RunId("deleted-thread"))
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(viewer.tenant_id, viewer, current, locator, scope="conversation")
