# Narrow mandatory review: paired small pilot

Result: faster, but the no-quality-degradation gate did not pass. Keep this experiment isolated;
do not replace the full demo's active policy. The candidate omitted a material cross-project
observation that the baseline retained. One pair cannot establish whether that difference repeats.

## Controlled comparison

Both arms cloned the same saved18-record pilot database (live-1e153c987846;23 existing State entries),
then processed the next18 source records through July8 and answered scheduled Q004. This reaches
36 records per clone; it is not a fresh36-record run. An empty-State18-record pilot would not test
mandatory review. Both arms use gpt-5.6-sol/medium,300-second deadlines,20-model/100-embedding caps,
and identical inputs. The original first18 records and their quality gaps were preserved.

Baseline code: c41bacea in the Learning repair checkout. Candidate branch: codex/narrow-review-pilot.
The first model requests differ only in instructions and required_state_review_entry_handles;
all23 State entries remain visible in both. Baseline requires23 review decisions; candidate requires
none for this new-source batch. Candidate still requires source-linked reviews and affected-existing
or referenced-close-only reviews; direct Object relevance alone no longer mandates KEEP. Optional
State remains writable within unchanged permissions. The experiment also explicitly discourages
ritual KEEP and abstention caused by unsupported optional context, so this tests the small combined
policy/instruction change rather than proving an isolated effect of the list alone.

## Measurements

| Metric | Baseline | Candidate |
| --- | ---: | ---: |
| Assimilation model seconds |155.706|96.158|
| Assimilation input tokens |35,201|34,226|
| Assimilation output tokens, including reasoning |4,738|2,893|
| Reasoning tokens within output |1,082|983|
| KEEP decisions |20|0|
| ADD / REVISE |4 /3|3 /4|
| QA model seconds |19.983|24.422|
| Total model seconds |175.689|120.580|
| Physical model calls |2|2|
| Embedding requests |20|20|
| Final active State entries |27|26|

Assimilation took38.2% less time and generated38.9% fewer output tokens. Total model time fell31.4%.
Both had zero cache hits, repairs, abstentions and timeouts, unchanged frozen runtime digests, and
call-free QA replay. QA made no Search calls. Learning was not run: two batches do not reach cadence.
Parallel execution and provider variance limit general latency claims.

## Semantic findings

Material candidate omission: S106 says Ilya used Ben's skew generator to find an allocation problem
in a different algorithm, with a plot pending and untrusted axis labels. Baseline adds a qualified
State entry recording this cross-project reuse. Candidate has no corresponding entry anywhere in
active State. This matters to the demo's explicit cross-project understanding objective. Evidence
remains stored; this is State coverage loss, not loss of source data or a proven QA retrieval failure.

Candidate improvement: explicitly revises Loom's Harbor eligibility to preserve that Luis had not
connected the adaptive flag and Farah prohibited enabling it based on exp12. Baseline retains the
older conditional/noncontractual eligibility but omits this new detail from State. Candidate also
repeats the collector-gap fact under the broad Harbor acceptance entry as well as its Lens entry,
adding unrelated detail to a compound answer.

Both retain the main exp12 qualifications:41% local compute on balanced synthetic data after warmup,
no ingest/network, no skewed Juniper or crash-recovery measurement, unmatched decode timing, warmup
mismatch, cache only suspected, Sara's alignment task. Both Q004 main conclusions are correct;
candidate QA omits the cache caveat while adding the Harbor flag restriction. Neither establishes
like-for-like speedup or an authorized release.

Both retain Anchor's added reset recipe and Hana's accepted receiving role for a future rerun,
without declaring recovery accepted; Quarry's unverified tier/command and unaccepted reviewer;
Tidal's invalid old-SDK check and pinned-example need; and the collector gap as missing input rather
than processing lag. No prior entry was deleted. Baseline leaves20 old versions unchanged and
revises3; candidate leaves19 unchanged and revises4. Deletion-policy uncertainty, conditional
Harbor targets and planned leave remain. Both omit S105's ARM runner scheduling detail from State.
The coffee joke is not promoted to an operational claim.

The frozen assessment, complete inputs/responses, receipts, final State exports and file hashes are
under artifacts/evaluation/narrow-review-paired-v1. Review was manual and nonblinded, against sources
and saved parent State, not an independent judge or exhaustive semantic benchmark. A single pair
cannot separate policy sensitivity from model sampling variance. It is enough to withhold adoption;
it does not prove broader mandatory review is always better.

## Engineering and lifecycle

11 focused tests pass: source-linked versus optional review, reconciliation scopes, support-only
exclusion, optional revision, hidden-entry protection and accountable repair. Ruff, focused mypy,
architecture and public-contract snapshot checks pass. Some fixture providers assumed mandatory
KEEP for every visible entry; adapt them to issued required handles, retaining the deliberately
invalid repair case. Initial test failures/import correction are not passing proof; final suite passes.

Modified selector, explanatory prompt and prompt/protocol versions; refreshed public default
snapshot. No schema/migration, State selection, write permission, identity, cadence or configuration
flag changes. No obsolete source version references remain under src/scripts. Preserve the baseline,
all old receipts and the candidate as a rejected-for-adoption experiment. No full-run policy changes
or merge were made. The full ingestion run and independently repaired Learning worker remain active.
