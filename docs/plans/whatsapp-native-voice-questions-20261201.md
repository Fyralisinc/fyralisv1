# Native WhatsApp voice questions — 2026-12-01

Requirement: an admitted restricted-bot native mic note supplies a spoken Ask request without
@ask-fyralis; uploaded audio remains on its ordinary transcription flow.

Affected inventory: Baileys audioMessage.ptt producer; TypeScript inbound contract and durable raw
publication; Python strict envelope decoder and gateway inbox; media admission/claim/interpretation;
ProductQuestionCoordinator request freezing, submission, authorized answer release; media final
outbox; existing control decoder and Baileys delivery. Existing Ask call allowance remains owner.

Add optional voice_note (only emitted when true), migration 061 voice_question journal distinction,
and focused contract/component/PostgreSQL proof. Modify native interpreted routing and duplicate
comparison of derived question fields. Supersede caption-only routing only for native bot notes.
Preserve upload/caption/image/PDF, old raw envelopes, immutable originals/interpretations, historical
migrations, failures and all budgets. No dependency, service, environment flag, UI or model prompt.
No temporary dual path to retire; old envelopes stay ordinary by design. Query recordings remain
request provenance instead of Evidence, preventing self-support and pending assimilation of queries.

Recovery: deterministic event request ID and digest bound to original envelope, interpretation,
question and principal. A crash after Ask submission reuses the durable request. Derived question
updates atomically with ask_submitted; duplicate ingress still compares immutable inbound digest.
Release uses existing Ask authority and outbox. Empty or oversized speech gives resend/typed guidance;
nonempty local speech has limited coverage by design and must remain eligible. No automatic model
retry, budget increase or provider call. Deploy migration then updated edge/core; no live deployment
or paused-run continuation is implied.

Verification and remaining limits are recorded in the dated journey entry. Component/scripted
native mechanics do not prove speech fidelity, intelligent live answer quality or actual provider
voice delivery. Original source and failed proof history remain in the conversation/tool receipts.

## Pairing correction discovered during self-chat activation

The existing heartbeat was wired after firstConnection, allowing its own lease to expire during
QR scanning. Move that same timer immediately after auth acquisition; preserve SQL ownership fences
and stop cleanup. No contract/schema/config change or temporary runtime path. Native local proof
must cross the original lease and next QR refresh; actual device linking remains a separate gate.
