SELECT count(*)
FROM evidence.route_outbox AS route
WHERE route.tenant_id='sap-demo-tenant' AND route.identity_ready
  AND route.status='pending'
  AND evidence.current_native_source_authority_valid(route.tenant_id,route.evidence_id)
  AND route.route_readiness_policy='source_ingestion_v1'
  AND EXISTS (
    SELECT 1 FROM evidence.route_readiness AS readiness
    WHERE readiness.tenant_id=route.tenant_id AND readiness.route_event_id=route.event_id
      AND readiness.readiness_policy=route.route_readiness_policy
      AND readiness.current_decision='READY_FOR_THINK'
  )
  AND EXISTS (
    SELECT 1 FROM evidence.route_authorization_heads AS auth_head
    WHERE auth_head.tenant_id=route.tenant_id AND auth_head.route_event_id=route.event_id
      AND auth_head.authorized
  );
