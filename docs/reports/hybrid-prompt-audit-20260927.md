# Hybrid prompt: instruction audit and simplification candidate

2026-09-27. Audited the exact executed hybrid request and its producers, schemas,
registered tools, source adapters and captured output. The user then authorized
a matched live test. This report distinguishes observed defects, interpretation
hypotheses and measured results. Full Alpen and its heartbeat remain paused.

## Judgment

The hybrid's short additional rule is useful, but it sits inside a much larger
prompt assembled by replacement and concatenation. The strongest simplification
is one consistent meaning/ownership policy and one default completion path.
Deleting quality-critical rules or asking for faster/thinner reasoning is a weaker
first move. The task still needs to understand the sources and preserve their
conditions, attribution, temporal scope and independently achievable outcomes.

The draft keeps GPT-6 Sol/high, the complete source/context data, schema, private
tools, host checks and budgets. It replaces conflicting priorities, consolidates
Goal/identity/output instructions and clarifies reporter versus pursuing entity.
No extra checking stage, chain-of-thought request, omission explanation or output
inventory is added. It has not been promoted into the production provider.

## Exact packet and previous latency evidence

The audited request is the candidate in
`/Users/rachinkalakheti/fyralis-company-trial-alpen/compact-goal-pair-20260927-01`.
Its entire task prompt is 180,712 characters. Excluding the two JSON-bearing lines,
instructions and framing occupy 49,946 characters. The data lines occupy 130,766.
The response schema separately occupies 9,949 serialized characters.

Initial context exposes 70 Objects, 15 current State entries, four Goal cards,
22 source packets and two required State reviews. These visible counts differ
from the prefix's historical 30 State/five Goal versions. Visibility does not mean
all Objects or optional entries require operations.

| Original section | Prompt lines | Characters |
|---|---:|---:|
| Reference, task and hybrid rule | 1–22 | 3,189 |
| State meaning | 23–153 | 10,207 |
| State mechanics | 154–184 | 3,014 |
| Search and Investigations | 185–224 | 3,636 |
| Goals | 225–321 | 8,869 |
| Grounding and direct decisions | 322–351 | 2,527 |
| Sparse identity | 356–425 | 6,297 |
| Batch protocol | 426–450 | 2,158 |
| Joint/context policy | 451–499 | 4,221 |
| Native submission | 503–529 | 2,380 |
| Source navigation | 530–549 | 1,519 |
| Required field contract | 550–553 | 1,206 |

Section lengths omit connecting newline separators; the mechanical audit defines
the full packet measurement. A shorter initial prompt alone is not a speed result.

In the previous matched pair, hybrid conversation time was 371.94 seconds versus
299.51 for the compact control. Both used one paid call, two Searches, zero repairs
and approximately 17 seconds of tool intervals. Hybrid made fewer Object lookups.
Reasoning output increased from 2,566 to 4,621 tokens; non-reasoning output increased
only from 6,406 to 6,886. Thus additional searches, repair calls and substantially
longer saved State do not explain that slowdown. Exact reasoning latency remains
unknown: backend inference, input processing, generation and provider/network waits
are not separately timed. These figures support investigating decision friction;
they do not prove any particular instruction caused the extra 72 seconds.

## Concrete instruction problems

### 1. Compactness has the wrong unit

Opening line 4 asks for the smallest accurate change. Lines 8–13 ask to preserve
each distinct desired outcome; State policy asks for each useful distinct meaning.
These can coexist if smallest means concise wording and no redundant operations.
The prompt does not make that priority explicit. A broad topic summary can appear
to satisfy minimal change while losing a material partner arrangement or outcome.

**Draft:** preserve each distinct material fact/outcome at supported strength,
then express it compactly and omit duplicate or unchanged operations. Existing
memory covers a meaning only when its complete answer/Goal contains that meaning.
No mandate to save every clause or create every mentioned Object is added.

This is a demonstrated wording tension and a plausible omission mechanism, not
access to the model's hidden reasoning.

### 2. Tentative intent and adoption are not cleanly separated

