"""Configured independent labels use native completed cases and exact current file custody."""

import base64
import json
from types import SimpleNamespace

import pytest

from fyralis.app.workflow_qualification import (
    WorkflowQualificationReader,
    WorkflowQualificationSource,
    workflow_method_digest,
)
from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.product.artifacts import ArtifactUpload
from fyralis.tools import canonical_json
from tests.execution.test_workflow_authoring_native import (
    execute_workflow_trial,
    repository_profiles,
)
from tests.execution.test_workflow_learning_native import prepare_promotion


def test_method_digest_preserves_rules_but_allows_fresh_case_source_identity():
    from tests.execution.test_workflow_authoring_native import repository_draft

    draft = repository_draft("company")
    value = draft.model_dump(mode="json", exclude={"digest"})
    value["draft_id"] = "fresh-case"
    value["context"]["sources"][0]["reference"] = "fresh-authorized-case-source"
    fresh = WorkflowDraft.model_validate_json(canonical_json(value))
    assert fresh.digest != draft.digest
    assert workflow_method_digest(fresh) == workflow_method_digest(draft)
    value["method"]["rules"][0]["description"] = "Different independent verification meaning"
    changed = WorkflowDraft.model_validate_json(canonical_json(value))
    assert workflow_method_digest(changed) != workflow_method_digest(draft)


def test_native_case_labels_correct_restore_and_superseded_source_fail_without_reexecution(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    _, host, principal, draft, original, _, _ = prepare_promotion(
        connection_factory, tmp_path, tenant, instant
    )
    value = draft.model_dump(mode="json", exclude={"digest"})
    value["draft_id"] = "independent-qualified-case"
    fresh = WorkflowDraft.model_validate_json(canonical_json(value))
    case = execute_workflow_trial(
        host,
        principal,
        fresh,
        profiles=repository_profiles(),
        values={"branch": "fyralis/qualification-case", "output": "independent-source-packet.json"},
        command_id="independent-qualification-case",
    )
    host.work = case.service
    current = SimpleNamespace(draft=draft, trial_work_id=original.frame.request.command_id)
    # The fixed source fixture contains one Python file, no diff, and no attached source refs.
    # Native checkout identity is an observed external value; expected check semantics are
    # independently authored here rather than copied from the produced packet.
    state = json.loads(case.frame.results[0].data_json)
    expected = {
        "state": state,
        "checks": {
            "state": state,
            "syntax_valid": True,
            "diff_valid": True,
            "checked_files": 1,
            "findings": [],
            "checks_run": ["python_ast", "json_decode", "git_diff_check"],
        },
        "diff": "",
        "source_refs": [],
    }
    labels = {
        "kind": "workflow_qualification",
        "method_digest": workflow_method_digest(draft),
        "cases": [
            {
                "work_id": case.frame.request.command_id,
                "expected_artifacts": [
                    {
                        "resource_id": "company-files",
                        "artifact_id": "independent-source-packet.json",
                        "format": "json",
                        "expected_json": canonical_json(expected),
                    }
                ],
            }
        ],
    }

    def upload_labels(revision, content):
        raw = canonical_json(content).encode()
        ref = host.upload(
            principal,
            ArtifactUpload(
                command_id="qualification-labels:" + str(revision),
                resource_id="company-files",
                artifact_id="independent-qualification-labels.json",
                media_type="application/json",
                data_base64=base64.b64encode(raw).decode(),
                expected_revision=revision,
            ),
            raw,
        )
        return WorkflowQualificationSource(
            evidence_id=ref.evidence_id, payload_digest=ref.payload_digest
        )

    source = upload_labels(None, labels)
    reader = WorkflowQualificationReader(host, (source,))
    result = reader(principal, current)
    assert result["valid"] is True and result["case_ids"] == [case.frame.request.command_id]
    assert source.evidence_id in result["source_refs"]
    with pytest.raises(ValueError, match="beyond the current trial"):
        reader(principal, SimpleNamespace(draft=fresh, trial_work_id=case.frame.request.command_id))
    wrong = json.loads(canonical_json(labels))
    wrong["cases"][0]["expected_artifacts"][0]["expected_json"] = '{"wrong":true}'
    replacement = upload_labels(1, wrong)
    with pytest.raises(ValueError, match="superseded"):
        reader(principal, current)
    with pytest.raises(ValueError, match="independent full labels"):
        WorkflowQualificationReader(host, (replacement,))(principal, current)
    restored = upload_labels(2, labels)
    corrected = WorkflowQualificationReader(host, (restored,))(principal, current)
    assert corrected["valid"] is True and corrected["case_ids"] == result["case_ids"]
    assert host.work.read_saved(principal, case.frame.request.command_id) == case.frame
    with pytest.raises(ValueError, match="not been installed"):
        WorkflowQualificationReader(host, ())(principal, current)
