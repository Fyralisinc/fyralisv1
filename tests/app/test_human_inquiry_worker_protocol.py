"""Native signed reply intake can open inline Search without changing other workers."""

from pathlib import Path
from types import SimpleNamespace

from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)


def test_signed_reply_worker_selects_native_inline_search(tmp_path):
    def no_provider(*args, **kwargs):
        raise AssertionError("Checking the worker's protocol must not contact a provider")

    app = SimpleNamespace(identities=object(), connect=no_provider)
    model = ProductAskCliProvider(CodexCliConfig(), runner=no_provider, tool_runner=no_provider)
    supplied = SharedIdentityBatchRunner(app, model, SemanticExecutionConfig())
    assert supplied.atomic_joint

    def request(protocol):
        return SimpleNamespace(
            protocol_version=protocol,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        )

    assert not model.supports_inline_search(request(supplied.config.protocol_version))
    worker = HumanInquiryWorker(
        SimpleNamespace(_connect=no_provider),
        supplied,
        authorized=True,
        dispatch_gate=HumanInquiryDispatchGate(
            tmp_path / "unused-proof.json",
            Path(__file__).resolve().parents[2],
        ),
    )
    assert worker.runner.config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert worker.runner.config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    assert model.supports_inline_search(request(worker.runner.config.protocol_version))
    assert not model.supports_inline_search(request(supplied.config.protocol_version))
