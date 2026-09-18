"""Read-only Goal Index and Focus projections for the product boundary."""

import asyncio
import base64
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal, Protocol
from urllib.parse import parse_qs
from uuid import uuid4

from pydantic import SecretStr

from fyralis.app import (
    AuthorityBindingHttpApp,
    DecisionHttpApp,
    DelegationHttpApp,
    GoalApiHttpApp,
    GoalGapDenied,
    GoalGapRead,
    GoalGraphHttpApp,
    GoalGraphService,
    GoalHostPolicy,
    RuntimeApplication,
    ScenarioHttpApp,
)
from fyralis.foundation import Contract, ObjectId, PrincipalContext, RunId
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.session import ProductBrowserSessionApp
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    GoalGraphSnapshot,
    GoalStoreConflict,
    GoalVersion,
    PostgresGoalStore,
)


class ProductGoalSummary(Contract):
    goal_id: str
    version_id: str
    owner_object_id: ObjectId
    desired_state: str
    standing: str
    status: str
    close_reason: str | None = None
    grounded_object_ids: tuple[ObjectId, ...]
    updated_at: str
    presentation_condition: Literal["inferred", "achieved", "unknown"]


class ProductGoalAttention(Contract):
    goal_id: str
    reason: Literal["unassessed", "stale", "unavailable"]


class ProductGoalIndex(Contract):
    snapshot: RetrievalSnapshot
    publication_sequence: int
    goals: tuple[ProductGoalSummary, ...]
    next_cursor: str | None = None


class ProductGoalFocus(Contract):
    snapshot: RetrievalSnapshot
    goal: ProductGoalSummary
    gap: GoalGapRead
    history: tuple[ProductGoalSummary, ...]
    graph: GoalGraphSnapshot


class ProductGoalReviewItem(Contract):
    goal: ProductGoalSummary
    gap: GoalGapRead


class ProductGoalReviewQueue(Contract):
    snapshot: RetrievalSnapshot
    publication_sequence: int
    items: tuple[ProductGoalReviewItem, ...]
    next_cursor: str | None = None


class ProductCompanyProjection(Contract):
    """Current Goal and review surfaces; semantic Attention is intentionally separate."""

    company_name: str
    goal_index: ProductGoalIndex
    review_queue: ProductGoalReviewQueue
    graph: GoalGraphSnapshot
    attention: tuple[ProductGoalAttention, ...]


GoalReadAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class _GoalGaps(Protocol):
    def get(self, principal: PrincipalContext, goal_id: str) -> Any: ...


