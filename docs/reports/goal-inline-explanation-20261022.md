# Inline Goal explanation and follow-up — 2026-10-22

Requirement: Explain more should feel like revealing the rest of the same Goal, and follow-ups,
selected passages and contributions should retain that reading context. A correctly wired modal
still violated this requirement.

## Affected paths and lifecycle

- GoalBrief now mounts GoalConversation inside Where things stand. Explain reveals the existing
  authorized cited assessment without a request or inference, while the summary remains visible.
  Retire the Goal overview/selection -> global Ask modal callback; App supplies canAsk instead.
- Reuse the existing cited-paragraph renderer as CitedAnswer for both inline and global answers,
  preserving citations, matched-question and coverage disclosure. No duplicate citation parser.
- Reuse useGoalDraft for private, Goal-version-scoped open state, transcript, selected quote and
  unsent follow-up. Collapse, source viewing and Goal navigation retain it during this authenticated
  app lifetime. No company content enters browser storage.
- Reuse native Ask submit/stream/resume/cancel with an optional local pending scope. The wire body,
  authorization, native journal, paid allowance and default global key are unchanged. Only opaque
  pending request IDs enter scoped session keys. React Query's existing mutation cache tracks an
  in-flight answer across unmount so returning to a Goal does not race an unadmitted POST with GET.
- Follow-ups append within the same section and carry bounded recent dialogue plus selected text
  through the existing untrusted reading-context contract. Enter sends, Shift+Enter adds a line;
  typing the next draft is possible while waiting. Retries recover the same interrupted native ID.
- The existing explicit contribution form appears inline; it preserves attributed native report
  custody and submission semantics. No fabricated company update was submitted for this proof.
- Only explicit passage selection focuses/positions the composer. Commit the quote layout before
  gently revealing the whole form; ordinary Explain and answer completion do not steal focus or
  scroll. Reduced-motion preference is respected.

Added GoalConversation, CitedAnswer and one stylesheet. Modified client/useAsk, GoalBrief/App and their
scoped tests. Global Ask and news-feed entry points remain valid existing surfaces. No backend,
provider, prompt, schema, migration, worker, package, configuration, native policy or company-data
change. No temporary compatibility flag, dual writer or alternate truth store. No database copies.
Historical builds, migrations, receipts and spent ledgers remain; no cleanup is deferred.

## Executed proof

Final browser/asset closure: passed on `e93f7734d7cd9bed852f84bdf38071b0b12c21b07756f3246996d4c91386a8b6` serving original5176.
Final TypeScript, production build and41 scoped UI/client checks pass. Fresh browser expansion
retains focus and shows cited paragraphs in the Goal; selection places the entire form within the
viewport, and its original source opens/closes successfully. Final served static hashes and native
reauthorized saved answer/source hashes pass, with no additional inference.

The first inline build passes 41 affected mounted/client tests, TypeScript and production build.
Mounted cases include two follow-ups/context, no-model reveal/no modal, collapse/Goal-return drafts,
pending ownership, same-ID interruption recovery, source return, selection and explicit feedback.
They prove frontend mechanics with the existing preview API, not model quality or production scale.

One real ERPC question, “In two sentences, why does this goal matter?”, completed in the inline UI
on build f926538b… using one physical Luna/xhigh call and one embedding. Native worker time was
29,657ms: prepare 1,445ms, synthesis 28,212ms, persist 3.5ms. The two cited paragraphs retain the
unverified incident attribution, Draft status, chart conflict and absent delivery proof; native
STR-4366 opens from the reply, then closes back to the retained next draft. This is one successful
live question, not a broad answer-quality campaign or a generation-latency improvement.

The real browser also exposed a selection-positioning failure that mounted focus assertions did
not detect: the focused input remained below the viewport. The first scroll ran before quoted
layout committed. A layout effect fixes ordering; positioning the complete form keeps send and
contribution controls visible. Intermediate manifests/screenshots preserve these findings. Final
browser geometry, scoped test/build, asset and read-only native replay/source receipts are recorded
under `/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-inline-reading-20261022-04`.
All1,419 nonaffected source files are byte-identical to the previous qualified
backend closure. Only explicit selection positioning changed after the live generation; its final
native saved-answer/source read and browser handoff are separately qualified without paid reruns.

Data uses the original database/OID 517453042. Both serving ledgers are reused; every old immutable
receipt remains exact and append-only events retain their exact old prefix. Settled usage advances
8 -> 9 model calls and 1 -> 2 embeddings. The inherited 361d8ac4 request remains pending, and no
paused campaign resumes. Graceful handoffs occur with no running Ask or reserved model input.

## Remaining limits

Generation still has provider latency (about 30s in this live case). Initial saved explanation
reveal requires no inference. Transcript/drafts are private app-lifetime state, with only pending
native requests recoverable across reload; this does not add a durable chat-history product.
Backend report processing was qualified previously and is unchanged; this frontend proof opens
its contribution form but does not invent an Alpen report or claim a new full Learning run.
TODO is unchanged: no new agreed deferral or compatibility-removal task was introduced.

Records: current/journey, the reading plan, this report, a material inline-reading decision and
a reusable UI-positioning lesson were updated. TODO is unchanged for the reasons above.
