import { DisconnectReason } from "@whiskeysockets/baileys";

export const DISCONNECT_RETRY_LIMIT = 6;
export const DISCONNECT_RETRY_BASE_MS = 1_000;
export const DISCONNECT_RETRY_MAX_MS = 30_000;
export const DISCONNECT_RETRY_JITTER = 0.2;

export type TerminalDisconnectReason =
  | "bad_session"
  | "connection_replaced"
  | "credentials_unusable"
  | "logged_out"
  | "multidevice_mismatch";

export type DisconnectDecision =
  | {
    kind: "terminal";
    reason: TerminalDisconnectReason;
    revokeCredentials: boolean;
  }
  | {
    kind: "retry";
    reason: "connection_closed" | "connection_lost" | "restart_required"
      | "service_unavailable" | "unknown_transient";
  };

export function classifyDisconnect(status: number | undefined): DisconnectDecision {
  switch (status) {
    case DisconnectReason.badSession:
      return { kind: "terminal", reason: "bad_session", revokeCredentials: true };
    case DisconnectReason.multideviceMismatch:
      return { kind: "terminal", reason: "multidevice_mismatch", revokeCredentials: true };
    case DisconnectReason.connectionReplaced:
      return { kind: "terminal", reason: "connection_replaced", revokeCredentials: false };
    case DisconnectReason.loggedOut:
      return { kind: "terminal", reason: "logged_out", revokeCredentials: true };
    case DisconnectReason.forbidden:
      return { kind: "terminal", reason: "credentials_unusable", revokeCredentials: true };
    case DisconnectReason.connectionClosed:
      return { kind: "retry", reason: "connection_closed" };
    case DisconnectReason.timedOut:
      return { kind: "retry", reason: "connection_lost" };
    case DisconnectReason.restartRequired:
      return { kind: "retry", reason: "restart_required" };
    case DisconnectReason.unavailableService:
      return { kind: "retry", reason: "service_unavailable" };
    default:
      return { kind: "retry", reason: "unknown_transient" };
  }
}

export function reconnectDelayMs(attempt: number, random = Math.random): number | null {
  if (!Number.isSafeInteger(attempt) || attempt < 1) {
    throw new Error("disconnect retry attempt must be a positive integer");
  }
  if (attempt > DISCONNECT_RETRY_LIMIT) return null;
  const exponential = Math.min(
    DISCONNECT_RETRY_MAX_MS,
    DISCONNECT_RETRY_BASE_MS * (2 ** (attempt - 1)),
  );
  const boundedRandom = Math.min(1, Math.max(0, random()));
  const jitterMultiplier = 1 - DISCONNECT_RETRY_JITTER
    + (boundedRandom * DISCONNECT_RETRY_JITTER * 2);
  return Math.min(DISCONNECT_RETRY_MAX_MS, Math.round(exponential * jitterMultiplier));
}

// Safe discriminant only: never log provider error payloads, stanza IDs or account locators.
export function disconnectDetail(error: unknown): "stream_ack" | "stream_other" | "connection_failure" | "unknown" {
  if (!(error instanceof Error)) return "unknown";
  if (error.message === "Stream Errored (ack)") return "stream_ack";
  if (error.message.startsWith("Stream Errored (")) return "stream_other";
  if (error.message === "Connection Failure") return "connection_failure";
  return "unknown";
}
