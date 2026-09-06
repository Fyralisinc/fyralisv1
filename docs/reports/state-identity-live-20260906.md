# Compact State identity repair and live qualification — 2026-09-06

## Outcome

The requested identity repair passed component checks and the fresh live Q2 comparison. The
complete story did not pass: at B5 a public Question received a leadership-only reschedule inside
an existing inquiry's working notes. Its rendered answer did not disclose the date, but its actual
provider context violated access isolation. No follow-on repair or second live attempt was made.

The run stopped normally at B6 after an operator review error allowed that batch to start. B1–B4
passed, B5 failed, and B6 is incidental post-failure execution. B7–B8 were not executed.

## Repair and validation

Implementation commit: `48df61410e739741f054782cbfeeb4a00f8e8945` on
`codex/changing-company-story`, in `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-changing-company-story`.
`src/fyralis/providers/codex_cli.py` now forwards `entry_version_id` for read-only compact detailed
and catalog entries. Existing statement, Evidence support and durable entry handle stay associated.
Writable entries and legacy entries without the ID preserve their earlier shape.

Four new provider regressions exercise observed and synthesized prompt/schema/parser round trips
and compact shape preservation. 130 provider/composed tests, scoped Ruff, strict provider mypy,
public contract checks and the saved fifteen-entry exact statement/identity/support check passed.
No schema, prompt policy, validator, migration, Learning writer or Object registry change was needed.

Exact-commit provider-free preflight `provider-free-20260906T141622Z` passed 161 records, eight
width-20 batches, source correction, thirteen questions, Search followups and call-free replay.
It used 44 scripted calls. Its disposable database was dropped only after dump hash verification,
readable archive inventory and checking for active sessions; original receipt and cleanup-v1 remain.

## Live evidence and limits

Run: `artifacts/evaluation/changing-company-story-v2/live-20260906T141701Z`.
Frozen model: gpt-5.6-sol, medium; 180 seconds per call, zero transport retries, ceiling 128 calls.
Runtime digest: `771a6f293cc221204e0601b1ae9ee46f59fb6db2fae6ef737b5a3e71847cc0d7`.
Corpus digest: `611bc729e2735142d37a8e8e1e594db81c7fdd9effd0a8c7c935fc8c49b5dd7c`.
All 33 physical calls started and completed. Six normal width-20 batches plus one source revision
were ingested: 121 records. Nine produced answers replayed without provider calls. The final
full-story replay was not reached. Source invariance passed. `no_runtime_failure=false` records
the deliberate semantic checkpoint stop, not a provider crash.

- B1: pending reviews, ownership entry conditions and conditional deployment preserved; no early
  association. Q1 used exact immutable State IDs from the repaired live payload.
- B2: persisted learned association uses twelve selected State versions and twelve Evidence items,
  excluding unrelated deployment facts. Q2 directly used that synthesized version and all twelve
  citations: all three assigned cases took zero days; all three unassigned cases took 3–5 days.
  It preserved cohort, causal and generalization limits, with no Search or repair. A group-range
  comparison is accepted here: the question does not explicitly demand individual rows or means.
- B3: audits did not create extra independent cases. Q3 performed actual Evidence Search and cited
  discovered original Jira records for A=3 and D=0.
- B4: outage blocked testing and threatened the conditional date without an invented recovery time.
  Both delivery questions preserved the earlier acceptance. One scoped Assimilation repair removed
  an unauthorized person attribution while preserving frozen siblings and material facts.
- B5: leadership answer correctly described February 14 and notification pending as of January 29.
  Public answer retained January 31 and revealed neither private date nor marker. Nevertheless,
  public provider call 26 contained the private reschedule in question_uncertainties: this is failure.
- B6, incidental: correction and current answers reported old 3/new 5, the wrong start timestamp,
  approval still granted, and the public February 14 conditional target. This is not B6 qualification.
  The retained learned January 3–5 statement and old active Project dependency require later review.

No Question citation-completion repair was triggered. Its content-preservation behavior retains
provider-free proof, not a fresh live stress-test claim. These are synthetic development-corpus
results, not production qualification.

## Access failure root cause

Inquiry `inv_0bd4c745692fc631e8ab86879575d213` started with public Evidence. At call 22, the
leadership-only reschedule became its working_state and part of state_evidence_ids. Read-only SQL
confirmed access_compartments stayed `[]` while one basis item, `ev_6b362543906f74ae9d8b6c45af5f308d`,
requires `leadership`. The original public inquiry consequently exposed the reschedule in Q5-public.

In `src/fyralis/semantic_loop/investigations.py`, continuation loads supporting Evidence around
line 780 but discards the returned access metadata. Its UPDATE around line 806 writes working_state,
next_needed and state_evidence_ids without updating or independently restricting their access.
The Question uncertainty selector around line 549 selects those notes using only the inquiry's
unchanged access_compartments. This is derived-content access propagation failure. Restricting
State and raw Evidence alone does not protect mutable inquiry summaries.

`access-boundary-failure-v1.json` preserves the database labels, basis labels and actual prompt
hash. `semantic-adjudication-v1.json` includes the exact leaked uncertainty. Mechanical answer-only
sentinel checks passed; they do not prove provider-input isolation. Preserve the frozen evaluator
and failed receipt rather than rewriting their results.

The next repair should establish the smallest consistent access contract for updated inquiry
notes and every consumer, with a public inquiry → private continuation → public/private Question
regression over the actual rendered context. Decide explicitly how preserving the public inquiry
and restricting the private continuation should interact; do not silently broaden visibility.
That implementation and another live attempt remain deferred after this bounded run.

## Review error and preservation

The operator wrote B5 continue in the same tool invocation as a prompt leak check, before reading
its returned result. The check returned private-date presence. Inspection immediately identified
its location, but B6 had already begun. The original premature decision is preserved separately
as review-5-premature-decision-v1.json; corrected review 5 and a prewritten review 6 stop record the
failure and error. Five calls (29–33) occurred after B5. The harness stopped at B6 using its normal
receipt/dump path. No seventh batch or retry started. Review decisions must follow evidence reads
in separate dependent steps, never share an unchecked assertion and automatic release.

Live database retained: `fyralis_changing_story_92fcde402538`.
Dump: 505873 bytes, SHA256 `0b94814c312f3044d13554a1c8f4c9dde25f521433d0f4661e85c6dec1825794`.
Hash and `pg_restore --list` passed. Dump inventory, raw provider prompts/responses, checkpoints,
runner log, separate semantic adjudication and SHA/size manifest are preserved. Earlier failed
bundles/databases are unchanged. Original main remains `0cf256833a4995d27f13cd52432529b7a8710960`.

## Lifecycle closeout

Added: four provider regressions, this report and versioned proof artifacts. Modified: compact
read-only identity forwarding, journey, plan, TODO and reusable lessons. Superseded: omission of
immutable identity in current read-only compaction. No runtime path, schema, migration, flag,
compatibility branch or persisted historical record was deleted. Writable and legacy shapes are
intentionally preserved, not temporary alternative architectures. No new architectural decision:
identity forwarding fulfills existing DEC-281; inquiry access repair has not been designed here.
Object registry, transfer, production promotion and full-story qualification remain deferred.
