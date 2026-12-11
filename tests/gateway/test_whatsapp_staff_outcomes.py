"""Live notifier construction uses the installed channel's native owners."""

from types import SimpleNamespace

import pytest

from fyralis.app.gateway_runtime import bind_whatsapp_application
from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker
from tests.tools.test_dispatch import NOW, P


@pytest.mark.parametrize("with_presets", [True, False])
def test_live_application_binding_retains_native_staff_outcome_owner(with_presets):
    work, cases = object(), object()
    native_actions = SimpleNamespace(
        work=work, presets=SimpleNamespace(cases=cases) if with_presets else None
    )
    native = SimpleNamespace(work=work, questions=object(), answering=object())
    binding = bind_whatsapp_application(
        native,
        P,
        installation_id="live-staff-outcomes",
        installation_generation=2,
        workspace_actions=native_actions,
        sender_reference="self-chat-pairing",
    )
    worker = SimpleNamespace(
        application=binding,
        workspace_actions=binding.workspace_actions,
        store=object(),
        publisher=object(),
        principal=P,
        clock=lambda: NOW,
        trusted_sender_identity_digest=None,
        delivery=binding,
    )
    notifier = WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker)
    assert notifier is not None
    assert notifier.work is work
    assert notifier.staff_cases is (cases if with_presets else None)
    assert notifier.delivery is binding
