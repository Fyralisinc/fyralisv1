# Local speech ingestion — 2026-11-11

Local transcription is implemented on `codex/multimodal-ingestion-20261111`. Both saved voice
notes now produce useful, typed source readings and derived documents, without provider calls
or API keys. The digital note preserves all tested meaning; the plant note preserves the important
negations/unknown incident line but miswrites two homophones. This is working local speech
perception with demonstrated precision limits, not complete media/company-loop or pilot readiness.

## Requirement and smallest acceptance gate

A captured recording must reach a bounded local speech runtime, then the existing
`MediaInterpretation → DocumentOccurrence → normalize_document → EvidenceLedger` boundary.
Preserve original bytes, source identity, machine provenance, uncertainty and current read authority.
Never send voice to the selected text/image CLI model or silently switch to a provider API.

The first focused regression reproduced the prior audio-to-Codex routing. Native checks then
proved local-only successful reading, actionable missing-weight feedback followed by explicit
setup and a successful read, typed source admission, timeout cleanup, changed-weight rejection,
and document correction/rollback/access/restoration/cold replay. The runner itself requires fresh,
passing, exact-source proof before accessing weights or dispatching a local model. Proof does not
authorize spending or resume old work.

## Changes and affected lifecycle

| Boundary | Change / preservation |
| --- | --- |
| Producer and composition | `CliMediaReader` sends audio only to `LocalSpeechTransport`; image/PDF CLI processing is preserved. No alternate audio/API fallback. |
| Local runtime | One pinned multilingual Whisper small model, CTranslate2 CPU int8, four threads, one finite child per recording, at most 180 seconds. Child receives no provider credentials, runs with offline settings and loads only the explicit local model directory. |
| Model setup | Explicit `prepare_local_speech.py --download`; fixed repository revision and SHA-256 for all four assets. Ordinary reads verify those assets and never download. Weights remain outside Git in the user's Fyralis cache. |
| Typed consumer | Strict bounded `SpeechReading` is adapted to existing frozen media/document contracts. Whole-clip citation, limited coverage, names/numbers/speaker/timing caveats. No invented speaker identity or incident location. |
| Model context / prompts | Remove the unused CLI speech prompt and default audio delegation. Speech transcribes in the detected original language, without company hints, expected answers, translation or a company-authoring step. Low-confidence/repetitive segments become `[unclear speech]`; the real probe shows this does not catch every error. Vision and company-understanding prompts are unchanged. |
| Usage / provenance | Local processor/model/revision/profile and original hashes are retained. Local provider token counts are explicitly zero because no provider is contacted; this does not convert historical unknown CLI usage into zero. Local receipts mark provider tokens not applicable. |
| Correction and persistence | Reuse existing versioned document publication, rollback, entitlements and replay. The voice integration case publishes a corrected quantity, proves failed-transaction preservation, withdraws/restores access, then cold-replays without another read or route event. No new canonical schema, migration, metadata writer, queue or production composition is introduced. |
| Qualification | Add the local-only two-recording runner to the existing source-bound core gate. The six-input probe now routes speech locally and holds unprepared weights before dispatch while independent visual cases can complete. Its old ledgers are untouched. |
| Cleanup | Retire CLI speech prompting/default audio dispatch and supersede the incompatible PyAV 19 pin with 16.1. No temporary flag, dual write or second semantic store. Generic CLI modality admission and historical readings/receipts remain preserved. |

## Executed proof and failures

[Native proof](artifacts/local-speech-20261111/native-proof.json) passes **53 focused cases** plus
contract snapshot, architecture, preservation, typing and lint checks. It binds the code, tests,
runner and lockfile. This includes actual local child-process mechanics with scripted output,
real speech decoding of WAV/M4A/WebM/Ogg/MP3/FLAC without inference, and native PostgreSQL voice/PDF
publication, correction, rollback, entitlement withdrawal/restoration, citation and cold replay.
Temporary database fixture cleanup checks exact OID, active clients and final absence; no study
copy is retained. The reusable offline weights remain in active use; about 19 GiB was free at closeout.

