"""Server-owned qualification and activation of closed tabular artifacts."""

import hashlib
import json
from collections.abc import Callable, Mapping
from typing import Any, Literal, cast

from psycopg import Connection
from pydantic import Field

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools.artifacts import ArtifactOutput, ArtifactRef, ArtifactStore
from fyralis.tools.contracts import ToolRef, ToolResource
from fyralis.tools.dispatch import ToolBinding, ToolContext, ToolRejected, canonical_json
from fyralis.tools.reconciliation import confirmed_readback
from fyralis.tools.tabular import TabularFixture, TabularFunction, evaluate_tabular, qualify_tabular


class QualificationRef(Contract):
    resource_id: str
    qualification_id: str
    artifact_digest: str
    lifecycle_revision: int
    active: bool


class QualifyArtifact(Contract):
    candidate: ArtifactRef
    profile_id: str = Field(min_length=1, max_length=200)


class QualificationControl(Contract):
    resource_id: str
    qualification_id: str
    expected_revision: int = Field(ge=1)
    action: Literal["activate", "withdraw"]


class QualifiedInvoke(Contract):
    resource_id: str
    qualification_id: str
    left: ArtifactRef
    right: ArtifactRef
    left_sheet: str | None = None
    right_sheet: str | None = None
    output_id: str
    expected_revision: int | None = None


class QualifiedVerification(Contract):
    request: QualifiedInvoke
    report: ArtifactRef


class QualifiedChecks(Contract):
    valid: bool
    status: str
    checks: dict[str, bool]


class ArtifactQualificationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        artifacts: ArtifactStore,
        profiles: Mapping[str, tuple[TabularFixture, ...]],
        authorize: Callable[[PrincipalContext, str, str], bool],
        decode_table: Callable[[bytes, str, str | None], list[dict[str, Any]]],
    ):
        self.connect, self.artifacts, self.authorize = connect, artifacts, authorize
        self.decode_table = decode_table
        # Copy native fixture data; callers cannot mutate the installed suite after issuance.
        self.profiles = {
            k: tuple(
                TabularFixture(
                    json.loads(canonical_json(f.left)),
                    json.loads(canonical_json(f.right)),
                    f.expected,
                )
                for f in values
            )
            for k, values in profiles.items()
        }

    def _authorize(self, p: PrincipalContext, resource: str, action: str) -> None:
        self.artifacts.label(p, resource)
        if not self.authorize(p, resource, action):
            raise PermissionError("Qualified artifact operation requires current host authority")

    @staticmethod
    def _ref(
        resource: str, identifier: str, payload: dict[str, Any], revision: int, active: bool
    ) -> QualificationRef:
        return QualificationRef(
            resource_id=resource,
            qualification_id=identifier,
            artifact_digest=payload["artifact_digest"],
            lifecycle_revision=revision,
            active=active,
        )

    def read(self, p: PrincipalContext, identifier: str) -> tuple[QualificationRef, dict[str, Any]]:
        with self.connect() as c:
            row = c.execute(
                "SELECT resource_id,payload_json,lifecycle_revision,active "
                "FROM tool_execution.artifact_qualifications "
                "WHERE tenant_id=%s AND principal_id=%s AND qualification_id=%s",
                (str(p.tenant_id), str(p.principal_id), identifier),
            ).fetchone()
        if row is None:
            raise PermissionError("Qualified artifact is unavailable")
        resource, raw, revision, active = row
        self._authorize(p, resource, "read")
        payload = json.loads(raw)
        if hashlib.sha256(canonical_json(payload).encode()).hexdigest() != identifier:
            raise PermissionError("Qualification receipt changed")
        candidate = ArtifactRef.model_validate(payload["candidate"])
        actual = self.artifacts.read(p, candidate)
        spec = TabularFunction.model_validate_json(actual)
        if (
            hashlib.sha256(canonical_json(spec.model_dump(mode="json")).encode()).hexdigest()
            != payload["artifact_digest"]
        ):
            raise PermissionError("Qualified artifact bytes changed")
        return self._ref(resource, identifier, payload, revision, active), payload

    def qualify(self, p: PrincipalContext, args: QualifyArtifact) -> QualificationRef:
        self._authorize(p, args.candidate.resource_id, "qualify")
        fixtures = self.profiles.get(args.profile_id)
        if fixtures is None:
            raise ToolRejected(
                "qualification_profile_missing",
                "Choose an installed independent qualification profile.",
            )
        raw = self.artifacts.read(p, args.candidate)
        # Strict dispatcher JSON parser rejects duplicate fields/nonfinite values here too.
        from fyralis.tools.dispatch import _object

        spec = TabularFunction.model_validate_json(canonical_json(_object(raw.decode())))
        proof = qualify_tabular(spec, fixtures)
        payload = {
            **proof,
            "candidate": args.candidate.model_dump(mode="json"),
            "profile_id": args.profile_id,
            "interpreter_version": "tabular_function_v1:1",
        }
        identifier = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
        with self.connect() as c:
            c.execute(
                "INSERT INTO tool_execution.artifact_qualifications"
                "(tenant_id,principal_id,qualification_id,resource_id,payload_json) "
                "VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (
                    str(p.tenant_id),
                    str(p.principal_id),
                    identifier,
                    args.candidate.resource_id,
                    canonical_json(payload),
                ),
            )
        return self.read(p, identifier)[0]

    def control(self, p: PrincipalContext, args: QualificationControl) -> QualificationRef:
        self._authorize(p, args.resource_id, args.action)
        prior, payload = self.read(p, args.qualification_id)
        if prior.resource_id != args.resource_id:
            raise PermissionError("Qualification belongs to another resource")
        if prior.lifecycle_revision != args.expected_revision:
            raise ToolRejected("qualification_conflict", "Read the current lifecycle revision.")
        if args.action == "activate" and (
            not self._suite_current(payload)
            or not self.artifacts.is_current(p, ArtifactRef.model_validate(payload["candidate"]))
        ):
            raise ToolRejected(
                "qualification_stale",
                "Qualify the current candidate against the installed profile.",
            )
        if prior.active == (args.action == "activate"):
            return prior
        with self.connect() as c:
            row = c.execute(
                "UPDATE tool_execution.artifact_qualifications "
                "SET active=%s,lifecycle_revision=lifecycle_revision+1 "
                "WHERE tenant_id=%s AND principal_id=%s AND qualification_id=%s "
                "AND lifecycle_revision=%s RETURNING lifecycle_revision,active",
                (
                    args.action == "activate",
                    str(p.tenant_id),
                    str(p.principal_id),
                    args.qualification_id,
                    args.expected_revision,
                ),
            ).fetchone()
        if row is None:
            raise ToolRejected(
                "qualification_conflict",
                "Read the current lifecycle revision before correcting this command.",
            )
        return self._ref(args.resource_id, args.qualification_id, payload, row[0], row[1])

    def compatible(self, p: PrincipalContext, identifier: str) -> bool:
        ref, payload = self.read(p, identifier)
        if not ref.active:
            return False
        return self._suite_current(payload)

    def _suite_current(self, payload: dict[str, Any]) -> bool:
        fixtures = self.profiles.get(payload["profile_id"])
        if fixtures is None:
            return False
        suite = [{"left": f.left, "right": f.right, "expected": f.expected} for f in fixtures]
        return bool(
            hashlib.sha256(canonical_json(suite).encode()).hexdigest() == payload["suite_digest"]
        )