Goal policy permits inferred tentative/background company pursuits. Lines 486–489
discourage a mere suggestion as an established Goal. The intended distinction is
supported pursuit versus unsupported possibility, but the wording also invites
adoption to become an eligibility gate.

Hybrid's saved Goal reasons explicitly say that the source does not establish an
adopted company commitment/process. Both Goals are then owned only by the native
Notion person. This shows adoption uncertainty in its actual output; it does not
prove that the warning sentence alone determined ownership.

**Draft:** one classification rule:

| Source meaning | Representation |
|---|---|
| Explicit pursuing-owner commitment | Declared Goal |
| Supported tentative/background intent to pursue an outcome | Inferred Goal, preserving uncertainty |
| Unowned idea, forecast, completed fact, incidental action or another party's unsupported possibility | State only |

A source-supported proposal for its own team/company may be inferred without
proof of adoption. An employee's suggestion, outside recommendation or possible
partnership does not automatically establish company intent. This clarification
must be assessed for overgeneration as well as improved coverage.

### 3. Authorship, participation and ownership are entangled

State policy says an author handle authenticates the source author. Sparse
identity then interprets unquoted first person through that author. The actual
Notion source says **Notion last editor**, and both Notion normalizers populate
`author_locator` from `last_edited_by`. The adapter retains that last-editor label.
An editor can be the writer, but the metadata does not prove it.

The retrospective has an explicit titled perspective, while its two saved hybrid
Goals use the native last-editor identity. These observations do not establish
whether that particular editor and writer are different people. They establish
that the prompt's general authentication claim is stronger than the metadata.

**Draft:** determine the actual speaker/byline from source semantics. Separate
reporter/editor, pursuing entity, delivery assignee and standing. Choose the Goal
owner from who pursues the outcome; adoption certainty determines standing, not
whether an editor becomes the owner. Preserve personal pursuits as personal and
genuine uncertainty as unresolved. Do not add the company to every person's Goal.

Host grounding currently gives a special occurrence-binding exception when the
configured company is the **owner**, not for arbitrary extra company grounding
on person-owned Goals. The draft respects that rule. An ungrounded extra participant
is removed or resolved, not admitted by relaxing authority checks.

### 4. The literal tool whitelist is wrong

Opening line 4 lists only search_memory, read_evidence, lookup_objects and
apply_identity_decisions. Later instructions require lookup_goals for incomplete
coverage and lookup_investigations before openings. The actual MCP registers these
tools, plus optional staging/amendment/draft-recovery tools.

The context's allowed_tools array names semantic operations such as update_goal,
not the complete literal MCP function inventory. Mixing these layers is avoidable
instruction ambiguity. There was no observed missing-Goal-lookup failure in the
previous pair, whose relevant initial catalog was complete.

**Draft:** use only registered private tools for missing context; final semantic
operations go in the schema. Retain each lookup's actual conditional requirement
and paging rules. Do not keep a partial hand-maintained four-function prohibition.

### 5. Several completion paths are presented as peers

The opening task, sparse identity, batch contract, joint/context section, direct
decision guidance and native submission all describe overlapping workflow. A
fresh joint final result is interleaved with deliberate prefix commits, accepted
identity correction, optional staging, amendment digests and recovery.

These capabilities are legitimate. finish:false is valid on a deliberate apply
prefix; final identity_batch has finish:true. The problem is making the ordinary
valid path compete with exceptional branches in several places.

**Draft:** one default joint result containing actual decisions and identity.
Use lookup only for missing candidates/context. Prefix commits and staging are
conditional tools; settled drafts finalize immediately. Localized rejection
feedback controls corrections, preserving accepted identities and current digests.
Recovery must not turn into a second general semantic review. No host capability
or protection is removed.

The prior pair did not stage or repair, so this consolidation is a latency
hypothesis, not a demonstrated explanation of its slowdown.

### 6. Split by maintained meaning, not every changing value

State policy separates independently changing responsibilities while also warning
against splitting every independently changeable value. These address different
levels: independent maintained questions versus the components/qualifiers of one
answer. Goal separation similarly concerns outcomes that can succeed independently.