The first local attempt failed after 2.48 seconds without a transcript. Its
[closed receipt](artifacts/local-speech-20261111/failed-01/closeout.json) is preserved. The original
attempt retained a generic failure, not child stderr. A deterministic decoder reproduction then
failed on PyAV 19's removed `metadata_errors` argument, before inference; model-only setup loaded
successfully. A focused failing regression reproduced that incompatibility. Pinning PyAV 16.1
fixes it, and failed-child receipts now retain bounded diagnostics. AAC duration assertions now
compare actual decoded speech samples with admission duration, bounded to one codec padding frame,
instead of assuming a lossy encoding has exactly the pre-encoding duration. Existing format,
byte, duration and negative-result controls remain exercised.

After the fresh gate passed, a new local-only run processed the **same two saved originals**:
**24.395 seconds of audio in 9.98 seconds**, below its two-recording/60-audio-second/10-minute bounds.
Both local attempts are closed: one failed setup attempt, then two successful transcriptions.
There were **zero paid/provider contacts**, no retries inside either runner, and no changes to old
CLI allowances, unknown historical usage or human pauses.

| Recording | Actual local transcript result | Meaning preserved / limitation |
| --- | --- | --- |
| Plant | “I work on packing line too … Nor checks the label against the order.” | Preserves “I don't know which line,” complete ≠ ready, grade-change check and approval unknown. `two → too` and `Noor → Nor` fail exact line/name transcription; no segment was flagged unclear. |
| Noisy digital | “At Alpen, build 17 passed means tests finished, not release approval. Priya checks the rollback owner before release. I don't know whether it went out.” | All predeclared tested meaning preserved. |

[Typed readings/documents and bounds](artifacts/local-speech-20261111/summary.json),
[original-to-reading comparison](artifacts/local-speech-20261111/source-comparison.json), and
[successful run closeout](artifacts/local-speech-20261111/local-02/closeout.json) retain the result.
Originals remain in the previous study's artifact directory; their hashes are frozen in the new
authority and local receipts. Expected answers were not input to Whisper. Comparison is by the
coding assistant against the existing synthetic author expectations, not an independent employee
review. These are English TTS recordings and synthetic noise, not real employees or plant noise.

## Reproduce

From this worktree after `uv sync --locked --extra media-ingestion`:

```sh
PYTHONPATH=.:src .venv/bin/python scripts/qualify_media_reading.py --output /absolute/path/native-proof.json
PYTHONPATH=.:src .venv/bin/python scripts/prepare_local_speech.py --native-proof /absolute/path/native-proof.json --download
PYTHONPATH=.:src .venv/bin/python scripts/run_local_speech_probe.py --originals docs/reports/artifacts/media-cli-live-20261111 --native-proof /absolute/path/native-proof.json --output /absolute/path/fresh-run --authorize-local
```

A fresh run requires explicit local execution authority and a new directory; it never reopens a
closed run. Model files are downloaded once, about 486 MB total, and verified before local reads.
The [faster-whisper implementation](https://github.com/SYSTRAN/faster-whisper) and
[pinned converted model](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120)
are the sole speech backend, not a provider-selection abstraction.

## Remaining gaps and records

The strict source-fidelity core gate remains held: plant name/line precision and mixed-PDF live
fidelity are not qualified. Confidence is insufficient to certify a name, number or identity;
consequential ambiguities need the original recording and explicit clarification/correction.
Do not tune against the fixture's expected names or infer spelling from company context as fact.
No model-driven inquiry, company State update, Ask answer, real employee/phone capture, languages,
plant noise, Slack integration, browser or production operation was exercised here. The prior
Line 2 company-author semantic defect is separate and remains open. Production upload/worker/UI
and the rest of packets 1–7 remain downstream of the existing core gate.

Updated plan/current position/journey, recorded the local-backend choice in decisions, and added
the executable-decoder/real-confidence lesson. No TODO status changed: the user chose this local
stage; no new postponement agreement occurred. No public schema snapshot, SQL migration, frontend,
company author prompt or existing paused runtime changed.
