# Learning10 rejected/unavailable reads: root cause — 2026-10-30

The nine failed operations used legitimate references Fyralis had already shown. They were
not nine missing records or nine model-invented IDs. The interface conflates bounded working
context, permission to read, question-specific support eligibility, and discovery allowance.
Native Goal instructions also demand original-source verification more broadly than the
existing State-first core. These contracts create read work and then make some of it impossible.

This is a read-only investigation of the saved Learning192→256 run, not an implemented fix,
new model qualification, or comprehensive audit of every reader. No inference/company API call,
runtime change, database copy, canonical write, continuation, allowance or pause change occurred.

## Requirement and affected path

A reference delivered to the model must remain resolvable under fresh permission, version and
resource checks. Reranking a prompt must not silently revoke access. Being readable does not
automatically make a record admissible evidence for an arbitrary question. Known-ID loading and
discovery Search must have distinct purposes while retaining overall budgets.

Affected chain: Discovery/frontier and Goal State producers → global handles/source leads →
bounded working-context selection → native read tools → exact reader/authorizer → question
support admission and feedback. Inspected owners include `learning_material.py`,
`learning_handles.py`, `question_quotes.py`, `codex_cli.py`, semantic `runtime.py` and
`scientific_learning.py`, PostgreSQL retrieval, answering reauthorization and Goal wiring.

## What the nine operations actually needed

| Operations | Information need | Actual failure |
| --- | --- | --- |
| Two identical Learning batches | Compare Rust-cache intent with implementation, repository separation and cross-project responsibility | One of six IDs, S24, was delivered in Discovery but absent from this question's eligible material. The reader rejected the entire batch, with no offending-ID feedback. |
| Four Goal reads, ordinals38–41 | Inspect STR-4399 alert-fix/progress sources already linked from a State answer | Search reranked the State answer out of the working view. Exact references previously advertised became “unissued,” before fresh authorization ran. |
| Three Goal reads, ordinals37/42/43 | Open STR-4077 monitoring evidence and two senior-SRE role transcript sections | References were still advertised, but unloaded bodies required the Search acquisition path. Both Search rounds had been used, so known-source reads returned unavailable. |

The per-source IDs, actual wire issuance and native results are in
`artifacts/learning-read-failures-investigation-20261030/{case-matrix,actual-wire-issuance-proof,native-probe}.json`.

### Why Learning asked for S24

The hypothesis explicitly compared shared Rust-cache intent with delivered work and ownership.
S24 described a July21 recommendation to split repositories to speed work, keep testnet fixes in
the existing repository and place new features in a new repository. It was a reasonable
comparison lead, not proof the split actually happened. Its full statement was already in
Discovery's frontier, within the observed-through256 snapshot. The host also credits frontier
entries as read at contact start (`codex_cli.py:4009`).

However, `learning_material.read_material` permits only the selected question's current entry
map. S24 was globally issued but outside that map; the underlying State-version authorizer
accepts it under the same principal and snapshot. Five other IDs were valid. S82 had already
been read successfully. Four other indexed entries genuinely needed bodies. Thus this mixed
request included both useful new selective reading and redundant rereading of delivered content.

One outside-question ID rejected all six, with “Read only entry versions issued to this
question.” The model repeated the batch once, then removed both S24 and the also-valid S82.
The failure is not evidence that every read was necessary, or that cross-question support should
be accepted without admission. There is no direct exact reopen for this known Discovery version;
an eligible same-owner history anchor or another Search is a possible, unnecessarily indirect
route. Current tests deliberately preserve this read/admission conflation.

### Concrete Goal example: alert progress

After Search25, Fyralis showed a qualified STR-4399 State answer and nine original references.
The answer included September15 reported FIRING/RESOLVED delivery tests across all three
clusters, mainnet destination and counter progress. This establishes reported test delivery,
not complete real-incident coverage, staffing or operational readiness.

Search31 explicitly pursued later alert progress and SRE ownership. The working-context packer
then dropped that State answer under its bounded routing selection. Reads38–41 used the exact
first four references from its earlier source list. All four were rejected before the actual
authorizer ran. They are September9/10/14 records; the model did not attempt the September15
source itself. Diagnostic exact reading of all nine later confirmed that source's reported
three-cluster test delivery. One later-support pointer was still advertised by a different State
lead but would face the same exhausted acquisition quota if opened.

The final answer omitted the later test confirmation and retained incomplete verification. This
shows lost usable context and a source-access defect; it does not prove the counterfactual model
answer, or that the remaining staffing/incident-coverage questions were answered by these records.

### Why original reads arose at all

The same Goal packet says to use qualified current State first and that raw retrieval omissions
do not negate issued State facts. The semantic core explicitly exempts routine Goal Gap from
mandatory evidence Search; existing handle support includes State provenance. Genuine pending
support review, scoped capability inference, conflict, exact quotation or source-audit requests
still require their specified original checks.