class ProductGoalService:
    """Product reads keep authorization and snapshot selection in the application boundary."""

    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        gaps: _GoalGaps,
        graph: GoalGraphService,
        authorizer: GoalReadAuthorizer,
    ) -> None:
        self._retrieval, self._goals, self._gaps, self._graph, self._authorizer = (
            retrieval,
            goals,
            gaps,
            graph,
            authorizer,
        )

    def index(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        cursor: str | None = None,
        limit: int = 20,
    ) -> ProductGoalIndex:
        if not owner_object_ids:
            raise GoalGapDenied("Product Goal reading is not configured")
        snapshot, publication_sequence, after_goal_id = self._index_cursor(principal, cursor)
        page = self._goals.load_page(
            principal.tenant_id,
            principal,
            snapshot,
            owner_object_ids=tuple(sorted(owner_object_ids, key=str)),
            publication_sequence=publication_sequence,
            after_goal_id=after_goal_id,
            limit=limit,
        )
        visible = tuple(goal for goal in page.snapshot.goals if self._authorizer(principal, goal))
        return ProductGoalIndex(
            snapshot=snapshot,
            publication_sequence=page.snapshot.publication_sequence,
            goals=tuple(self._summary(goal) for goal in visible),
            next_cursor=(
                None
                if page.next_goal_id is None
                else self._encode_cursor(
                    snapshot, page.snapshot.publication_sequence, page.next_goal_id
                )
            ),
        )

    def focus(self, principal: PrincipalContext, goal_id: str) -> ProductGoalFocus:
        # Retry once if a concurrent revision lands between the Gap and history reads.
        for _ in range(2):
            current = self._gaps.get(principal, goal_id)
            if not self._authorizer(principal, current.goal):
                raise GoalGapDenied("Product Goal is absent or inaccessible")
            context = self._bootstrap(principal)
            selected = self._goals.load(
                principal.tenant_id, principal, context, goal_ids=(goal_id,)
            )
            if len(selected.goals) != 1 or selected.goals[0].version_id != current.goal.version_id:
                continue
            history = self._goals.history(
                principal.tenant_id,
                principal,
                context,
                goal_id=goal_id,
                publication_sequence=selected.publication_sequence,
            )
            return ProductGoalFocus(
                snapshot=context,
                goal=self._summary(current.goal),
                gap=current.current_gap,
                history=tuple(self._summary(item) for item in history),
                graph=self._graph.read(principal, goal_id),
            )
        raise GoalStoreConflict("Goal changed while constructing its product Focus")

    def review_queue(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        cursor: str | None = None,
        limit: int = 20,
    ) -> ProductGoalReviewQueue:
        index = self.index(
            principal,
            owner_object_ids=owner_object_ids,
            cursor=cursor,
            limit=limit,
        )
        return ProductGoalReviewQueue(
            snapshot=index.snapshot,
            publication_sequence=index.publication_sequence,
            items=self._review_items(principal, index),
            next_cursor=index.next_cursor,
        )

    def company_projection(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        company_name: str = "Company",
        cursor: str | None = None,
        limit: int = 20,
    ) -> ProductCompanyProjection:
        index = self.index(
            principal,
            owner_object_ids=owner_object_ids,
            cursor=cursor,
            limit=limit,
        )
        review_items = self._review_items(principal, index)
        attention: list[ProductGoalAttention] = []
        for item in review_items:
            freshness = item.gap.freshness
            if freshness == "unassessed":
                reason: Literal["unassessed", "stale", "unavailable"] = "unassessed"
            elif freshness == "stale":
                reason = "stale"
            elif freshness == "unavailable":
                reason = "unavailable"
            else:
                continue
            attention.append(ProductGoalAttention(goal_id=item.goal.goal_id, reason=reason))
        return ProductCompanyProjection(
            company_name=company_name,
            goal_index=index,
            review_queue=ProductGoalReviewQueue(
                snapshot=index.snapshot,
                publication_sequence=index.publication_sequence,
                items=review_items,
                next_cursor=index.next_cursor,
            ),
            graph=self._graph.read_many(principal, tuple(goal.goal_id for goal in index.goals)),
            attention=tuple(attention),
        )

    def _review_items(
        self, principal: PrincipalContext, index: ProductGoalIndex
    ) -> tuple[ProductGoalReviewItem, ...]:
        items: list[ProductGoalReviewItem] = []
        for summary in index.goals:
            if summary.status != "active":
                continue
            current = self._gaps.get(principal, summary.goal_id)
            if current.goal.status == "active" and current.current_gap.freshness in {
                "unassessed",
                "stale",
                "unavailable",
            }:
                items.append(
                    ProductGoalReviewItem(
                        goal=self._summary(current.goal),
                        gap=current.current_gap,
                    )
                )
        return tuple(items)

    def _index_cursor(
        self, principal: PrincipalContext, cursor: str | None
    ) -> tuple[RetrievalSnapshot, int | None, str | None]:
        if cursor is None:
            return self._bootstrap(principal), None, None
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            snapshot = RetrievalSnapshot.model_validate(payload["snapshot"])
            publication = int(payload["publication_sequence"])
            after = str(payload["after_goal_id"])
        except (KeyError, TypeError, ValueError, UnicodeError, json.JSONDecodeError) as error:
            raise ValueError("Invalid product Goal cursor") from error
        # Bootstrap validates principal, tenant, access policy, and frozen cutoffs.
        return self._bootstrap(principal, snapshot), publication, after

    def _bootstrap(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot | None = None
    ) -> RetrievalSnapshot:
        return self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("product-goals:" + uuid4().hex),
                question="Read authorized product Goal projections.",
                snapshot=snapshot,
            ),
        ).snapshot

    @staticmethod
    def _encode_cursor(
        snapshot: RetrievalSnapshot, publication_sequence: int, after_goal_id: str
    ) -> str:
        payload = json.dumps(
            {
                "snapshot": snapshot.model_dump(mode="json"),
                "publication_sequence": publication_sequence,
                "after_goal_id": after_goal_id,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")

    @staticmethod
    def _summary(goal: GoalVersion) -> ProductGoalSummary:
        return ProductGoalSummary(
            goal_id=goal.goal_id,
            version_id=goal.version_id,
            owner_object_id=goal.owner_object_id,
            desired_state=goal.desired_state,
            standing=goal.standing,
            status=goal.status,
            close_reason=goal.close_reason,
            grounded_object_ids=goal.grounded_object_ids,
            updated_at=goal.created_at.isoformat(),
            presentation_condition=(
                "inferred"
                if goal.standing == "inferred"
                else "achieved"
                if goal.status == "closed" and goal.close_reason == "achieved"
                else "unknown"
            ),
        )


class ProductGoalHttpApp:
    """Mount GET /goals and GET /goals/{id}/focus without changing Goal commands."""

    def __init__(
        self,
        service: ProductGoalService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        owner_object_ids: frozenset[ObjectId],
        company_name: str = "Company",
    ) -> None:
        self._service, self._authenticate, self._owners = service, authenticate, owner_object_ids
        self._company_name = company_name

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            raise ValueError("Product Goal adapter accepts HTTP only")
        path = str(scope.get("path", ""))
        goal_id: str | None = None
        route: str | None
        if path == "/goals":
            route = "index"
        elif path in {"/company/home", "/company/projection"}:
            route = "company_projection"
        elif path == "/company/review-queue":
            route = "review_queue"
        elif path.startswith("/goals/") and path.endswith("/focus"):
            goal_id = path.removeprefix("/goals/").removesuffix("/focus")
            route = "focus" if bool(goal_id) and "/" not in goal_id else None
        else:
            route = None
        if route is None:
            await self._send(send, 404, {"error": "not_found"})
            return
        if scope.get("method") != "GET":
            await self._send(send, 405, {"error": "method_not_allowed"}, allow="GET")
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
        except Exception:
            await self._send(send, 500, {"error": "authentication_unavailable"})
            return
        if principal is None:
            await self._send(send, 401, {"error": "authentication_required"})
            return
        try:
            query = parse_qs(scope.get("query_string", b"").decode("utf-8"), strict_parsing=True)
            allowed = (
                {"cursor", "limit"}
                if route in {"index", "review_queue", "company_projection"}
                else set()
            )
            if set(query) - allowed or any(len(v) != 1 for v in query.values()):
                raise ValueError("Unsupported query parameters")
            result: (
                ProductCompanyProjection
                | ProductGoalIndex
                | ProductGoalFocus
                | ProductGoalReviewQueue
            )
            if route == "index":
                result = await asyncio.to_thread(
                    self._service.index,
                    principal,
                    owner_object_ids=self._owners,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            elif route == "review_queue":
                result = await asyncio.to_thread(
                    self._service.review_queue,
                    principal,
                    owner_object_ids=self._owners,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            elif route == "company_projection":
                result = await asyncio.to_thread(
                    self._service.company_projection,
                    principal,
                    owner_object_ids=self._owners,
                    company_name=self._company_name,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            else:
                assert goal_id is not None
                result = await asyncio.to_thread(self._service.focus, principal, goal_id)
            await self._send(send, 200, result.model_dump(mode="json"))
        except GoalGapDenied:
            await self._send(send, 403, {"error": "goal_read_denied"})
        except (GoalStoreConflict, ValueError, UnicodeError):
            await self._send(send, 400, {"error": "invalid_goal_read"})
        except Exception:
            await self._send(send, 500, {"error": "goal_read_unavailable"})

    @staticmethod
    async def _send(
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        payload: dict[str, Any],
        *,
        allow: str | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if allow is not None:
            headers.append((b"allow", allow.encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class ProductGoalApiHttpApp:
    """Product host that adds read projections without making the core host depend on product."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        bearer_secret: SecretStr,
        policy: GoalHostPolicy,
    ) -> None:
        self._legacy = GoalApiHttpApp(runtime, bearer_secret=bearer_secret, policy=policy)
        self._product = ProductGoalHttpApp(
            ProductGoalService(
                retrieval=runtime.retrieval,
                goals=runtime.goals,
                gaps=runtime.goal_gaps,
                graph=runtime.goal_graphs,
                authorizer=policy.product_goal_authorizer,
            ),
            authenticate=self._legacy.authenticate,
            owner_object_ids=policy.product_goal_owner_object_ids,
            company_name=policy.company_name,
        )
        self._graph = GoalGraphHttpApp(
            runtime.goal_graphs,
            authenticate=self._legacy.authenticate,
        )
        self._authority = AuthorityBindingHttpApp(
            runtime.authority_binding_service,
            authenticate=self._legacy.authenticate,
        )
        self._decisions = DecisionHttpApp(
            runtime.decision_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        self._delegations = DelegationHttpApp(
            runtime.delegation_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        self._scenarios = ScenarioHttpApp(
            runtime.scenario_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        self._ask = ProductAskHttpApp(
            runtime.answering,
            authenticate=self._legacy.authenticate,
        )

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        path = str(scope.get("path", ""))
        if scope["type"] == "http" and path == "/ask":
            await self._ask(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/delegations" or path.startswith("/delegations/")):
            await self._delegations(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/scenarios" or path.startswith("/scenarios/")):
            await self._scenarios(scope, receive, send)
            return
        if scope["type"] == "http" and (
            path == "/waiting-on-you"
            or path.startswith("/decisions/")
            or ("/decisions/" in path and path.startswith("/goals/"))
        ):
            await self._decisions(scope, receive, send)
            return
        if scope["type"] == "http" and (
            (path == "/goals" and scope.get("method") == "GET")
            or (path == "/company/home" and scope.get("method") == "GET")
            or (path == "/company/projection" and scope.get("method") == "GET")
            or (path == "/company/review-queue" and scope.get("method") == "GET")
            or (path.startswith("/goals/") and path.endswith("/focus"))
        ):
            await self._product(scope, receive, send)
            return
        if scope["type"] == "http" and scope.get("method") == "PUT":
            path_parts = str(scope.get("path", "")).split("/")
            if len(path_parts) == 5 and path_parts[3] in {"relations", "routes"}:
                await self._graph(scope, receive, send)
                return
            if len(path_parts) == 5 and path_parts[3] == "authority":
                await self._authority(scope, receive, send)
                return
        await self._legacy(scope, receive, send)


class ProductGoalBrowserHttpApp(ProductBrowserSessionApp):
    """Ready-to-mount browser host with cookie/CSRF and the full product API."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        bearer_secret: SecretStr,
        policy: GoalHostPolicy,
        origin: str,
        secure_cookie: bool = True,
    ) -> None:
        super().__init__(
            ProductGoalApiHttpApp(runtime, bearer_secret=bearer_secret, policy=policy),
            bearer_secret=bearer_secret,
            origin=origin,
            secure_cookie=secure_cookie,
        )
