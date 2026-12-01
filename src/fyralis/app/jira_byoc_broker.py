"""Jira-specific authorization core: no publisher/refresh credential leaves this boundary."""

from __future__ import annotations

import hashlib
import secrets
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol, cast
from urllib.parse import urlencode, urlsplit


class JiraBrokerError(Exception):
    def __init__(self, code: str = "reauthorize") -> None:
        self.code = code
        super().__init__("Jira authorization " + code)


@dataclass(frozen=True)
class JiraBrokerEnrollment:
    deployment_id: str
    tenant_id: str
    connector_id: str
    callback: str
    credential_digest: str = field(repr=False)

    def __post_init__(self) -> None:
        parsed = urlsplit(self.callback)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.query
            or parsed.fragment
            or parsed.path != "/oauth/jira/callback"
            or len(self.credential_digest) != 64
        ):
            raise ValueError("Invalid Jira deployment enrollment")


class JiraBrokerProvider(Protocol):
    def authorization_url(self, state: str) -> str: ...
    def exchange(self, code: str) -> dict[str, Any]: ...
    def refresh(self, bundle: str) -> dict[str, Any]: ...


class JiraBrokerStore(Protocol):
    def check_ready(self) -> bool: ...

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]: ...


class MemoryJiraBrokerStore:
    """Executable-core store; committed state is copied so failed transactions cannot leak."""

    def __init__(self) -> None:
        self._state: dict[str, Any] = {
            "heads": {},
            "flows": {},
            "grants": {},
            "owners": {},
            "bindings": {},
        }
        self._lock = threading.Lock()

    def check_ready(self) -> bool:
        return True

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]:
        with self._lock:
            state = deepcopy(self._state)
            yield state
            self._state = state


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class JiraByocBroker:
    def __init__(
        self,
        *,
        store: JiraBrokerStore,
        provider: JiraBrokerProvider,
        enrollments: tuple[JiraBrokerEnrollment, ...],
        now: Callable[[], float],
    ) -> None:
        if len({e.deployment_id for e in enrollments}) != len(enrollments):
            raise ValueError("Duplicate Jira deployment enrollment")
        self._enrollments = {e.deployment_id: e for e in enrollments}
        self._store, self._provider, self._now = store, provider, now

    def authenticate(self, deployment: str, credential: str) -> JiraBrokerEnrollment:
        e = self._enrollments.get(deployment)
        if e is None or not secrets.compare_digest(e.credential_digest, _hash(credential)):
            raise JiraBrokerError("unauthorized")
        return e

    def _head(self, state: dict[str, Any], e: JiraBrokerEnrollment, generation: int) -> None:
        if type(generation) is not int or generation < 1:
            raise JiraBrokerError("invalid_request")
        binding = _hash(e.tenant_id + ":" + e.connector_id + ":" + e.callback)
        pinned = state["bindings"].get(e.deployment_id)
        if pinned is not None and pinned != binding:
            raise JiraBrokerError("enrollment_changed")
        state["bindings"][e.deployment_id] = binding
        if state["heads"].get(e.deployment_id, 1) != generation:
            raise JiraBrokerError("stale_generation")

    def begin(
        self,
        e: JiraBrokerEnrollment,
        *,
        generation: int,
        return_state: str,
        challenge: str,
    ) -> dict[str, str]:
        if (
            not 24 <= len(return_state) <= 512
            or len(challenge) != 64
            or any(c not in "0123456789abcdef" for c in challenge)
        ):
            raise JiraBrokerError("invalid_request")
        flow = secrets.token_urlsafe(32)
        with self._store.transaction() as state:
            self._head(state, e, generation)
            state["heads"].setdefault(e.deployment_id, 1)
            state["flows"][_hash(flow)] = {
                "deployment": e.deployment_id,
                "generation": generation,
                "return_state": return_state,
                "challenge": challenge,
                "expires": self._now() + 600,
                "phase": "issued",
            }
        return {"authorization_url": self._provider.authorization_url(flow)}

    def callback(self, *, state_token: str, code: str, denied: bool = False) -> str:
        key = _hash(state_token)
        # Commit claim before a provider side effect. A crash/unknown result never repeats it.
        with self._store.transaction() as state:
            f = state["flows"].get(key)
            if f is None or f["phase"] != "issued" or f["expires"] <= self._now():
                raise JiraBrokerError("invalid_state")
            e = self._enrollments[f["deployment"]]
            self._head(state, e, f["generation"])
            f["phase"] = "denied" if denied else "exchange_pending"
            if not denied and (not code or len(code) > 4096):
                raise JiraBrokerError("invalid_request")
            local_state = f["return_state"]
        if denied:
            return e.callback + "?" + urlencode({"state": local_state, "error": "access_denied"})
        result = self._provider.exchange(code)
        self._validate_provider(result)
        handoff, grant_id = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self._store.transaction() as state:
            f = state["flows"][key]
            self._head(state, e, f["generation"])
            # A provider account has one deployment owner, avoiding competing refresh families.
            owner = state["owners"].get(result["account_id"])
            conflict = owner is not None and owner != e.deployment_id
            if conflict:
                # Consent/code exchange may change a shared provider account grant. Do not
                # reuse possibly superseded credentials or broaden an existing deployment.
                for existing in state["grants"].values():
                    if existing["account_id"] == result["account_id"]:
                        existing["phase"] = "account_conflict"
                f["phase"] = "account_conflict"
            else:
                state["owners"][result["account_id"]] = e.deployment_id
                for g in state["grants"].values():
                    if g["deployment"] == e.deployment_id:
                        g["phase"] = "replaced"
                state["grants"][grant_id] = {
                    **result,
                    "deployment": e.deployment_id,
                    "generation": f["generation"],
                    "phase": "active",
                    "revision": 1,
                }
                f.update(
                    phase="handoff",
                    handoff=_hash(handoff),
                    grant=grant_id,
                    expires=self._now() + 300,
                )
        if conflict:
            raise JiraBrokerError("account_already_linked")
        return e.callback + "?" + urlencode({"state": local_state, "code": handoff})

    def redeem(
        self,
        e: JiraBrokerEnrollment,
        *,
        generation: int,
        code: str,
        verifier: str,
    ) -> dict[str, Any]:
        with self._store.transaction() as state:
            self._head(state, e, generation)
            flow = next(
                (f for f in state["flows"].values() if f.get("handoff") == _hash(code)), None
            )
            if (
                flow is None
                or flow["phase"] != "handoff"
                or flow["expires"] <= self._now()
                or flow["deployment"] != e.deployment_id
                or flow["generation"] != generation
                or not secrets.compare_digest(flow["challenge"], _hash(verifier))
            ):
                raise JiraBrokerError("invalid_handoff")
            grant = self._grant(state, e, generation, flow["grant"])
            flow["phase"] = "redeemed"
            return self._lease(e, flow["grant"], grant)

    def _grant(
        self, state: dict[str, Any], e: JiraBrokerEnrollment, generation: int, grant_id: str
    ) -> dict[str, Any]:
        self._head(state, e, generation)
        g = state["grants"].get(grant_id)
        if (
            g is None
            or g["deployment"] != e.deployment_id
            or g["generation"] != generation
            or g["phase"] != "active"
        ):
            if (
                g is not None
                and g["deployment"] == e.deployment_id
                and g["phase"] == "refresh_pending"
            ):
                raise JiraBrokerError(
                    "refresh_pending" if g.get("pending_until", 0) > self._now() else "reauthorize"
                )
            raise JiraBrokerError("reauthorize")
        return cast(dict[str, Any], g)

    def token(
        self,
        e: JiraBrokerEnrollment,
        *,
        generation: int,
        grant_id: str,
        known_revision: int,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        if type(known_revision) is not int or type(force_refresh) is not bool:
            raise JiraBrokerError("invalid_request")
        with self._store.transaction() as state:
            g = self._grant(state, e, generation, grant_id)
            if g["expires_at"] > self._now() + 300 and (
                not force_refresh or g["revision"] > known_revision
            ):
                return self._lease(e, grant_id, g)
            g["phase"] = "refresh_pending"
            g["pending_until"] = self._now() + 60
            bundle, revision = g["provider_bundle"], g["revision"]
        # Ambiguous rotation remains pending until fresh consent, including after restart.
        result = self._provider.refresh(bundle)
        self._validate_provider(result)
        with self._store.transaction() as state:
            g = state["grants"][grant_id]
            self._head(state, e, generation)
            if g["phase"] != "refresh_pending" or g["revision"] != revision:
                raise JiraBrokerError("reauthorize")
            if result["account_id"] != g["account_id"]:
                raise JiraBrokerError("reauthorize")
            g.update(result, phase="active", revision=revision + 1)
            return self._lease(e, grant_id, g)

    def retire(self, e: JiraBrokerEnrollment, *, generation: int) -> None:
        with self._store.transaction() as state:
            if type(generation) is not int or generation < 1:
                raise JiraBrokerError("invalid_request")
            if state["heads"].get(e.deployment_id, 1) == generation + 1:
                return  # Retry of a completed retirement cannot mutate a successor grant.
            self._head(state, e, generation)
            for g in state["grants"].values():
                if g["deployment"] == e.deployment_id:
                    g["phase"] = "revoked"
            state["heads"][e.deployment_id] = generation + 1

    def _validate_provider(self, result: dict[str, Any]) -> None:
        if (
            set(result) != {"account_id", "provider_bundle", "access_token", "expires_at", "sites"}
            or not all(
                isinstance(result[k], str) and result[k]
                for k in ["account_id", "provider_bundle", "access_token"]
            )
            or type(result["expires_at"]) not in {int, float}
            or result["expires_at"] <= self._now() + 300
            or not isinstance(result["sites"], list)
            or not result["sites"]
        ):
            raise JiraBrokerError("invalid_provider_response")

    def _lease(self, e: JiraBrokerEnrollment, grant_id: str, g: dict[str, Any]) -> dict[str, Any]:
        if g["expires_at"] <= self._now():
            raise JiraBrokerError("reauthorize")
        return {
            "schema_version": "jira-broker-access-v1",
            "tenant_id": e.tenant_id,
            "connector_installation_id": e.connector_id,
            "deployment_id": e.deployment_id,
            "installation_generation": g["generation"],
            "grant_id": grant_id,
            "revision": g["revision"],
            "access_token": g["access_token"],
            "expires_at": g["expires_at"],
            "sites": g["sites"],
        }

    def fence_restored_state(self) -> None:
        """Operator-only recovery: stale backups cannot safely reuse rotating refresh grants."""
        with self._store.transaction() as state:
            affected = {
                grant["deployment"]
                for grant in state["grants"].values()
                if grant["phase"] in {"active", "refresh_pending"}
            }
            for deployment in affected:
                state["heads"][deployment] += 1
            for grant in state["grants"].values():
                grant["phase"] = "revoked"
            for flow in state["flows"].values():
                flow["phase"] = "revoked"

    def ready(self) -> bool:
        return self._store.check_ready()
