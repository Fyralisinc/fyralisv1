# Multimodal reading core — 2026-11-11

Superseded transport: the user selected CLI. The direct API adapter and key requirement described
below are removed by the [CLI correction](multimodal-cli-20261111.md). This report and its proof
remain historical evidence, not current transport qualification.

Branch: `codex/multimodal-ingestion-20261111`, forked from the clean isolated learning branch
at `89c4e68b125649ff4f6586fbb61097280489e929`. The parent and original dirty checkout were not
implementation inputs to overwrite. This implements packet 0's provider-free core; **the full
media contribution feature is not implemented yet**. The source-fidelity gate remains open.

## Requirement and affected paths

Original audio, image or PDF bytes must yield bounded, fallible readings with exact original
lineage, honest coverage and usable source positions. They must enter the existing document
writer and revision/entitlement/replay contracts rather than a second company knowledge store.

| Boundary | Added or reused | Executed evidence |
| --- | --- | --- |
| Byte capture | New `connectors/media.py` uses existing `RawObjectStore.put_if_absent` and validates its receipt. Tenant/source/item/revision-scoped keys preserve distinct occurrences of identical bytes. | Actual in-memory raw-store interface; byte/digest mismatch and idempotent capture checks. No production S3 contact. |
| Format inspection | Bounded decode for WAV, M4A, WebM, Ogg, MP3, FLAC; PNG/JPEG/WebP; PDF page inspection. | Real encoded fixture bytes, invalid input, duration/pixel/page bounds. No filename/MIME trust or network format fallback. |
| Interpretation | One explicit OpenAI speech/vision adapter with versioned prompts/schema/profile. No automatic retry, source tools, State reviewer or company author changes. | Real HTTP request construction and strict output decoding through fake transports; failed outputs retain usage and raw-response receipt support. |
| Document admission | New deterministic adapter emits existing `DocumentOccurrence`; normalization and PostgreSQL writer are unchanged. | Real document append, new interpretation/correction, injected transaction failure and successful retry. |
| Source positions | Whole clip/image; every PDF page. No invented word timing or bounding boxes. | Native normalized sections preserve page citations, including adjacent plain-text pages. |
| Authority and recovery | Existing document entitlements, Evidence reads, versioned manifests, outbox and receipts. | Revoke/restoration hides/restores current and historical Evidence. Deserialized reading cold-replays without another model contact/publication. |
| Live admission | Fresh source-bound six-check qualifier and a separate finite probe runner. | Missing/failed/stale/foreign proof, missing authority/key, changed originals and reused output directories stop before contact. Fake success and charged protocol failure close their own allowances. |

The source layer labels machine-derived readings explicitly. Uploader identity is separate from
speaker/performer identity; capture/extraction time does not become event time. The prompts
preserve uncertainty, units, cancellations and table relationships, distinguish bills from payment
or approval, and prohibit context-to-incident inference. These instructions are **not** semantic
guarantees; the earlier Line 2 company-understanding failure remains open.

## Executed proof

Run on this worktree:

```sh
uv sync --locked --extra media-ingestion
PYTHONPATH=.:src .venv/bin/python scripts/qualify_media_reading.py \
  --output docs/reports/artifacts/media-reading-core-20261111/native-proof.json
```

The [source-bound proof](artifacts/media-reading-core-20261111/native-proof.json) records the
focused native tests, contracts, architecture, preservation, scoped typing and lint separately.
All six checks pass; the focused native set passes 37 cases. The
[prepared probe plan](artifacts/media-reading-core-20261111/probe-plan.json) passes its dry run
under that exact source proof, without constructing a live client or spending an allowance.
No live model or customer-source call was made. Scripted reading content proves the affected
mechanics; it does not establish recognition accuracy, valuable inquiries or improved State.

