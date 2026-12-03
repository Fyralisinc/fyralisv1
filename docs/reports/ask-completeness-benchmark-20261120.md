# Records-grounded Ask completeness benchmark — 2026-11-20

**Subsequent root-cause clarification:** supplied knowledge can be skipped entirely or cited with
its direct meaning omitted. Existing-index and higher-effort controls each still omit pinning;
neither is a reliable fix. Frozen scores below remain unchanged, but their source-curated
materiality is provisional: the bridge witness alone does not make that workstream mandatory
for every broad release overview. Qualification is specific to sol/medium, not every host model.
[Detailed trace, controls and smallest coherent next correction](ask-selection-root-cause-20261120.md).

Built and executed on `codex/multimodal-ingestion-20261111`. The frozen suite has five questions,
six samples and 23 source-witnessed facts. **Five of six answers preserve their required critical
meaning; the repeated Alpen overview omits reported pinning and bridge-status knowledge.**
Critical completeness therefore fails. This small executing-agent/source-curated benchmark is
not staff-validated ground truth, a reliability estimate or production/pilot qualification.

## What was added

- `fyralis_evaluation/ask_completeness_cases.json`: versioned questions, critical/detail criteria,
  materiality reasons, exact original-record witnesses, source hashes and fresh synthetic fixtures.
- `scripts/qualify_ask_completeness.py`: rerunnable preparation/native/model/assessment entry point
  reusing the existing native fixture interfaces, ProductAskHttpApp, CLI adapter, AskCalls budget,
  database custody/retirement and fresh-process model-disabled reader. No private helper-code import.
- `tests/product/test_ask_completeness_benchmark.py`: five focused checks for source provenance,
  exclusion of gold from product input, unassessed/omitted failures, independent length measurement,
  and foreign rubric/answer/excerpt rejection.

The existing runtime inventory adds this runner as `qualification_only`; all old roots/bindings
remain. Nineteen registry-fixture fingerprints are reviewed without removing old guarantees,
test bodies or assertions. [Preservation review](artifacts/ask-completeness-benchmark-20261120/preservation-review.json).
No product runtime, prompt, schema, model policy, State lifecycle, migration, worker, frontend,
reviewer, compatibility lane or production architecture changes. Existing dirty source work,
original records, closed ledgers, pauses and failed historical proof remain.

The first native preparation completed before the new runner was registered in the inventory.
The static gate exposed that missing classification; no model calls occurred. Its completed
native bundle is preserved and closed unspent. Registration and the static check are now part
of native admission, and a separate final bundle reran all native checks against the final source.
No failed/stale proof was used for model dispatch.

## Frozen study

Alpen retains the exact existing 549 originals, 67 complete selected Slack threads and 14 actual
normalized State answers. The repeated overview uses the saved broad question. Two new Alpen
questions test recovery/pinning and QA/upgrade distinctions through actual retrieval and Ask.
Marlow Cement and Vela Workspace are newly authored synthetic records, frozen before any model
output, covering alternate approval paths, conjunctions/exceptions, reported outcomes, corrections,
narrower decisions, misleading employee location context and pilot scope. They are not real
plant inputs or unseen real companies. No employee, live source or new Learning contact occurs.

Gold criteria and relevance judgments remain outside the actual product request. Only the
question and normal authorized records/State reach Ask. The native selector chooses its input;
the benchmark does not force all gold-relevant answers into the packet. Original-record text,
State and fixture hashes remain exact. Input/rubric/source/model pins precede all spending.
Raw dispatched schema bytes are captured without sorted-receipt reconstruction.

Critical meaning, useful detail, unsupported conclusions and length are separate results. The
executing agent explicitly annotates each fact against source and saved answer excerpts; there
is no reviewer model, extra contact or keyword-based semantic grader. Annotation validation
checks sample/rubric/answer identities and exact answer witnesses. These controls check evidence
custody, not the infallibility of semantic judgment. Optional details for one question can be
critical for another, as with the approximate batch quantity in the direct recovery question.

## Actual real-model result

