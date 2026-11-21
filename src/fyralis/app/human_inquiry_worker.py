"Finite human-reply processing using native intake and exact review receipts."

from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.semantic_loop import state_access_scope_digest

from .capability_inquiries import HumanInquiryService, HumanProcessingHold, HumanReportNeedsContext
from .human_inquiry_qualification import HumanInquiryDispatchGate
from .shared_identity_batch import SharedIdentityBatchRunner


class HumanInquiryWorker:
    def __init__(
        self,
        service: HumanInquiryService,
        runner: SharedIdentityBatchRunner,
        *,
        authorized: bool,
        dispatch_gate: HumanInquiryDispatchGate | None,
        owner_object_ids: frozenset[ObjectId] | None = None,
        media_worker: Any = None,
    ) -> None:
        if not authorized or not isinstance(dispatch_gate, HumanInquiryDispatchGate):
            raise PermissionError(
                "Human processing requires explicit authority and a source-bound gate"
            )
        if dispatch_gate.root.resolve() != Path(__file__).resolve().parents[3]:
            raise PermissionError("Dispatch proof must bind the installed runtime")
        self.service, self.runner, self.gate = service, runner, dispatch_gate
        self.owner_object_ids = owner_object_ids
        self.media_worker = media_worker

    def run_once(self, principal: PrincipalContext, *, limit: int = 4) -> dict[str, Any]:
        if not 1 <= limit <= 20:
            raise ValueError("Use a bounded reply count between 1 and 20")
        service = self.service
        results = []
        # Same worker scope has one owner; no model work happens while a row lock is held.
        with service._connect() as lock:
            lock.autocommit = True
            key = f"human-worker:{principal.tenant_id}"
            acquired_row = lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone()
            if acquired_row is None or not acquired_row[0]:
                return {"status": "busy", "items": []}
            try:
                if self.media_worker is not None:
                    media_result = self.media_worker._run_owned(principal, limit=min(limit, 4))
                    if media_result["status"] == "bounded_stop":
                        return dict(media_result)
                with service._connect() as c:
                    rows = c.execute(
                        "SELECT e.evidence_id,r.seed_request,e.action,e.media_context FROM "
                        "semantic_runs.human_request_events e "
                        "LEFT JOIN semantic_runs.human_requests r USING(tenant_id,question_id) "
                        "WHERE e.tenant_id=%s AND e.processing_state='pending' AND "
                        "(e.media_context->>'origin' IS DISTINCT FROM 'slack' OR "
                        "(e.action='media_source' AND e.media_context->'processor'=%s AND "
                        "COALESCE((e.media_context->>'retired')::boolean,false)=false)) AND "
                        "(%s::text[] IS NULL OR (COALESCE(e.payload->>'owner_object_id',e.media_context->>'owner_object_id')=ANY(%s::text[]) OR EXISTS ("
                        "SELECT 1 FROM semantic_runs.human_request_events original "
                        "WHERE original.tenant_id=e.tenant_id AND original.result->>'investigation_id'=r.investigation_id "
                        "AND original.payload->>'owner_object_id'=ANY(%s::text[])) OR "
                        "(e.action='media_source' AND e.media_context->>'origin'='slack'))) AND "
                        "(r.seed_request IS NULL OR "
                        "(r.seed_request->'principal'->>'principal_id'=%s "
                        "AND r.seed_request->'snapshot'->>'access_scope_digest'=%s)) "
                        "ORDER BY e.created_at,e.command_id LIMIT %s",
                        (
                            str(principal.tenant_id),
                            Jsonb(principal.model_dump(mode="json")),
                            sorted(self.owner_object_ids)
                            if self.owner_object_ids is not None
                            else None,
                            sorted(self.owner_object_ids)
                            if self.owner_object_ids is not None
                            else None,
                            sorted(self.owner_object_ids)
                            if self.owner_object_ids is not None
                            else None,
                            str(principal.principal_id),
                            state_access_scope_digest(principal),
                            limit,
                        ),
                    ).fetchall()
                for evidence, seed, action, media_context in rows:
                    # Validate installed source/proof separately from processing authority.
                    self.gate()
                    if action == "media_source":
                        if media_context.get("origin") == "slack":
                            from .slack_media import authorize_slack_media

                            # Reading may have completed in an earlier worker invocation.
                            # Recheck current source authority before native model intake.
                            authorize_slack_media(service.media, principal, media_context)
                        service.ingest_report(principal, EvidenceId(evidence), runner=self.runner)
                        try:
                            review = service.review_source_group(principal, EvidenceId(evidence))
                        except HumanReportNeedsContext:
                            with service._connect() as c:
                                c.execute(
                                    "UPDATE semantic_runs.human_request_events SET processing_state='blocked',result=%s WHERE tenant_id=%s AND evidence_id=%s AND processing_state='pending'",
                                    (
                                        Jsonb(HumanProcessingHold().model_dump(mode="json")),
                                        str(principal.tenant_id),
                                        evidence,
                                    ),
                                )
                            results.append({"evidence_id": evidence, "status": "blocked"})
                            continue
                        result_json = review.model_dump(mode="json")
                        status = review.result.status
                    elif seed is None:
                        if (
                            service._evidence.get(
                                principal.tenant_id, EvidenceId(evidence), principal
                            )
                            is None
                        ):
                            continue
                        service.ingest_report(principal, EvidenceId(evidence), runner=self.runner)
                        try:
                            review = service.review_report(principal, EvidenceId(evidence))
                        except HumanReportNeedsContext:
                            with service._connect() as c:
                                c.execute(
                                    "UPDATE semantic_runs.human_request_events SET processing_state='blocked',result=%s "
                                    "WHERE tenant_id=%s AND evidence_id=%s AND processing_state='pending'",
                                    (
                                        Jsonb(HumanProcessingHold().model_dump(mode="json")),
                                        str(principal.tenant_id),
                                        evidence,
                                    ),
                                )
                            results.append({"evidence_id": evidence, "status": "blocked"})
                            continue
                        result_json = review.model_dump(mode="json")
                        status = review.result.status
                    else:
                        result = service.process_answer(
                            principal, EvidenceId(evidence), runner=self.runner
                        )
                        result_json = result.model_dump(mode="json")
                        status = result.result.status
                    if status != "completed":
                        results.append({"evidence_id": evidence, "status": status})
                        break
                    with service._connect() as c:
                        c.execute(
                            (
                                "UPDATE semantic_runs.human_request_events SET "
                                "processing_state='complete',result=%s WHERE tenant_id=%s AND "
                                "evidence_id=%s "
                                "AND processing_state='pending'"
                            ),
                            (
                                Jsonb(result_json) if result_json is not None else None,
                                str(principal.tenant_id),
                                evidence,
                            ),
                        )
                    results.append({"evidence_id": evidence, "status": "complete"})
            finally:
                lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))
        return {"status": "completed", "items": results}
