import { z } from "zod";
import type { ProductSession } from "../model";

export const sessionSchema = z
  .object({
    schema_version: z.literal("product-browser-session-v1"),
    authenticated: z.literal(true),
    csrf_token: z.string().min(1),
    company_name: z.string().optional(),
    reporting_timezone: z.string().optional(),
    session_context: z.string().min(1),
    context_required: z.boolean(),
    release_id: z.string().nullable(),
    actor_object_id: z.string().nullable(),
    identity: z
      .object({
        tenant_id: z.string().min(1),
        principal_id: z.string().min(1),
        actor_object_id: z.string().nullable(),
        policy_revision: z.string().min(1),
      })
      .strict()
      .nullable(),
    operations: z.record(z.string(), z.boolean()),
    goal_owner_options: z.array(
      z.object({ object_id: z.string().min(1), name: z.string() }).strict(),
    ),
    capability_provider_options: z.array(
      z.object({ object_id: z.string().min(1), name: z.string() }).strict(),
    ),
  })
  .strict();

export function sessionIdentity(session: ProductSession) {
  return JSON.stringify(
    session.identity ?? { actor: session.actor_object_id ?? null },
  );
}

// Writing ownership is stable across policy revisions. Request/cache authorization
// still uses the complete sessionIdentity and the current native session context.
export function privateWritingIdentity(session: ProductSession) {
  const identity = session.identity;
  return identity
    ? JSON.stringify({
        tenant_id: identity.tenant_id,
        principal_id: identity.principal_id,
        actor_object_id: identity.actor_object_id,
      })
    : sessionIdentity(session);
}

export function decodeSession(value: unknown): ProductSession | null {
  // Authored development fixtures are not a production wire compatibility path.
  if (
    import.meta.env.DEV &&
    value &&
    typeof value === "object" &&
    !("schema_version" in value)
  ) {
    const old = value as ProductSession;
    value = {
      schema_version: "product-browser-session-v1",
      session_context: `fixture-${old.actor_object_id ?? "anonymous"}`,
      identity: null,
      context_required: false,
      release_id: null,
      actor_object_id: null,
      operations: {},
      goal_owner_options: [],
      capability_provider_options: [],
      ...old,
    };
  }
  const result = sessionSchema.safeParse(value);
  if (!result.success) return null;
  const session = result.data;
  if (
    session.context_required &&
    (!session.identity ||
      session.actor_object_id !== session.identity.actor_object_id)
  )
    return null;
  return session;
}
