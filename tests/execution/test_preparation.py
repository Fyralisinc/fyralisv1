import pytest

from fyralis.execution import WorkConflict, WorkPreparer, WorkTemplate
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import P


def test_current_template_submission_replay_fixed_checks_and_revocation(work_database):
    current = [
        WorkTemplate(
            frame(command_id="template", resource_ids=frozenset({"F-1"})).request, "execute"
        )
    ]
    preparer = WorkPreparer(lambda p: tuple(current) if p == P else ())
    svc, _, _ = service(work_database, [])
    svc.prepare, svc.authorize = preparer, preparer.authorize
    first = svc.prepare_intent(P, "prepared-once", "Read this finding", "Read finding", "execute")
    assert first.request.checks == current[0].request.checks
    assert first.request.instruction_digest
    # The host may compute a different absolute deadline on a later process. Recovery must
    # return the already accepted request rather than rebuilding its identity.
    calls = []
    svc.prepare = lambda *args: calls.append(args)
    assert (
        svc.prepare_intent(P, "prepared-once", "Read this finding", "Read finding", "execute")
        == first
    )
    assert not calls
    with pytest.raises(WorkConflict):
        svc.prepare_intent(P, "prepared-once", "Read another finding", "Read finding", "execute")
    assert not preparer.authorize(P, first.request.model_copy(update={"max_model_calls": 999}))
    current.clear()
    with pytest.raises(PermissionError):
        svc.prepare_intent(P, "prepared-once", "Read this finding", "Read finding", "execute")


def test_ambiguous_or_wrong_kind_scope_stays_a_proposal():
    template = WorkTemplate(frame(resource_ids=frozenset({"F-1"})).request, "execute")
    assert WorkPreparer(lambda p: (template, template))(P, "x", "do", "do", "execute") is None
    assert WorkPreparer(lambda p: (template,))(P, "x", "do", "do", "maintain_outcome") is None