The draft keeps the detailed State policy rather than broadly deleting its proven
qualifier/temporal rules. A future tighter State-policy rewrite should be a separate
bounded change. No numerical limit, conditional term or still-supported predecessor
component may disappear simply to shorten the answer.

## Payload duplication is a separate optimization

The same 3,982-character transcript occurs three times: two current-State basis
previews and the canonical Evidence content, all with the same Evidence handle.
This contributes 7,964 repeated content characters. This is exact-record
duplication, not three independent sources corroborating the claim.

An eventual renderer could keep the full record once and refer to it from basis
previews. It must preserve every handle, source relationship, scope and available
reading. Do not replace authoritative content with a summary or remove distinct
records because their wording is similar. The matched test deliberately preserves
these bytes to isolate instruction changes.

Object catalog and current-State metadata have different orientation/write roles;
their overlap is not automatically removable. Source packets also carry native
offsets and identity support, not just repeated business prose.

## Concrete draft and proof boundary

The standalone builder and artifacts are in
`artifacts/hybrid-prompt-audit-20260927/`:

- `instructions-draft.md`: proposed fresh-native instructions.
- `candidate-request.json`: rendered draft with the unchanged two data blocks/schema.
- `original-prompt-numbered.txt`: exact original instruction positions.
- `mechanical-audit.json`: hashes, lengths, packet counts and duplicate paths.
- `build_draft.py`: reproducible generation without model/database calls.

Instructions/framing shrink from 49,946 to 34,207 characters (**31.51%**).
The whole prompt shrinks from 180,712 to 164,973 (**8.71%**). The two data blocks
are byte-identical; the schema is identical. State admission/support/writable-scope
rules, Investigation gates, source navigation and required field list are retained
verbatim. Detailed State policy changes only its overstrong author paragraph.
The Goal and identity policies are consolidated; semantic equivalence is not
established by these mechanical checks.

The biggest expected gain is reducing competing classification and workflow choices,
not the raw 8.7% input decrease. This is an inference to test, not a speed promise.
The output fields and useful added Goals remain; lower output counts alone cannot
prove a better outcome.