def qualification_bindings(
    connection_id: str, service: ArtifactQualificationService
) -> tuple[ToolBinding, ...]:
    store = service.artifacts

    def refs(args: Contract) -> tuple[ArtifactRef, ...]:
        if isinstance(args, QualifiedVerification):
            return (args.request.left, args.request.right, args.report)
        return (
            (args.candidate,)
            if isinstance(args, QualifyArtifact)
            else (args.left, args.right)
            if isinstance(args, QualifiedInvoke)
            else ()
        )

    def resolve(ctx: ToolContext, args: Contract) -> tuple[ToolResource, ...]:
        if isinstance(args, QualifiedVerification):
            request = args.request
            _qualification, payload = service.read(ctx.principal, request.qualification_id)
            candidate = ArtifactRef.model_validate(payload["candidate"])
            return tuple(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=r.resource_id,
                    role="input",
                    label=store.manifest(ctx.principal, r).access,
                    revision=r.sha256,
                )
                for r in (candidate, *refs(args))
            )
        args = cast(QualifyArtifact | QualifiedInvoke | QualificationControl, args)
        if isinstance(args, QualifyArtifact):
            resource = args.candidate.resource_id
        else:
            resource = args.resource_id
        label = store.label(ctx.principal, resource)
        result = [
            ToolResource(
                connection_id=connection_id, resource_id=resource, role="destination", label=label
            )
        ]
        result.extend(
            ToolResource(
                connection_id=connection_id,
                resource_id=r.resource_id,
                role="input",
                label=store.manifest(ctx.principal, r).access,
                revision=r.sha256,
            )
            for r in refs(args)
        )
        if not isinstance(args, QualifyArtifact):
            ref, _ = service.read(ctx.principal, args.qualification_id)
            if ref.resource_id != resource:
                raise PermissionError("Qualification resource changed")
        return tuple(result)

    def qualify(ctx: ToolContext, args: Contract) -> QualificationRef:
        args = cast(QualifyArtifact, args)
        ctx.check_dispatch()
        ref = service.qualify(ctx.principal, args)
        ctx.acknowledge(ref.model_dump_json())
        return ref

    def control(ctx: ToolContext, args: Contract) -> QualificationRef:
        args = cast(QualificationControl, args)
        ctx.check_dispatch()
        ref = service.control(ctx.principal, args)
        ctx.acknowledge(ref.model_dump_json())
        return ref

    def verify(ctx: ToolContext, args: Contract) -> QualifiedChecks:
        args = cast(QualifiedVerification, args)
        request = args.request
        qualification, payload = service.read(ctx.principal, request.qualification_id)
        if qualification.resource_id != request.resource_id:
            raise PermissionError("Qualification belongs to another resource")
        candidate = ArtifactRef.model_validate(payload["candidate"])
        spec = TabularFunction.model_validate_json(store.read(ctx.principal, candidate))
        left = service.decode_table(
            store.read(ctx.principal, request.left), request.left.media_type, request.left_sheet
        )
        right = service.decode_table(
            store.read(ctx.principal, request.right), request.right.media_type, request.right_sheet
        )
        expected = evaluate_tabular(spec, left, right)
        raw = store.read(ctx.principal, args.report)
        manifest = store.manifest(ctx.principal, args.report)
        checks = {
            "independently_qualified": service.compatible(ctx.principal, request.qualification_id),
            "source_currentness": all(
                store.is_current(ctx.principal, r) for r in (candidate, *refs(args))
            ),
            "exact_inputs": (
                manifest.sources == (candidate, request.left, request.right)
                and args.report.resource_id == request.resource_id
                and args.report.artifact_id == request.output_id
            ),
            "artifact_readback": raw == expected.model_dump_json().encode(),
        }
        return QualifiedChecks(valid=all(checks.values()), status=expected.status, checks=checks)

    def invoke(ctx: ToolContext, args: Contract) -> ArtifactOutput:
        args = cast(QualifiedInvoke, args)
        service._authorize(ctx.principal, args.resource_id, "invoke")
        if not service.compatible(ctx.principal, args.qualification_id):
            raise ToolRejected(
                "qualification_inactive",
                "Activate a current independently qualified artifact before invocation.",
            )
        _ref, payload = service.read(ctx.principal, args.qualification_id)
        candidate = ArtifactRef.model_validate(payload["candidate"])
        spec = TabularFunction.model_validate_json(store.read(ctx.principal, candidate))
        for source in (candidate, args.left, args.right):
            if not store.is_current(ctx.principal, source):
                raise ToolRejected(
                    "artifact_stale", "Read/capture the current input before computation."
                )
        # Data decoders are injected by app composition, not imported from connectors here.
        left = service.decode_table(
            store.read(ctx.principal, args.left), args.left.media_type, args.left_sheet
        )
        right = service.decode_table(
            store.read(ctx.principal, args.right), args.right.media_type, args.right_sheet
        )
        result = evaluate_tabular(spec, left, right)
        ctx.check_dispatch()
        if not service.compatible(ctx.principal, args.qualification_id):
            raise ToolRejected(
                "qualification_inactive", "Qualification changed before publication."
            )
        # Serialize the final publication against lifecycle withdrawal. The model cannot
        # turn a previously checked active bit into authority after a concurrent withdrawal.
        with service.connect() as connection:
            row = connection.execute(
                "SELECT lifecycle_revision,active FROM tool_execution.artifact_qualifications "
                "WHERE tenant_id=%s AND principal_id=%s AND qualification_id=%s FOR SHARE",
                (
                    str(ctx.principal.tenant_id),
                    str(ctx.principal.principal_id),
                    args.qualification_id,
                ),
            ).fetchone()
            if row != (_ref.lifecycle_revision, True):
                raise ToolRejected(
                    "qualification_inactive", "Qualification changed before publication."
                )
            ctx.check_dispatch()
            output = store.put(
                ctx.principal,
                ctx.command_id,
                args.resource_id,
                args.output_id,
                result.model_dump_json().encode(),
                "application/json",
                expected_revision=args.expected_revision,
                sources=(candidate, args.left, args.right),
            )
        ctx.acknowledge(output.model_dump_json())
        return ArtifactOutput(
            artifacts=(output,),
            summary_json=canonical_json(
                {
                    "status": result.status,
                    "left_rows": result.left_rows,
                    "right_rows": result.right_rows,
                }
            ),
        )

    def reconcile(ctx: ToolContext, args: Contract) -> Contract | None:
        args = cast(QualifyArtifact | QualifiedInvoke | QualificationControl, args)
        if isinstance(args, QualifiedInvoke):
            ref = store.receipt(ctx.principal, args.resource_id, ctx.command_id)
            return ArtifactOutput(artifacts=(ref,)) if ref else None
        if ctx.acknowledgment_json:
            saved = QualificationRef.model_validate_json(ctx.acknowledgment_json)
            actual, _ = service.read(ctx.principal, saved.qualification_id)
            return saved if saved.lifecycle_revision <= actual.lifecycle_revision else None
        if isinstance(args, QualifyArtifact):
            return None
        actual, _ = service.read(ctx.principal, args.qualification_id)
        return (
            actual
            if actual.lifecycle_revision == args.expected_revision + 1
            and actual.active == (args.action == "activate")
            else None
        )

    def authorize_output(ctx: ToolContext, args: Contract, out: Contract) -> bool:
        for source in refs(args):
            store.read(ctx.principal, source)
        if isinstance(out, ArtifactOutput):
            service.read(ctx.principal, cast(QualifiedInvoke, args).qualification_id)
            for source in out.artifacts:
                store.read(ctx.principal, source)
        else:
            identifier = (
                args.request.qualification_id
                if isinstance(args, QualifiedVerification)
                else cast(QualificationRef, out).qualification_id
            )
            service.read(ctx.principal, identifier)
        return True

    def current(ctx: ToolContext, args: Contract, out: Contract) -> bool:
        if isinstance(args, QualifiedVerification):
            return service.compatible(ctx.principal, args.request.qualification_id) and all(
                store.is_current(ctx.principal, r) for r in refs(args)
            )
        if isinstance(out, ArtifactOutput):
            return service.compatible(
                ctx.principal, cast(QualifiedInvoke, args).qualification_id
            ) and all(store.is_current(ctx.principal, r) for r in (*refs(args), *out.artifacts))
        # Lifecycle receipts are historical state; changing activation must not erase them.
        return True

    writes = tuple(
        ToolBinding(
            ToolRef(tool_id=name, version=1),
            name,
            "write",
            connection_id,
            typ,
            out,
            resolve,
            fn,
            confirmed_readback(reconcile),
            authorize_output,
            current,
        )
        for name, typ, out, fn in (
            ("qualified.qualify", QualifyArtifact, QualificationRef, qualify),
            ("qualified.control", QualificationControl, QualificationRef, control),
            ("qualified.invoke", QualifiedInvoke, ArtifactOutput, invoke),
        )
    )
    return (
        *writes,
        ToolBinding(
            ToolRef(tool_id="qualified.verify", version=1),
            "Verify the qualified comparison against exact inputs and saved bytes",
            "read",
            connection_id,
            QualifiedVerification,
            QualifiedChecks,
            resolve,
            verify,
            None,
            authorize_output,
            current,
        ),
    )
