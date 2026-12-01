"""A bounded preview is data for correction, never an implicitly complete onboarding source."""

import json

from fyralis.connectors.operations.local_formats import (
    DOCX,
    DocumentData,
    DocumentSection,
    render_document,
)
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.support.modular_company_workflows import default_seed_abilities


def test_long_onboarding_waits_then_narrowed_source_completes_under_original_limits(
    connection_factory, tmp_path, tenant, instant
):
    ability = default_seed_abilities()[1]
    _, host, p, _, _, upload = installed_company(
        connection_factory, tmp_path, tenant, instant, abilities=(ability,)
    )
    long_text = "\n".join(
        f"Guidance {i:04d} 界 preserve the original source instructions." for i in range(300)
    )
    original = upload(
        "onboarding-source.docx",
        render_document(
            DocumentData(
                title="Long source",
                sections=(
                    DocumentSection(
                        paragraphs=(long_text, "Owner: unknown"),
                    ),
                ),
            ),
            DOCX,
        ),
        DOCX,
        1,
    )
    accepted = host.work.prepare_intent(
        p, "narrow-onboarding", ability.definition.name, ability.definition.outcome, "execute"
    )
    waiting = run_until_wait_or_terminal(host, p, accepted.request.command_id)
    assert waiting.status == "waiting" and waiting.wait.key == "narrow-onboarding-source"
    extracted = next(r for r in waiting.results if r.tool.tool_id == "document.extract")
    output = json.loads(extracted.data_json)
    assert output["processing_complete"] and not output["preview_complete"]
    assert json.loads(output["pages_json"]) == []
    assert not any(i.tool.tool_id == "document.render" for i in waiting.invocations)
    upload(
        "onboarding-source.docx",
        render_document(
            DocumentData(
                title="Narrowed complete source",
                sections=(
                    DocumentSection(
                        paragraphs=("Complete the security orientation. Owner: unknown",),
                    ),
                ),
            ),
            DOCX,
        ),
        DOCX,
        2,
    )
    host.work.control_intent(
        p,
        accepted.request.command_id,
        command_id="use-narrowed-source",
        kind="reply",
        message="Use the uploaded complete narrower source. Owner: Preparer",
    )
    done = run_until_wait_or_terminal(host, p, accepted.request.command_id)
    assert done.status == "completed", done.model_dump_json()
    assert done.request == accepted.request
    assert done.model_calls <= accepted.request.max_model_calls
    assert done.tool_calls <= accepted.request.max_tool_calls
    assert host.artifacts.read(p, original)
    assert any(r.command_id in done.invalidated_commands for r in waiting.results)
    verified = next(r for r in done.results if r.tool.tool_id == "fixture.onboarding.verify")
    assert json.loads(verified.data_json)["valid"]
