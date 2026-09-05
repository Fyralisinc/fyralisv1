# Live demo qualification — 2026-09-02

## Outcome and proof boundary

The local visual demo now invokes the existing real Fyralis assimilation and grounded
answering/Search paths. One fresh 20-signal batch committed 24 active State entries;
one question used Search and returned two cited answer segments. Three physical
model calls were used out of the frozen six-call allowance. Learning was absent.
No second assimilation batch or automatic 200-signal run was performed.

The first batch exposed a new viewer-only serialization bug after the real State
transaction had committed. That bug was repaired, the completed checkpoint was
attached without another model call, and the live question succeeded afterward.
The failed action receipt remains immutable; it has not been relabelled successful.

This is a local, synthetic, single-user integration proof, not complete semantic
coverage, production readiness, live source onboarding, Learning, or full
source-to-recovery system qualification. The original 200-signal result remains
available only as an explicitly selected recorded reference.

## Identity and retained evidence

- Worktree: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-recorded-run-demo`
- Branch: `codex/recorded-run-demo`; no merge or push.
- Base semantic runtime: `5d4d24c26bed374db4aa3ee89c90409ecf590e51`.
- Initial live integration: `f3812de62cc53e0a4da4955389a955c941a5ad72`.
- Viewer repair/completed-checkpoint attach: `30b1f7cca383177293a29a279ea32791eeb9190a`.
- Runtime digest: `e3b05ff6705dc40c231c08fc819cd9d0d2fc0fb7f9a9c30deb1eeb7bf660e7fd`.
- Session: `live-b29b1fa378314875b74373758b766800`.
- New local database: `fyralis_demo_live_c2ac7fadd7db`.
- Artifacts: `.demo-runs/live-b29b1fa378314875b74373758b766800/` in this worktree.
- Provider: existing `CodexCliProvider`, `gpt-5.6-sol`, medium reasoning, 480-second
  provider deadline; existing `EvaluationOnlyModelAdapter`, shared six-call limit.

`authorization.json` pins the source input hashes, original cap, runtime and initial
demo implementation hashes. `semantic-model-calls.jsonl`, `model-responses.jsonl`,
`provider-progress.jsonl`, `events.jsonl`, `state.json`, database exports and per-action
receipts are retained. Raw responses are not served to the browser.

| Action | Physical calls | Wall time | Result |
|---|---:|---:|---|
| Create isolated session | 0 | 0.470 s | Existing migrations and composition, no model invocation |
| Assimilate signals 1–20 | 1 | 95.158 s to failed display receipt | Real assimilation committed; display projection failed afterward |
| Attach completed checkpoint | 0 | Provider-free | Same database, cursor and allowance; 24 persisted entries displayed |
| Ask one source-grounded question | 2 | 30.286 s | Search followed by final answer; knowledge unchanged |

The assimilation provider call took 69.084 seconds. Question provider calls took
14.346 seconds (Search request) and 13.450 seconds (finalization). These are recorded
provider latencies, not synthetic playback intervals. The adapter's token counts
are estimates; this report makes no pricing or billed-token claim.

## What the model and runtime actually did

The existing CompanyYear native path normalized twenty source records, appended
twenty Evidence items, created eighty bindings with zero unresolved or ambiguous
bindings, and completed one atomic workflow batch of twenty. State-only write
authority and Search were enabled; Learning models were not supplied.

The batch persisted 24 ADD operations: two State entries for each of eight Projects
and eight Vendor BF83C1 entries. Nine of the 54 Objects mentioned in these source
records acquired State. The display was reconstructed from the committed effects'
active-version sets, not proposed model actions or paraphrased summaries.

Project DB260B's status was dated and awaiting approval. Its rollback-owner fact
remained historical-at-entry: it entered review without an assigned owner. Vendor
operation facts appeared in this fresh run but were missing in the recorded 200-signal
reference. This is run-to-run variation, **not evidence that the earlier coverage
limitation has been generally fixed**. No prompt or semantic-runtime code changed.
Only the first twenty records were processed, so this run does not qualify later
revisions, SUPPORT/CLOSE, long-history scaling or 200-signal coverage.

The single question was:

> Quote the original source record about Project DB260B’s release-readiness review
> and explain its current status. Cite the evidence.

It used the existing answering service against the live database. The first model
response requested Search; the second released a source quotation and a dated
status explanation. Both cited Evidence `ev_2ad13e6871d0fc8a38dbe25f329d169e`, source
signal 3. The browser citation opened that exact Datadog record. The answer explicitly
avoided claiming that the 2022 dated status establishes the project's status today.
Existing retrieval coverage warnings were retained rather than hidden by the UI.

The complete exported Evidence, Object, Memory and Object-local State content had
the same before/after question digest:
`3eaea34a02ce014103b336083ee27ede53a249063bba4a78cc6ee813dd1c923d`.
Question journal writes are intentionally excluded; this is stronger than comparing
row counts alone. The question receipt says `replayed=false`, two semantic calls,
one Search, and signal frontier 20.

## Display failure, cause and repair

`EvaluationCallRecord` is a dataclass, but its nested `UsageAccounting` is a typed
model, not a dict. The new live projector called `dataclasses.asdict()` and then
passed its result to the recording projector, which indexed `call['usage']` as
serialized JSON. Thus it raised `TypeError: 'UsageAccounting' object is not
subscriptable`. Native ingestion, the model call and trusted State admission had
already completed; there was no semantic timeout or failed model response.

Earlier projection tests used already-serialized dictionaries, so they missed this
live boundary. The repair reads the existing durable model-call JSON emitted by
`append_model_call_record`; no new serialization abstraction was introduced. A new
regression uses the real call-record and UsageAccounting types, then verifies
latency/count projection and exclusion of question calls from assimilation totals.

Because the batch was already committed, rerunning it was unnecessary. A small
operator-only `--resume-session` option reuses saved state, the existing call-record
loader and the adapter's prior-record allowance. It requires matching input/runtime
identity, unchanged original call limit, completed provider accounting and a fully
persisted twenty-signal checkpoint. It does not implement recovery of interrupted
provider work, automatic retries or a resume UI. Historical failed receipts and
request identities remain retained; a new attach receipt records zero extra calls.

Important receipt digests:

- Failed display action `8862e070-20cb-4623-a689-df031bc241d9.json`:
  `01c2fb64cea19c2318c4daadae0406857c9a24de0a8d8cb1ca059232cfcb49fd`.
- Restore `restore-27055607ba684783a4ac0d9937f584ff.json`:
  `c89981099607b79feea6415e7b2de6a07972f5a4760a345561966d3759242fcf`.
- Question `89aec357-ab6f-4738-8213-5077c7e2e8b1.json`:
  `0ed3b94c9b022ea13c1bde36abb10e8f6809e1bd640bacb95ffb32570f5069c8`.

All four action/restore receipt digests (including session creation) were verified
at closeout, as were original source input and recording hashes.

## Validation, lifecycle and handoff

Forty-eight focused Python tests and six JavaScript view tests pass. Scoped Ruff,
format, mypy and diff checks pass. Browser verification covered live session start,
pending controls, real State display, grounded answer/citation navigation and
switching between live and recorded data. No browser errors/warnings were observed.
No complete repository suite or additional live qualification was run.

Added the thin local live controller and focused tests. Modified the existing local
server/UI, README, plan and meaningful learning records. Superseded unconditional
read-only labels only in live mode; explicitly preserved reference playback. Removed
the faulty ad-hoc call conversion. No production source, prompt, contracts, schema,
migrations, dependency, connector or hosted service changed. No old artifacts or
databases were deleted. A resume UI, arbitrary source onboarding and automated
cleanup remain outside scope; there are no temporary dual-write or compatibility paths.

The original dirty implementation checkout remains unchanged. Its status fingerprint
is `f98d7c1411374c7ae8640b94cd745e8a6a6b9e4df408430b66eb93d0344b2248`;
its binary-diff fingerprint is
`492ae43f878d043dd9f489d95a84a909adce841147e8d63b48eae8b55a2a47e7`.
The original 200-signal database was never opened for writes by this demo.

The running page is `http://127.0.0.1:8765/`, in Live system mode. It has twenty
processed signals, the saved real answer and **three calls remaining**. Nothing
else runs automatically. Subsequent user clicks consume this same remaining cap.
See `demo/README.md` for start/attach instructions. Preserve `.demo-runs/` and the
new database if the user wants to keep this session's evidence.
