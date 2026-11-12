# CLI media reading probe — 2026-11-11

The CLI produces useful readings of the synthetic bill photo, visual-only image and scanned
PDF. Both recordings return unreadable: the selected `gpt-6-sol` advertises text/image inputs,
and accepting `localAudio` syntax did not deliver usable speech to the model. Required voice
fidelity therefore fails. Mixed-PDF live fidelity remains untested. The complete media core
gate is **not passed**, and upload/inquiry/Slack/UI implementation remains downstream of it.

## Actual outcomes

| Original | Model result | Reported input tokens |
| --- | --- | ---: |
| Clean plant voice | Unreadable; no invented transcript or admitted document | 25,729 |
| Noisy digital-company voice | Unreadable; this does not measure noise recognition accuracy | 38,304 |
| Rotated printed bill photo | Correct rows, units, currency, total and crossed-out/replacement date | 14,320 |
| Visual-only image | Correct geometric description; no invented factory incident/cause | 13,285 |
| Image-only scanned PDF | Correct bill fields and qualifications, cited to page 1 | 14,140 |
| Mixed text/image PDF | Not dispatched after the threshold stop | — |

The bill photo and scanned PDF recover **17 tonnes of limestone, USD 680 plus USD 90 freight,
USD 770 total, and delivery changed from 12 Nov to 14 Nov**. Payment and approval remain
unestablished; the photo reading also qualifies the absent delivery year and per-unit rate basis.
These facts were in original pixels, not captions or expected answers. The scanned PDF has no
embedded text. The visual-only reading describes the red rectangle, containing outline and
separate black line without adding real-world identity or a causal diagnosis.

[Originals and typed readings](artifacts/media-cli-live-20261111/summary.json) and the
[source comparison](artifacts/media-cli-live-20261111/source-comparison.json) preserve the actual
result. The expected synthetic meanings were authored before the run and never read/sent by
the runner. Comparison is by the coding assistant against those fixtures and visible originals;
there is no independent employee, plant-noise, language or phone qualification. The live probe
emits validated `DocumentOccurrence` values; it does not publish these into company State,
issue inquiries or run Ask. Native database correction/access/replay remains separately proven.

## Spending authority, handoff and stop

The user authorized six further CLI turns, ten minutes, at most 60 audio seconds, two images,
four PDF pages and a 100k reported-input-token threshold. The prior interrupted/unknown-usage
attempt from the CLI correction stayed closed and unchanged.

The first turn of this study completed with a valid unreadable interpretation and known usage.
The old runner then called document admission, which correctly rejected its empty fragments but
aborted the independent remaining cases. The runner is corrected to retain an unreadable
negative result without claiming admission or aborting other independent sources. Its focused
native gate passed before continuing.

A read-only handoff uses only the remaining five contacts, original deadline and **74,271**
remaining reported-input tokens. It requires the same six frozen originals/profile, a completed
unreadable first source, matching original bytes and known terminal usage. Unknown outcomes,
human interruption and expired/exhausted budgets are blocked. It never retries the first source
or reopens its closed ledger; the child records its parent and reduced limits. Both original
and child receipts remain immutable. This consumes the existing authorized study envelope,
without requesting or allocating additional contacts/time/tokens.

The final scanned-PDF turn began at **91,638** known input tokens. Its late usage report raised
the total to **105,778**, exceeding the stop threshold by **5,778**. The next source was blocked
before dispatch. The threshold is a reported-usage stop, not a server-enforced in-flight token
ceiling; this run did not stay below 100k actual reported input tokens.

The study used **5 of 6** turns, about **43.68 seconds** in the two bounded execution segments,
and **443.34 seconds** from first authority creation through final closeout, within the original
ten-minute deadline. All five turns have known usage and no in-flight work; both ledgers are
closed. Including the earlier interrupted CLI attempt, there are six initiated turns against
the explicitly authorized aggregate maximum of seven; that earlier attempt still has unknown
usage. No inference followed the threshold stop.

[Initial receipt](artifacts/media-cli-live-20261111/initial-allowance-closeout.json),
[remainder receipt](artifacts/media-cli-live-20261111/remainder-allowance-closeout.json) and
[aggregate accounting](artifacts/media-cli-live-20261111/summary.json) record the exact bounds.
Full native requests/events stay under `.fyralis-local/media-cli-20261111/live-02/` and
`live-02-remainder/`; tracked records bind their hashes and preserve the synthetic originals.
The captured PDF is marked binary in Git so its original xref spacing remains byte-exact.

## Correction after the observed capability failure

`UserInput.localAudio` is an input representation, not a model capability promise. The media
transport now asks the CLI model catalog for supported modalities before creating a thread or
dispatching a turn. Unsupported audio is held with an actionable transcription requirement.
It does not replace the selected model or fall back to an API. Native fake servers still prove
the positive supported-modality reading/publication/correction/replay path and reject unsupported
input before dispatch.

The [final source-bound gate](artifacts/media-cli-20261111/native-proof.modality-preflight.final.json)
passes all six checks, including 45 focused cases. The actual logged-in CLI then confirms
`gpt-6-sol` has `text,image` and [blocks audio before any model turn](artifacts/media-cli-20261111/audio-admission-preflight.json).
This post-study check starts zero model turns. It proves admission behavior; voice transcription
still requires an additional supported source-processing stage.

## Final cleanup and current executable gate

The one-off closed-study handoff is retired after this study's final closeout. Its exact
[harness](artifacts/media-cli-live-20261111/historical-study-handoff.py.txt) and
[regression source](artifacts/media-cli-live-20261111/historical-study-handoff-tests.py.txt), plus
the pre-dispatch native gate and immutable receipts, remain historical evidence. The active
runner no longer accepts a parent/continuation option. This removes an unnecessary future
allocation path instead of leaving a study-specific budget adapter active indefinitely.

Current fresh probes record supported-but-unreadable results and unsupported-before-dispatch
inputs without publication, then continue with independent supported sources. Unknown provider
outcomes still close the probe. The final [current-source gate](artifacts/media-cli-20261111/native-proof.final.json)
passes all six checks and 45 focused cases, including successful visual-source continuation
after the unsupported audio holds. No further model call qualifies these post-study runner
changes; their mechanical acceptance is native/provider-free. The CLI catalog preflight in the
transport is unchanged from the actual zero-turn admission check.

Only the qualification runner, CLI capability admission and focused regressions change in this
follow-up. Media/document contracts, prompts/profile, original bytes, canonical writers, existing
company authors, migrations, production wiring, frontend and all older allowances/pauses remain
unchanged. Current/journey/decisions/learnings record the outcome. TODO is unchanged because no
work was explicitly human-deferred. No study database, deployment or Git publication was created.

The next architecture choice is a key-free local speech-to-text front end while keeping Codex
CLI for understanding, or leaving voice held until a CLI-native speech path is qualified.
