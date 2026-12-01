"""Bounded pagination failure and explicit retry through the actual document runner."""

import pytest

from fyralis.connectors.document_runtime import (
    DocumentCheckpoint,
    DocumentConnectorRunner,
    DocumentPollPage,
    SyntheticDocumentConnector,
)
from fyralis.foundation import SourceInstanceId, TenantId
from tests.connectors.test_document_runtime import _occurrence


class Checkpoints:
    def __init__(self, *, cursor=None, full_resync=False):
        self.current = DocumentCheckpoint(
            tenant_id=TenantId("progress-tenant"),
            source_instance_id=SourceInstanceId("runtime-docs"),
            cursor=cursor,
            requires_full_resync=full_resync,
        )
        self.failures = []
        self.completions = []

    def get(self, tenant, source):
        assert (tenant, source) == (self.current.tenant_id, self.current.source_instance_id)
        return self.current

    def begin(self, *args, **kwargs):
        pass

    def fail(self, checkpoint, attempt, error):
        self.failures.append(error)

    def complete(self, checkpoint, attempt, page, **counts):
        self.completions.append(counts)
        self.current = checkpoint.model_copy(
            update={
                "cursor": page.next_cursor,
                "requires_full_resync": False,
            }
        )


class ReceiptWriter:
    """Only the canonical writer's exact-command replay contract is simulated."""

    def __init__(self):
        self.calls = []
        self.committed = {}

    def prior_document_sections(self, *args):
        return ()

    def append_document_revision(self, revision, command):
        self.calls.append(command)
        if command in self.committed:
            assert self.committed[command] == revision
        else:
            self.committed[command] = revision


def page(name, next_cursor, *, has_more=True):
    occurrence = _occurrence(TenantId("progress-tenant")).model_copy(
        update={
            "document_key": name,
        }
    )
    return DocumentPollPage(
        occurrences=(occurrence,),
        next_cursor=next_cursor,
        has_more=has_more,
    )


@pytest.mark.parametrize("cycle", [False, True], ids=["same-cursor", "earlier-cursor"])
def test_repeated_cursor_stops_before_page_effects_and_corrected_retry_completes(cycle):
    checkpoints, writer = Checkpoints(), ReceiptWriter()
    pages = {None: page("first", "next"), "next": page("second", "next")}
    if cycle:
        pages["next"] = page("second", "third")
        pages["third"] = page("third", "next")
    connector = SyntheticDocumentConnector(SourceInstanceId("runtime-docs"), pages)
    runner = DocumentConnectorRunner(connector, writer, checkpoints)
    with pytest.raises(ValueError, match="new continuation or a terminal page"):
        runner.sync_once(TenantId("progress-tenant"))
    assert checkpoints.current.cursor is None
    assert checkpoints.failures == ["ValueError"] and not checkpoints.completions
    assert len(writer.calls) == (2 if cycle else 1), "repeated page caused an effect"
    # Prior pages can already have committed receipts. Retry retains their exact
    # commands; correction does not pretend to roll back those previous effects.
    connector._pages["third" if cycle else "next"] = page(
        "third" if cycle else "second",
        "done",
        has_more=False,
    )
    result = runner.sync_once(TenantId("progress-tenant"))
    assert result.end_cursor == "done" and not result.gap_detected
    assert len(writer.committed) == (3 if cycle else 2)
    assert len(writer.calls) == (5 if cycle else 3)
    assert checkpoints.completions[0]["occurrence_count"] == (3 if cycle else 2)


def test_resumed_self_cursor_rejects_before_effects_but_terminal_cursor_can_repeat():
    checkpoints, writer = Checkpoints(cursor="saved"), ReceiptWriter()
    connector = SyntheticDocumentConnector(
        SourceInstanceId("runtime-docs"),
        {"saved": page("first", "saved")},
    )
    runner = DocumentConnectorRunner(connector, writer, checkpoints)
    with pytest.raises(ValueError, match="repeated a pagination cursor"):
        runner.sync_once(TenantId("progress-tenant"))
    assert not writer.calls and checkpoints.current.cursor == "saved"
    connector._pages["saved"] = DocumentPollPage(next_cursor="saved")
    result = runner.sync_once(TenantId("progress-tenant"))
    assert result.end_cursor == "saved" and checkpoints.completions


def test_full_resync_tracks_actual_restart_cursor_not_old_checkpoint():
    checkpoints, writer = Checkpoints(cursor="saved", full_resync=True), ReceiptWriter()
    connector = SyntheticDocumentConnector(
        SourceInstanceId("runtime-docs"),
        {
            None: page("first", "saved"),
            "saved": page("second", "saved", has_more=False),
        },
    )
    result = DocumentConnectorRunner(connector, writer, checkpoints).sync_once(
        TenantId("progress-tenant"),
    )
    assert result.full_resync and result.end_cursor == "saved"
    assert len(writer.committed) == 2 and not checkpoints.failures
    assert not checkpoints.current.requires_full_resync
