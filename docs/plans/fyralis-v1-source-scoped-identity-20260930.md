# Source-scoped identity decisions — 2026-09-30

## Decision and lifecycle

New identity judgments identify a material subject with a stable key within its
source. They cite issued Evidence IDs; they need no quoted mention, passage,
occurrence, or character offset. The host still checks issued targets, Evidence
access, creation shape, correction concurrency, and atomic publication.

| Lifecycle | Scope |
| --- | --- |
| Add | `decision_key` and `subject` on new binding decisions, source-key uniqueness, nullable historical coordinates, and focused persistence/repair proof. |
| Modify | Active joint and standalone provider schemas/prompts, source-key validation, binding/correction writes, operator correction Evidence support, retrieval references, contextual State projection, and localized identity row repair. |
| Supersede | Model-authored identity mention coordinates and exact identity support quotes. |
| Retire/delete | The issued passage locator module, its public exports, native passage schema option, locator-only tests, and passage-specific rejection/repair routing. |
| Preserve | Historical mention-bound decisions, migrations, failed-run bundles, receipts, and read/replay compatibility. They are not newly emitted by either current Codex provider path. |

The migration is forward-only. The current binding table retains old coordinate
rows and adds a separate unique source-key index. Current Object, Evidence, State,
and Goal authority remains. No new setting, feature flag, worker behavior, or
external publication is introduced. An isolated branch holds the change; the
paused Alpen worker and its databases remain untouched.

## Proof boundary

Focused provider, PostgreSQL, atomic publication, correction, recovery, and
retrieval tests establish mechanical behavior. They do not establish new live
model quality, end-to-end Alpen latency, or safe replay of old model responses
through the new wire schema. Qualification must use a fresh isolated database
clone and a frozen call limit before any parent-run continuation.

Historical mention conversion remains only for old scripted/receipt paths.
Object identity owns its removal after all resumable historical runs use
versioned readers and a global producer/consumer scan finds no current model
producer of mention proposals. Its compatibility code must not be selected by
current Codex provider output.