| Sample | Critical facts | Words / target | Result |
| --- | ---: | ---: | --- |
| Alpen overview, first | 8/8 | 788 / 500 | Meaning retained; too long |
| Alpen overview, repeat | 6/8 | 498 / 500 | Omits reported pinning and bridge status |
| Alpen recovery/pinning | 5/5 | 197 / 250 | Critical meaning and length pass |
| Alpen QA/upgrade | 4/4 | 361 / 300 | Critical meaning retained; too long |
| Marlow Cement, fresh | 6/6 | 279 / 250 | Critical meaning retained; too long |
| Vela Workspace, fresh | 6/6 | 287 / 250 | Critical meaning retained; too long |

Overall: **35/37 critical fact checks retained**, five/six critical-complete samples, four/seven
detail checks retained and two/six length targets met. No unsupported claims were identified in
the source-based assessment. These are descriptive counts with repeated/shared evidence, not
independent trials or a statistical reliability estimate. Critical completeness is **false**;
supported-accuracy review is true for this sample; overall length acceptance is **false**.

The two overview inputs and order-preserving schemas are equal after normalizing native opaque
reference labels. Both receive all 14 State answers. The longer answer selects the pinning and
bridge versions; the repeat selects neither. This particular failure is omission of whole
available answers, rather than loss during save or cold reading. Earlier cited-but-compressed
failures remain separate evidence; the benchmark does not collapse them into one hidden cause.
[Exact selection trace](artifacts/ask-completeness-benchmark-20261120/selection.json).

All six answers complete through actual HTTP Ask, native admission, canonical save, immediate
read and fresh-process model-disabled reading. Raw authored fields equal emitted text exactly;
sources and State remain unchanged. No protocol retry, Search, semantic coaching or prompt
tuning occurs in the live run. Native proof separately demonstrates expected reference-error
feedback and successful explicit correction; scripted semantics do not establish model quality.

One fresh allowance permits six CLI contacts, a five-minute dispatch window, a 200k reported
input-token stop threshold, 5 MB input and 120 seconds/contact, with `gpt-6-sol` medium. Actual:
**six settled contacts, 170,740 reported input tokens, 159.9 seconds**; zero unknown/in-flight
usage. Missing/failed/stale/foreign native proof and missing/false/foreign authority deny dispatch
before spending. The allowance is closed and re-entry is denied. All nine owned native/live
fixture databases are absent after exact OID/client/custody/retirement checks. No original company
database is copied or modified; no owned database from this study remains.

[Execution/source/custody receipt](artifacts/ask-completeness-benchmark-20261120/execution.json),
[per-sample metrics](artifacts/ask-completeness-benchmark-20261120/metrics.json),
[source-based annotations](artifacts/ask-completeness-benchmark-20261120/assessment.json),
[actual saved answers](artifacts/ask-completeness-benchmark-20261120/answers.json).

## Rerun

From this worktree, use a fresh output directory and the existing private Alpen fixture:

```sh
PYTHONPATH=src:. .venv/bin/python scripts/qualify_ask_completeness.py \
  --output .fyralis-local/ask-completeness-new-run --prepare \
  --alpen-records .fyralis-local/ask-composition-direct-20261120/cases.json
PYTHONPATH=src:. .venv/bin/python scripts/qualify_ask_completeness.py \
  --output .fyralis-local/ask-completeness-new-run --native
```

Paid `--live` additionally requires an exact fresh `authority.json` matching the prepared source
signature and bounded allowance, recorded under actual user authority. Native success never
grants that authority or reopens a closed ledger. `--live` exports an unassessed template; fill
source-based annotations before `--score <assessment.json>`. Score reports critical-completeness,
accuracy and length booleans independently; a successful scoring command is not a passing
semantic result. Acceptance requires the relevant metric booleans, not merely command completion.

The full private frozen inputs, CLI requests/responses, raw schemas, source gates, negative
admission checks, native correction/cold results and retired-database custody remain in
`.fyralis-local/ask-completeness-benchmark-20261120/`. The current final bundle is `final/`.
Scoped Ruff/format, static preservation and five focused contract checks pass; no unrelated
application suite or browser qualification is claimed.

The next product-quality gap is consistent material answer selection for broad questions.
This benchmark measures that gap; it does not repair it or establish complete company knowledge.
Employee usefulness, source freshness/permissions in real operation, fresh Learning and physical
plant/device behavior remain outside this Ask-only study. No deployment, commit or push.
