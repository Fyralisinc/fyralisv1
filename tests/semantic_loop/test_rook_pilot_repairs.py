import pytest

from fyralis.evidence import signal_type_epistemic_ceiling
from fyralis.providers.codex_cli import _compact_repair_scope
from fyralis.semantic_loop import NoChangeCall, StateEntryEpistemicForm
from fyralis.semantic_loop.runtime import _pending_from_error, _repair_needed_for_issues
from fyralis.semantic_loop.types import SemanticToolName
from scripts.prepare_rook_demo import source_rows
from scripts.rook_demo_inputs import candidate
from tests.support.semantic_loop_trusted_admission import _bind_named_dimension_add


def test_complete_multi_call_diagnostics_survive_restart_and_transport():
    calls = tuple(NoChangeCall(reason="control") for _ in range(9))
    issues = [(i, "object_state_entry_basis_not_bound_to_target") for i in range(1, 10)]
    allowed = (SemanticToolName.NO_CHANGE, SemanticToolName.ABSTAIN)
    pending = _repair_needed_for_issues(calls, issues, allowed).pending
    rebuilt = _pending_from_error(calls, pending.error_code, allowed)
    assert rebuilt.scope == pending.scope
    detail = pending.scope.issues[0].code
    assert len(detail) > 160
    assert detail.endswith("call_9:object_state_entry_basis_not_bound_to_target")
    compact = _compact_repair_scope(pending.scope.model_dump(mode="json"))
    assert detail in str(compact)


@pytest.mark.parametrize("source", ["slack", "standup", "jira", "notion"])
def test_rook_adapter_type_passes_real_state_admission(
    source, tenant, evidence_ledger, object_registry
):
    row = next(row for row in source_rows() if row["source"] == source)
    signal_type = dict(candidate(row, tenant).attributes)["native_signal_type"]
    assert signal_type_epistemic_ceiling(signal_type).value == "attributed_report"
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="rook-" + source,
        dimension="release readiness",
        evidence_content="Atlas release readiness is blocked.",
        statement="Atlas release readiness is blocked.",
        signal_types=(signal_type,),
        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
    )
    assert effects[0].entry_mutations
