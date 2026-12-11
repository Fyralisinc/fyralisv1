"""Signed preview, activation and review of staff-taught case subscriptions."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast
from urllib.parse import parse_qs

from pydantic import AwareDatetime, BaseModel, Field, field_serializer

from fyralis.app import (
    STAFF_PRESET_PREFIX,
    ActivationReview,
    ActivationReviews,
    CollectionsPromiseReview,
    MonitorConflict,
    MonitorControl,
    ReviewPending,
    StaffCase,
    StaffCaseReplyReview,
    StaffCaseService,
    StaffCaseSubscription,
    control_monitor,
    monitor_view,
)
from fyralis.execution import CapabilityBindingRef, StaffPresetName
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ToolRejected, canonical_json

if TYPE_CHECKING:
    from fyralis.app import StaffQuestionView
    from fyralis.product.gateway_application import ASGIReceive, ASGISend
    from fyralis.product.workflow_workspace import WorkflowWorkspace

Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
_INTERNAL_CASE_FIELDS = {"pending", "needs_run"}
_PRESET_ALIASES: dict[str, StaffPresetName] = {
    "collections": "collections",
    "dealer collections": "collections",
    "collections follow-up": "collections",
    "orders": "orders",
    "dealer orders": "orders",
    "order follow-up": "orders",
    "lost sales": "lost_sales",
    "dealer lost sales": "lost_sales",
    "lost sales follow-up": "lost_sales",
    "dispatch": "dispatch",
    "dispatch follow-up": "dispatch",
    "dispatch reconciliation": "dispatch",
    "management": "management",
    "management brief": "management",
    "management follow-up": "management",
    "daily reconciliation": "daily",
    "daily stock reconciliation": "daily",
    "daily finished-stock reconciliation": "daily",
}


class PreviewRequest(Contract):
    request_id: Key
    authoring_id: Key
    instruction: Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S")]


class ConfirmationRequest(Contract):
    token: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class StaffCasePreview(ConfirmationRequest):
    plan: StaffCaseSubscription
    method: CapabilityBindingRef
    expires_at: AwareDatetime
    title: str | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_serializer("expires_at")
    def serialize_expiry(self, value: datetime) -> str:
        return value.isoformat()


class StaffPresetReviewReference(ConfirmationRequest):
    semantic_calls: Literal[0, 1] = 0


def requested_staff_preset(text: str) -> StaffPresetName | None:
    command = " ".join(text.casefold().strip().rstrip(".!").split()).removeprefix("please ")
    if not command.startswith("start "):
        return None
    return _PRESET_ALIASES.get(
        command.removeprefix("start ").removeprefix("the ").removesuffix(" workflow")
    )


def _preview_view(
    cases: StaffCaseService, principal: PrincipalContext, token: str, review: ActivationReview
) -> StaffCasePreview:
    spec = StaffCaseSubscription.model_validate_json(canonical_json(review.plan))
    current = cases.preview(principal, spec)
    if current != review.method:
        raise ReviewPending("The published method changed. Request a new preview.")
    title = (
        cases.presets.title(spec.authoring_id)
        if spec.authoring_id.startswith(STAFF_PRESET_PREFIX) and cases.presets is not None
        else None
    )
    return StaffCasePreview(
        token=token, plan=spec, method=current, expires_at=review.expires_at, title=title
    )


def _issue_preview(
    cases: StaffCaseService,
    reviews: ActivationReviews,
    principal: PrincipalContext,
    request_id: str,
    authoring_id: str,
    instruction: str,
    planner: Callable[[], StaffCaseSubscription],
) -> StaffCasePreview:
    cases.authoring.operator(principal, "author")
    cases.authoring.operator(principal, "use")

    def propose() -> tuple[CapabilityBindingRef, dict[str, Any]]:
        spec = planner()
        return cases.preview(principal, spec), spec.model_dump(mode="json")

    token, review = reviews.preview(principal, request_id, authoring_id, instruction, propose)
    return _preview_view(cases, principal, token, review)


class StaffPresetActivation:
    def __init__(
        self,
        cases: StaffCaseService,
        reviews: ActivationReviews,
        planner: Callable[[PrincipalContext, StaffPresetName], StaffCaseSubscription],
        installed: Mapping[str, str],
    ) -> None:
        self.cases = cases
        self.reviews = reviews
        self.planner = planner
        self.installed = dict(installed)

    def choices(self, principal: PrincipalContext) -> dict[str, str]:
        if self.cases.host.saved_reads_only:
            return {}
        try:
            self.cases.authoring.operator(principal, "author")
            self.cases.authoring.operator(principal, "use")
        except PermissionError:
            return {}
        return self.installed.copy()

    def preview(
        self, principal: PrincipalContext, request_id: str, preset: StaffPresetName
    ) -> StaffCasePreview:
        return _issue_preview(
            self.cases,
            self.reviews,
            principal,
            "ask:" + request_id,
            "installed:" + preset,
            preset,
            lambda: self.planner(principal, preset),
        )

    def read(self, principal: PrincipalContext, token: str) -> StaffCasePreview:
        self.cases.authoring.operator(principal, "use")
        return _preview_view(self.cases, principal, token, self.reviews.read(principal, token))


def _workspace_query(scope: Mapping[str, Any], allowed: set[str]) -> dict[str, str]:
    fields = parse_qs(
        scope.get("query_string", b"").decode("utf-8"),
        keep_blank_values=True,
        max_num_fields=4,
    )
    if fields.keys() - allowed or any(
        len(values) != 1 or not values[0].strip() or len(values[0]) > 200
        for values in fields.values()
    ):
        raise ValueError("Use one bounded value for each workspace filter.")
    return {field: values[0] for field, values in fields.items()}


def _workspace_read(
    workspace: WorkflowWorkspace,
    principal: PrincipalContext,
    path: list[str],
    scope: Mapping[str, Any],
) -> dict[str, Any]:
    if path == ["workspace"]:
        return workspace.index(principal).model_dump(mode="json")
    result: BaseModel
    kind = path[1]
    if len(path) == 2:
        filters = _workspace_query(scope, {"subscription_id", "case_id", "offset"})
        return workspace.detail(
            principal,
            kind,
            subscription_id=filters.get("subscription_id"),
            case_id=filters.get("case_id"),
            offset=int(filters.get("offset", "0")),
        ).model_dump(mode="json")
    if len(path) == 3 and path[2] == "setup":
        return workspace.setup(principal, kind).model_dump(mode="json")
    case_source = len(path) == 6 and path[2] == "cases" and path[4] == "evidence"
    coverage_source = len(path) == 5 and path[2:4] == ["coverage", "evidence"]
    if case_source or coverage_source:
        filters = _workspace_query(scope, {"subscription_id", "snapshot_id"})
        if set(filters) != {"subscription_id", "snapshot_id"}:
            raise ValueError("Open the exact workflow subscription and snapshot first.")
        result = workspace.case_evidence(
            principal,
            kind,
            filters["subscription_id"],
            filters["snapshot_id"],
            path[3] if case_source else None,
            path[-1],
        )
        return result.model_dump(mode="json")
    evidence = len(path) == 9 and path[6:8] == ["understanding", "evidence"]
    record_detail = len(path) == 7 and path[-1] in {"original", "understanding"}
    if (
        (len(path) == 5 or record_detail or evidence)
        and path[2] == "metrics"
        and path[4] == "records"
    ):
        allowed = {"subscription_id", "snapshot_id"}
        filters = _workspace_query(scope, allowed | ({"offset"} if len(path) == 5 else set()))
        if not allowed <= filters.keys():
            raise ValueError("Open the exact workflow subscription and metric snapshot first.")
        result = workspace.metric(
            principal,
            kind,
            filters["subscription_id"],
            filters["snapshot_id"],
            path[3],
            offset=int(filters.get("offset", "0")),
            record_id=path[5] if len(path) >= 7 else None,
            operation="evidence" if evidence else path[6] if len(path) == 7 else None,
            evidence_id=path[8] if evidence else None,
        )
        return result.model_dump(mode="json")
    raise LookupError("Unknown workflow workspace operation.")


async def staff_case_response(
    cases: StaffCaseService | None,
    reviews: ActivationReviews | None,
    planner: Callable[[PrincipalContext, str, str], StaffCaseSubscription] | None,
    principal: PrincipalContext | None,
    scope: Mapping[str, Any],
    receive: ASGIReceive,
    send: ASGISend,
    *,
    workspace: WorkflowWorkspace | None = None,
) -> None:
    from fyralis.product.ask import ProductAskHttpApp

    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    method = scope["method"]
    path = scope["path"].strip("/").split("/")[2:]
    workspace_read = method == "GET" and path[:1] == ["workspace"] and path[1:2] != ["monitor"]
    workspace_setup = method == "GET" and len(path) == 2 and path[0] == "setup"
    if path[:1] in (["workspace"], ["setup"]) and workspace is None:
        await respond(send, 404, {"error": "workspace_unavailable"})
        return
    if (cases is None or reviews is None) and not (workspace_read or workspace_setup):
        await respond(send, 403, {"error": "case_subscriptions_unavailable"})
        return

    cases = cast(StaffCaseService, cases)
    reviews = cast(ActivationReviews, reviews)
    workspace = cast("WorkflowWorkspace", workspace)
    entries: tuple[StaffCase, ...] | tuple[StaffQuestionView, ...]
    try:
        if workspace_read:
            result = await asyncio.to_thread(_workspace_read, workspace, principal, path, scope)
        elif workspace_setup:
            setup = await asyncio.to_thread(workspace.setup, principal, path[1])
            result = setup.model_dump(mode="json")
        elif method == "GET" and not path:
            subscriptions = await asyncio.to_thread(cases.subscriptions, principal)
            result = {"subscription_ids": subscriptions}
        elif method == "GET" and len(path) == 3 and path[:2] == ["workspace", "monitor"]:
            monitor = await asyncio.to_thread(monitor_view, cases, principal, path[2])
            result = monitor.model_dump(mode="json")
        elif method == "GET" and len(path) == 1:
            entries = await asyncio.to_thread(cases.cases, principal, path[0])
            result = {
                "cases": [
                    entry.model_dump(mode="json", exclude=_INTERNAL_CASE_FIELDS)
                    for entry in entries
                ]
            }
        elif method == "GET" and len(path) == 3 and path[-1] == "questions":
            entries = await asyncio.to_thread(cases.questions, principal, path[0], path[1])
            result = {"questions": [entry.model_dump(mode="json") for entry in entries]}
        elif method == "POST":
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await respond(send, 413, {"error": "request_too_large"})
                return
            if len(path) == 3 and path[0] == "setup" and path[2] == "review":
                from fyralis.product.staff_preset_setup import review_preset_setup

                preview = await asyncio.to_thread(
                    review_preset_setup, cases, reviews, principal, path[1], body
                )
                result = preview.model_dump(mode="json")
            elif path == ["preview"]:
                if planner is None:
                    raise PermissionError("This operator cannot draft a case subscription.")
                request = PreviewRequest.model_validate_json(body)
                preview = await asyncio.to_thread(
                    _issue_preview,
                    cases,
                    reviews,
                    principal,
                    request.request_id,
                    request.authoring_id,
                    request.instruction,
                    lambda: planner(principal, request.authoring_id, request.instruction),
                )
                result = preview.model_dump(mode="json")
            elif path == ["confirm"]:
                confirmation = ConfirmationRequest.model_validate_json(body)
                subscription_id, binding = await asyncio.to_thread(
                    reviews.confirm,
                    principal,
                    confirmation.token,
                    cases,
                )
                result = {
                    "subscription_id": subscription_id,
                    "method": binding.model_dump(mode="json"),
                }
            elif len(path) == 3 and path[-1] == "reply-review":
                review = StaffCaseReplyReview.model_validate_json(body)
                entry = await asyncio.to_thread(
                    cases.review_reply, principal, path[0], path[1], review
                )
                result = {"case": entry.model_dump(mode="json", exclude=_INTERNAL_CASE_FIELDS)}
            elif len(path) == 3 and path[-1] == "promise-review":
                promise_review = CollectionsPromiseReview.model_validate_json(body)
                entry = await asyncio.to_thread(
                    cases.review_collection_promise, principal, path[0], path[1], promise_review
                )
                result = {"case": entry.model_dump(mode="json", exclude=_INTERNAL_CASE_FIELDS)}
            elif len(path) == 3 and path[:2] == ["workspace", "monitor"]:
                command = MonitorControl.model_validate_json(body)
                monitor = await asyncio.to_thread(
                    control_monitor, cases, principal, path[2], command
                )
                result = monitor.model_dump(mode="json")
            else:
                raise LookupError("Unknown case subscription operation.")
        else:
            await respond(send, 405, {"error": "method_not_allowed"})
            return
    except PermissionError as error:
        await respond(send, 403, {"error": "case_subscription_denied", "detail": str(error)[:500]})
        return
    except ToolRejected:
        await respond(send, 403, {"error": "case_subscription_denied"})
        return
    except ReviewPending as error:
        await respond(send, 409, {"error": "case_subscription_changed", "detail": str(error)[:500]})
        return
    except MonitorConflict as error:
        await respond(send, 409, {"error": "case_monitor_changed", "detail": str(error)[:500]})
        return
    except LookupError:
        await respond(send, 404, {"error": "case_subscription_unavailable"})
        return
    except ValueError as error:
        await respond(
            send, 422, {"error": "case_subscription_needs_correction", "detail": str(error)[:500]}
        )
        return
    await respond(send, 200, result)