The adapter follows the verified official [file transcription](https://developers.openai.com/api/docs/guides/speech-to-text),
[image inputs](https://developers.openai.com/api/docs/guides/images-vision) and
[PDF file-input](https://developers.openai.com/api/docs/guides/file-inputs) contracts. The latter
passes both PDF text and page images to a vision-capable model. This documents the API contract;
it is not an actual provider acceptance or quality result for this adapter.

Initial regression: the media path did not exist. During verification, regenerated non-invariant
test PDFs changed original bytes and correctly failed byte verification; fixtures now freeze
their bytes. A writer fixture incorrectly read `Evidence.content` rather than its declared
`candidate.content`; the test was corrected against the real API. The initial failed
preservation proof is retained under `.fyralis-local/media-reading-20261111/`.

## Preservation

The ingestion public package adds seven contracts. An executable AST/export comparison against
the exact parent confirms every previous import, export and executable statement is unchanged.
The public snapshot adds only those contracts; it changes no existing schema. The 42 existing
Learning witness-file bindings that include this package were refreshed with this review link;
their substantive assertions, fixtures, setup and test targets remain unchanged. The preservation
checker is structural evidence, not a rerun of those unrelated semantic scenarios.

## Replacement and cleanup lifecycle

- Added: three core modules, three probe/preparation/qualification scripts, three focused test
  files, seven public contracts, an optional `media-ingestion` dependency set and this evidence.
- Modified: ingestion exports, additive public schema snapshot, dependency lock and the reviewed
  preservation bindings. Current/journey/plan describe the actual stage; decisions/learnings
  record the concrete architectural choice and citation lesson.
- Superseded/retired/deleted: no existing runtime contract, source, migration, allowance, pause
  or compatibility path. No temporary dual-write/dual-read path or feature flag was introduced.
- Preserved: existing text-only reports/replies, HTTP receipts/digests, inquiry processing,
  Learning/Ask authors, original media bytes, document writer and all historical migrations.
- No changes yet: SQL schemas/migrations, deployed configuration, runtime composition roots,
  background dispatch, upload/status/original-media HTTP routes, Slack producers/consumers,
  frontend flows, drafts, saved-answer disclosure or company source permissions.
- Owned test databases use the existing exact-OID/client checks and asserted absence on teardown.
  There is no retained media-study database. The new worktree/environment and frozen synthetic
  originals remain in current use for the next gate; no other database was pruned.

## Next gate and remaining work

Six frozen synthetic originals are prepared under
`.fyralis-local/media-reading-20261111/fixtures`: English clean/noisy speech, a rotated printed
bill image, a visual-only image, a scanned bill PDF and a mixed header/image PDF. Actual totals
are about 24.4 audio seconds, two images and three PDF pages. Expected meaning is in a separate
file that the runner never reads or sends. These are generated test sources, not employee/plant,
other-language or physical-phone qualification.

The prepared probe allows at most six contacts, ten minutes, 60 audio seconds, two images and
four PDF pages, with a 100k reported-input-token stop threshold. Missing audio token reports are
not represented as zero cost. Errors/unknown outcomes stop; every started contact retains its
original, output/usage where available and closed allowance. Output directories cannot resume.
No new reviewer or State/Learning contact is part of this source-fidelity probe.

Separate explicit spending authority and usable API credentials are still needed. No API key is
loaded in this worktree; the original checkout's existing env file is currently unreadable with
macOS `Need authenticator`. No secret was copied or printed. The same local storage condition
initially blocked Git checkout; a no-checkout worktree was populated from the clean parent's
tracked files/index, then checked before editing. No Git pack or parent file was changed.

After a passing actual-source reading gate, continue [packets 1–7](../plans/multimodal-company-input-20261111.md):
durable contribution metadata/receipts, bounded processing ownership, grouped native human
inquiry admission, original-media reads/player, phone capture/draft recovery, Slack files and
full correction/removal/current-authority/replay proof. None of those outcomes is claimed here.
No task was human-deferred, so TODO is unchanged. No deployment or Git publication occurred.
