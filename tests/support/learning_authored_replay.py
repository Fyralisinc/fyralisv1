"""Explicit migration of immutable saved authors into the current authored ABI.

The saved trace stays historical evidence. Only host bookkeeping is projected out;
all semantic content, ordering and controlled mistakes remain. This is qualification
support, not a runtime decoder or permission to rewrite original receipts.
"""

import copy
import hashlib
from typing import Any

from fyralis.providers import CodexCliProvider


class SavedMcpLearningProvider(CodexCliProvider):
    """Replay a captured interactive SDK conversation on the native MCP transport."""

    supports_learning_delivery_pages = False


def current_authored_arguments(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(arguments)
    if tool == "select_learning_questions":
        result = value.get("result")
        if isinstance(result, dict) and isinstance(result.get("seeds"), list):
            for seed in result["seeds"]:
                if isinstance(seed, dict):
                    seed.pop("ordinal", None)
    if tool in {"read_learning_capabilities", "lookup_learning_inquiries", "lookup_investigations"}:
        query = value.get("query", value)
        if "limit" in query:
            saved_limits = {8} if tool == "read_learning_capabilities" else {8, 20}
            if query["limit"] not in saved_limits:
                raise ValueError("Saved custom page sizes require explicit current host settings")
            query.pop("limit")
        if "offset" in query:
            if query["offset"] != 0:
                raise ValueError("Saved later pages must select the continuation actually issued")
            query.pop("offset")
    if tool in {"read_learning_source", "read_learning_history"}:
        for field in ("offset", "after_sequence"):
            if field in value:
                if value[field] != 0:
                    raise ValueError(
                        "Saved later pages must select the continuation actually issued"
                    )
                value.pop(field)
    if tool == "publish_learning_capabilities":
        value["publication"].pop("command_id", None)
        for change in value["publication"]["changes"]:
            if change["operation"] == "create":
                for field in ("capability_id", "expected_version"):
                    change.pop(field, None)
    if tool == "submit_learning_result":
        assessment = value["result"].get("assessment")
        if isinstance(assessment, dict) and assessment.get("claim_change") == "new":
            assessment.pop("claim_change")
        review = value["result"].get("capability_review")
        if review is not None and review.get("disposition") == "published":
            value["result"].pop("capability_review")
    return value


def expected_created_capabilities(
    trace: dict[str, Any], publication_id: str
) -> list[dict[str, Any]]:
    """Use the durable publication identity; preserve every other expected field."""
    publication = next(
        row["arguments"]["publication"]
        for row in trace["steps"]
        if row["tool"] == "publish_learning_capabilities" and row["original_status"] == "published"
    )
    expected = copy.deepcopy(trace["expected_capabilities"])
    for record, change in zip(expected, publication["changes"], strict=True):
        assert change["operation"] == "create", "This saved-fixture migration covers creation only"
        record["capability_id"] = (
            "capability:"
            + hashlib.sha256(f"{publication_id}:{change['key']}".encode()).hexdigest()[:40]
        )
    return expected
