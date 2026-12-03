# Plain-text WhatsApp Ask — 2026-12-02

Requirement: admitted text in restricted bot/paired self-chat invokes intelligent Ask without
@ask-fyralis. Preserve open-company denial, paired/LID/sent-reply fencing, uploaded media,
authorization, bounded model calls and durable recovery.

Affected paths: Baileys text producer and strict inbound envelope (unchanged); optional Question
bridge admission, durable message/request identity and digest, coordinator request/frozen retrieval,
worker submission/release, control outbox/edge decoder/provider delivery. Media-caption parser stays
explicit: ordinary text intent must not change arbitrary attachment ingestion. Core without Ask
retains acknowledgements. All active entrypoints reuse the one bridge.

Add plain-text fallback in existing accepts after legacy exact-command parsing; normalize surrounding
whitespace and enforce existing 4,000-character limit. Preserve legacy parser as the media-caption
owner and optional text syntax; no temporary deprecated adapter or cleanup gate. Blank/bare/oversized
requests produce guidance; company/non-text remain outside text Ask. Greetings enter the existing
Ask service rather than keyword intent classification. No ambient thread memory or new action rights.

Modify focused bridge, native PostgreSQL question/replay, durable link/outbox assertions and operator
docs. Existing coordinator contract assertions had stale v25/12-result/8k pins; review against actual
current v37/24-result/16k producer and update those exact expectations without changing runtime limits.
No schema, migration, dependency, new flag, provider, UI, new service or historical evidence deletion.
Old events/answers are not replayed into new intent. Preserve original low-effort failure receipts.

Use the current dedicated self-chat mock database (no copy): F-77 deadline/security sign-off/Mira,
complete rollback/Kai, Juniper polish due later/no customer dependency. A new named medium Codex-auth
qualification ledger caps5physical calls; old5/5low ledger stays unchanged. A synthetic text envelope
uses actual core/store/bridge/worker/coordinator/canonical answer and recording control publisher.
Do not claim WhatsApp provider delivery from this injected fixture. Retain dedicated DB for the
user's current paired runtime. Resume exact medium ledger/settings after qualification for actual
messages; no background assimilation/Learning workers. Verify duplicate event does not add calls or
replies and preserve final current authorization checks. Record live result and limits in journey.