But the native Goal packet additionally says: “Read every original used in factual segments or
structured Gap/Next/outcome/condition/intervention/review grounding through read_goal_source.”
Its lead policy also directs checking dated progress against originals. This broad raw-first
instruction adds re-verification work for facts already available as qualified State. All saved
Goal answer segments use empty `state_entry_version_ids`, relying on raw-source grounding.
The completion guard itself only enforces source reads for loaded available originals, so the
instruction and mechanical support paths are also inconsistent.

For the three unavailable calls, opening a known reference goes through acquisition with an
`evidence:h_...` question and requires `SEARCH_MEMORY`. Zero remaining Search rounds therefore
blocks exact loading even though other tool/time allowances remain. “Keep its content as a gap”
misrepresents a host access limitation as potentially missing company knowledge.

Source-lead `read_original_references`/`unread_original_references` labels additionally describe
loaded versus unloaded originals, not necessarily completed model reads. This vocabulary is a
secondary contract defect, not independently proven to cause the nine requests.

## Executed proof

* Reconstructed the initial Goal request/context, all three saved attempt digests and both
  Search result digests exactly from the retained head, using server-enforced read-only data and
  a journal that rejects writes. See `reconstruction.json`.
* Verified actual CLI structured-content issuance for each of the seven Goal IDs, rather than
  merely inferring issuance from database membership. See `actual-wire-issuance-proof.json`.
* Replayed all seven calls through the actual native MCP SDK boundary: identical four rejected
  and three unavailable results, with zero calls to fresh original authorization. No model.
* Used existing `hydrate_evidence_handles` and the real Goal original reauthorizer to open all
  seven under the same principal and snapshot: zero Search, all authorized,0.614s warm scoped
  probe. Separately opened and authorized all nine STR-4399 originals. This is not complete
  workflow latency proof. See `native-probe.json` and `alert-chain-originals.json`.
* Reproduced the Learning batch rejection, identified S24 as the sole outside-question version,
  proved the other five readable together, S82 previously read, and S24 authorized at256.
* Compared current/frozen read owners: eight whole modules identical; two modules have unrelated
  workflow-authoring/answer-receipt changes, while affected read-owner functions are identical.
  These defects remain active; this is not evidence of an omitted merge fix.
* Preservation: all1824 frozen files, saved usage/allowance, Goal journal rows and checkpoint256
  unchanged; existing physical call remains one. All database queries were read-only. This is a
  scoped preservation check, not a repeated full143-table fingerprint. See `preservation.json`.

The first probe comparison failed on a local capture's missing `continuation:null`; the corrected
comparison uses the actual CLI native structured content. Both logs remain. No runtime was
changed to make the reproduction pass.

## Why earlier audits missed this

The September retained-State repair addressed the same presentation-versus-addressability
failure in shared assimilation. Its recorded scope explicitly excluded ordinary Goal routing;
bounded Goal routing still discards retained State handles. Copying its keep-all-bodies budget
into Goal would risk restoring context bloat; stable reference access is the requirement.

Existing Goal continuity tests prove already-read originals remain reusable, not that an unloaded
pointer from a now-deselected State answer remains openable. The source-acquisition pagination
test manually adds a Search round to a zero-round request before proving success. Learning's
cross-question test expects known global versions to reject until Search. Scripted authors tend
to select current cards, avoiding references real models remember from Discovery or earlier turns.

The gap is a missing lifetime requirement and positive workflow test across producers and read
consumers, compounded by tests treating scope rejection as correctness. More rejection cases or
another paid run would not repair that coverage model.

## Smallest corrective direction, not implemented

1. Align native Goal instructions with the existing qualified-State support route. Preserve
   mandatory original checks for actual missing detail, conflicts, support-review flags,
   scoped inferences and explicit source audits.
2. Keep already-issued references addressable after reranking without retaining all bodies.
   Use existing exact readers and fresh ACL/snapshot/version checks. Bind acquired support into
   existing question context/journal before citation admission; readability is not blanket proof.
3. Separate exact known-ID loading from exploratory Search rounds while charging existing total
   tool/time/bytes/token limits. Do not raise allowances or silently bypass evidence admission.
4. Separate Learning exploratory readability from question support eligibility and report the
   precise offending reference. Reuse already delivered material instead of ritual rereads.
5. Before inference, add small native successes for Discovery-known cross-question reads,
   deselected unloaded pointers, zero-Search exact reads and explicit correction through
   publication/cold replay. Retain negative permission-withdrawal and stale-version checks.

No new cache framework, registry, reviewer or service is needed to demonstrate the core behavior.
Correction/publication/replay under the proposed changes, future error incidence,2M-token cost,
full latency and semantic completeness remain unproven. No implementation decision or explicit
deferral agreement was made, so Decisions/TODO need no new entry. Current/Journey/Learnings and
this versioned report record the investigation without changing canonical data or failed output.