General OpenAI guidance recommends direct instructions and avoiding unnecessary
reasoning-explanation requests. Its optimization cookbook identifies conflicting
instructions as a potential performance/latency problem. These support the method,
not a GPT-6 Sol speed estimate. [Reasoning prompting guidance](https://developers.openai.com/api/docs/guides/reasoning-best-practices#how-to-prompt-reasoning-models-effectively),
[prompt optimization cookbook](https://developers.openai.com/cookbook/examples/gpt-5/prompt-optimization-cookbook#our-baseline-prompt).

## Producer/consumer boundary

The native prompt is assembled in providers/codex_cli.py from the generic belief
prompt, shared compact State policy, goal_wire.GUIDANCE, identity_wire selector
guidance, question_review.DIRECT_GUIDANCE, hardcoded batch/joint sections,
state_review_session.NATIVE_GUIDANCE and evidence_navigation.GUIDANCE. It uses
string replacement for several native differences. The actual MCP inventory is
in codex_search_mcp.py. Goal grounding is in semantic_loop/goal_admission.py.

Ordinary non-native reconciliation and historical explicit staging also consume
some of these policies. A later production implementation must assemble one
native instruction set and scan these consumers, rather than globally shortening
shared constants and silently changing other paths. No new service, feature flag,
schema or architecture is justified by this audit.

Codex transport launches with ignore-user-config and ignore-rules in an isolated
workspace. Repository AGENTS/history files are not automatically extra instruction
text in these semantic calls. Backend base instructions remain outside this audit.

## Test status

The authorized matched pair lives at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/hybrid-simplification-pair-20260927-01`.
Preflight proves equal generated base requests, equality with the preserved base,
the control's equality with the prior hybrid, equal schemas/context bytes and
unchanged frozen non-pyc runtime hashes. Both use the same isolated prefix and
GPT-6 Sol/high, one paid call per arm, zero paid repair allowance.

### Executed result: both timed out; no qualification

| Measure | Current hybrid | Simplified draft |
|---|---:|---:|
| Physical model invocations | 1 | 1 |
| Provider-call wall seconds | 600.019 | 600.025 |
| Terminal result | Timeout | Timeout |
| Search calls | 2 | 2 |
| Object lookups | 3 | 3 |
| Investigation lookups | 0 | 2 |
| Evidence reads | 1 | 1 |
| CLI-observed tool seconds | 18.038 | 24.053 |
| Validator rejection / repair request | 0 / 0 | 0 / 0 |
| Final proposal / new publication | None / 0 | None / 0 |
| Reported tokens | Unavailable | Unavailable |

Both processes were terminated by the unchanged local 600-second deadline. Their
full experiment arm times were approximately 631.4 seconds, including host setup
and the release barrier. They did not emit turn.completed or an output proposal.
There was no staging/apply call and no observed validator rejection. The failures
cannot be blamed on restrictive validation or repair. Tokens are unknown, not zero;
two physical invocations are preserved even without completed usage receipts.

All observed tools returned. The control's last tool completed at 358.493 seconds;
the candidate's at 166.259, followed by commentary at 351.511 and 444.631 seconds.
Neither trace explains the remaining backend work. There is no recorded network
error proving an outage, and no token timing that distinguishes reasoning from
generation or service waiting. Both arms timing out does not isolate a causal
effect of the draft, including any effect of concurrent execution.

The simplified arm looked up two potentially consequential unresolved questions:
conditional empty-batch liveness protection and the two STR-3315 prerequisites.
These lookups took about two observed seconds combined; its entire direct tool
time exceeded control by only six seconds. They did not produce published
Investigations, so their semantic value remains untested. Both arms revisited
identity details. Candidate's late commentary reconsidered whether a retrieved
Prajwol identity actually matched the source's tagged recommendation. Keeping
uncertainty is appropriate when identity is not established; this is evidence of
continued identity judgment, not proof of the hidden-time cause.

Exact post-timeout readback matches the prefix in both diagnostic databases:
30 State versions, five Goal versions and 2,951 Objects, including all row values,
not merely counts. No new batch-two routes published. Failed batch status is
retryable; no automatic retry was launched. Source-first review of a final proposal
and zero-call replay are unavailable because no final proposal was produced.

**Gate: not qualified.** The mechanical shortening is demonstrated; latency and
semantic non-regression are not. Neither draft nor full-run continuation is
promoted. The next useful test should isolate the material ownership/outcome
decisions in a smaller source case before repeating a whole batch. Fewer bytes
alone have not provided a reliable performance gate.

### Additional repair-only inconsistency found during the trace audit

The opening batch policy says every pending rejected mention requires correction,
uncertainty or an explicit withdrawal. Native v136's actual _wire_keys ignores
invalid locators when protecting prior referents: a malformed location established
no referent and can be corrected or dropped. Valid pending locations still need
retention or explicit withdrawal; accepted decisions remain protected. The tested
fresh draft retains the overbroad generic pending sentence, so it is not qualified
for this repair branch either. Any future production version should state that
narrow distinction once alongside localized feedback. It did not cause either
timeout because neither call submitted a proposal or entered repair.

The full target remains unchanged at nine batches/164 published records,
220 State versions and 43 Goal versions. All frozen runtimes, historical failures,
canonical data and the heartbeat pause are preserved. No active test worker remains.

## Lifecycle closeout

Added the report, plan, standalone draft/builder, frozen diagnostic pair, request
comparison, timeout traces, comparison accounting and exact canonical-parity proof.
Removed the unused completed-result-only comparison adapter from this audit;
historical comparison scripts are preserved. Updated current/journey/TODO and a
reusable learning. No source runtime, public contract, schema, migration, validator,
transport, model/reasoning or production configuration was changed. No architectural
decision was adopted, so decisions.md needs no new adoption record. No cleanup
compatibility path was introduced. Prompt promotion and full-run qualification
remain open gates, not successful implementation claims.
