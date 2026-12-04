"""Signed preview, activation and review of staff-taught case subscriptions."""

import asyncio
from collections.abc import Callable, Mapping
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_serializer

from fyralis.app.staff_case_activation import ActivationReview, ActivationReviews, ReviewPending
from fyralis.app.staff_cases import (
    STAFF_PRESET_PREFIX,
    StaffCaseReplyReview,
    StaffCaseService,
    StaffCaseSubscription,
)
from fyralis.execution.operating_inputs import StaffPresetName
from fyralis.execution.preparation_contracts import CapabilityBindingRef
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import canonical_json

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
    def serialize_expiry(self, value):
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


def _preview_view(cases, principal, token: str, review: ActivationReview) -> StaffCasePreview:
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


def _issue_preview(cases, reviews, principal, request_id, authoring_id, instruction, planner):
    cases.authoring.operator(principal, "author")
    cases.authoring.operator(principal, "use")

    def propose():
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
    ):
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

    def preview(self, principal: PrincipalContext, request_id: str, preset: StaffPresetName):
        return _issue_preview(
            self.cases, self.reviews, principal, "ask:" + request_id, "installed:" + preset, preset,
            lambda: self.planner(principal, preset),
        )

    def read(self, principal: PrincipalContext, token: str):
        self.cases.authoring.operator(principal, "use")
        return _preview_view(self.cases, principal, token, self.reviews.read(principal, token))


async def staff_case_response(cases, reviews, planner, principal, scope, receive, send):
    from fyralis.product.ask import ProductAskHttpApp

    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if cases is None or reviews is None:
        await respond(send, 403, {"error": "case_subscriptions_unavailable"})
        return

    method = scope["method"]
    path = scope["path"].strip("/").split("/")[2:]
    try:
        if method == "GET" and not path:
            subscriptions = await asyncio.to_thread(cases.subscriptions, principal)
            result = {"subscription_ids": subscriptions}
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
            if path == ["preview"]:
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
                review = await asyncio.to_thread(reviews.read, principal, confirmation.token)
                spec = StaffCaseSubscription.model_validate_json(canonical_json(review.plan))
                binding = await asyncio.to_thread(
                    cases.subscribe,
                    principal,
                    confirmation.token,
                    spec,
                    expected_method=review.method,
                )
                result = {
                    "subscription_id": confirmation.token,
                    "method": binding.model_dump(mode="json"),
                }
            elif len(path) == 3 and path[-1] == "reply-review":
                review = StaffCaseReplyReview.model_validate_json(body)
                entry = await asyncio.to_thread(
                    cases.review_reply, principal, path[0], path[1], review
                )
                result = {"case": entry.model_dump(mode="json", exclude=_INTERNAL_CASE_FIELDS)}
            else:
                raise LookupError("Unknown case subscription operation.")
        else:
            await respond(send, 405, {"error": "method_not_allowed"})
            return
    except PermissionError as error:
        await respond(send, 403, {"error": "case_subscription_denied", "detail": str(error)[:500]})
        return
    except ReviewPending as error:
        await respond(send, 409, {"error": "case_subscription_changed", "detail": str(error)[:500]})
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
