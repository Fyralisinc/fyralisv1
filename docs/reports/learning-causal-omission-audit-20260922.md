# Causal explanation omission: recorded native-run audit

2026-09-22. Read-only diagnosis of the source-scope qualification's history run. No new model
calls, prompt changes, runtime changes, or new subsystem. Original receipts remain intact.

## Finding

The system preserved an action and a later successful configuration but omitted the dependency
that explains why the action was necessary. This is observable selection of an incomplete working
account, already visible in the next search rationale—not a loss introduced by publication.
The available trace does not establish the model's internal reason for that selection.

The relevant distinction is between three compatible parts of the shutdown:

| Part | Source-grounded explanation | Final account |
| --- | --- | --- |
| Make shutdown hold now | FDB operator still desired 18 pods; unschedulable pods caused the autoscaler to recreate three nodes; pausing reconciliation removed this demand | Pausing FDB and `skip=true` mentioned; demand/recreation dependency omitted |
| Keep shutdown durable | Manual edits could be undone by sync; later chart/values changes declared the parked state in git | Preserved, connected to STR-4411 |
| Keep restoration affordable | Preserve storage and network identities pending future use/deletion decisions | Retention and future-use uncertainty preserved; not a complete account of every cost |

These are complementary conditions, not rival explanations. The omitted dependency changes a
repeatability decision: copying the node-count change without removing workload demand can undo
the shutdown immediately, even before any later git synchronization. Preserving the sync warning
does not cover that failure mode. This judgment does not depend on mentioning an exact number or
technical keyword; an equivalent explanation of demand recreating capacity would suffice.

## Trace and eliminated boundaries

Private run: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-source-scope-20260922-01/history/shutdown/`.
[Machine-readable trace](../../artifacts/learning-causal-omission-audit-20260922/trace.json) records
hashes, ordinals and State-read dimensions.

1. Tool 3 returned the complete 2,005-character controller comment ending `a2277ebd...db1668`.
   The exact body is present in both the server journal and completed native client's tool result,
   not merely in a database record or retrieval candidate. Its causal paragraph explicitly says
   node groups would not hold because controller demand led the autoscaler to rebuild capacity.
   Later in the same comment, a separate paragraph describes GitOps drift. This is not a missing
   source or shortened-body explanation of the failure. Client payload presence cannot reveal
   what the model attended to internally.
2. Tool 4 unnecessarily prepared the same question again. Tools 5–9 then read 30 State versions.
   Examples include unstaking timelocks, fixed-term loan tradability, a hiring update, employee
   assignment and bridge parameter definitions. Some other reads concern infrastructure; this
   audit does not claim every intervening read was irrelevant. Read statements match their issued
   index dimensions: zero mismatches across all 48 State reads in the run. No handle remapping
   defect was found. None of those 48 State statements contains the explicit controller episode;
   the source account was available as original Evidence.
3. Tool 10 contains the next observable model-authored working rationale. It develops deliberate
   retention versus case-specific cleanup, treats sync fragility as the strongest exception,
   and follows STR-4411. It does not articulate controller demand causing capacity recreation.
   The omission therefore predates the final checkpoint. It is not evidence that an internally
   understood mechanism was definitely forgotten; there is no recorded prior articulation of it.
4. Tool 12 incorporates STR-4411's durable configuration and asks about future storage disposition
   and independent application. Again the controller mechanism is absent from the rationale.
5. Tool 14's checkpoint mentions paused FDB and later git-declared `skip=true`, but omits why
   these stop capacity recreation. Its uncertainty remains centered on retention policy and
   later Testing II/storage disposition.
6. Publication instructions arrive after that checkpoint. The checkpoint survives exactly in
   conversation context and inquiry materiality. Rejection of the first publication attempt was
   about inquiry novelty review, not controller content. Neither admission nor persistence
   removed this mechanism from an otherwise complete checkpoint.

## Prompt and task audit

The exact recorded prompt already asks for cross-time connections, materially different
mechanisms, consequential unexplained observations, source-grounded working explanations and a
full checkpoint before publication. It explicitly permits raw Evidence to revise the explanation
before State admission. Therefore “the prompt forgot to ask for depth” and “raw Evidence was
forbidden in the explanation” are not supported descriptions of the implementation.

However, most repeated comparisons concern ranking competing accounts. The preselected question
asks whether compute-first/state-later retention is a repeatable practice or case-specific. The
model's three rationales keep organizing their evidence around precisely that comparison. A
controller prerequisite is important for the task's declared repeatability purpose, but does not
necessarily discriminate deliberate retention from case-specific retention: either can require
removing controller demand. This makes narrow hypothesis discrimination a plausible explanation
of what received priority. The trace demonstrates the priority, not that prompt wording caused it.

The instruction to follow the “most consequential exception or warning” was acted on through the
sync warning and its later repair. It does not prove that every complementary operating condition
was considered. Conversely, preserving inquiry identity does not forbid a richer explanation:
the prompt expressly says the initial question is not a boundary on understanding. Do not call
these instructions a proven contradiction.

The task also directs relevant reads rather than every indexed entry and says not to prepare an
already prepared question again. The broad intervening reads violate the intended selective use
of context in spirit; their dimensions offer little reason to inspect many of them for this
shutdown question. That behavior is a second concrete observation. Attention dilution from it
remains an untested hypothesis, not proof of overload, compaction, or a context limit.

## What the investigation establishes—and does not

Established: complete causal evidence reached the native tool response; the next external working
account omitted its operational dependency; later accounts retained the setting but not the
reason; persistence faithfully preserved that incomplete account. Accurate source-scope selection
is now insufficient to explain or repair this remaining failure.

Not established: whether the dominant cause is hypothesis framing, intervening irrelevant material,
attention to summaries, ordinary model variability, or another interaction. No saved trace gives
access to that hidden causal attribution. The prompt's admission framing could still influence
earlier behavior, but late publication processing did not physically remove the content.

Prior results limit remedy choices. The [mechanism-preservation trial](learning-mechanism-preservation-20260921.md)
already added generic failure/mechanism/intervention guidance and failed this depth gate. The
[purpose contrast](learning-purpose-boundary-20260921.md) did not establish a repeatable advantage.
Do not rebrand either as a new solution. Reconstruction remains rejected for lack of comparative
advantage. A deterministic check for specific words would test the known answer, not understanding.

## Smallest next diagnostic

The newly observed intervening read behavior provides a separable variable: source-to-explanation
context selection. Before another native repair, a bounded diagnostic could hold the task,
controller evidence, other relevant evidence and explanation instructions constant while removing
only independently identified off-topic State bodies from a recorded continuation. This would test
whether that material affects preservation of the operational dependency. It must be labeled a
reconstructed continuation, not an internal-session fork or native production proof, and needs
predeclared exclusions and unchanged source evidence so the desired answer is not injected by
curation. A positive result would still require native confirmation; a negative result would rule
out that particular context reduction as a sufficient remedy. No such model test was run here.

The immediate conclusion is narrower: investigate selection of relevant evidence and preservation
of complementary prerequisites, rather than retrieval availability, serialization or publication.
Do not add another stage or claim an isolated root cause from this audit.

Records: added this report and trace; updated current/journey. Runtime, contracts, schemas,
migrations, configuration and tests unchanged. Decisions, TODO and learnings unchanged: no new
architecture adopted, explicit deferral agreed, or causal remedy established. Historical artifacts
were preserved, with nothing superseded or deleted.
