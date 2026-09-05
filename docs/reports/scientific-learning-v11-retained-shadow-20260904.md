# Scientific Learning v11 retained-State live shadow

Date: 2026-09-04

Qualified runtime commit: `5e042e0e9c50499009b4e1b11ea93055bd182db7`

Result: bounded live shadow passed operationally; no learned State or Investigation was admitted.

## Scope

The user authorized one fresh retry after the first attempt became unqualified during final receipt
serialization. The successful attempt used the frozen retained-State lane:

- one frontier over exactly 32 observed State transitions;
- at most two processed hypotheses from the discovered queue;
- one optional State-history Search per hypothesis;
- seven physical calls maximum;
- `gpt-5.6-sol`, medium reasoning and a 240-second per-call timeout;
- a disposable PostgreSQL clone restored from the immutable retained dump.

Provider-free preflight v5 passed with zero calls on the exact qualified commit. The successful
live attempt used four physical calls: one discovery, two calls around one Search for seed one, and
one terminal hypothesis call for seed two. Frontier and processed-seed replay used zero additional
calls.

## Outcomes

Discovery proposed three natural-language hypotheses and queued all three. The fixed lane processed
the first two; the third remained queued by design.

1. A proposal-date versus tracked-value association across Productboard discovery proposals asked
   for additional February/contrary State histories, then returned a narrow non-causal learned
   belief after Search. Trusted admission rejected persistence with
   `natural_owner_unavailable`.
2. A proposal-to-formal-milestone three-point tracked-value association returned a bounded learned
   belief without Search. Trusted admission again rejected persistence with
   `natural_owner_unavailable`.

Both seeds completed independently as `admission_rejected`. No Investigation was opened, no
synthesized State was written and no semantic candidate was mislabeled `no_candidate`. This is the
intended distinction between epistemic uncertainty and representation/admission failure.

The result also exposes the current product limit clearly: v11 can discover and falsification-test
cross-Object patterns that have no single natural Object owner, but it deliberately refuses to
persist them. This is conservative and matches the accepted design; it does not prove that the
system can retain useful company-level knowledge lacking a natural owner.

## Verified invariants

- `scientific-learning-v11` batch completed with three queued seeds.
- Four of seven allowed physical calls succeeded; maximum rendered prompt was 57,391 characters.
- Exactly one State-history Search was persisted.
- Processed frontier and seeds replayed without a model call.
- Evidence remained 9,855 and observed State remained 162 versions.
- Investigations remained 130 and synthesized State remained zero.
- Retained source dump stayed byte-identical at
  `1bbb0ec539c6d3e260c56d614c0e1dddf8c4830ea42eeb302a107ebfa6cd48ff`.
- Disposable clone `fyralis_scientific_shadow_d20856f4b408` was removed.
- Successful receipt SHA-256:
  `8fe22b61d0308659acaaf407fdcda9bdf0085c8ef6d55af77f0bdeb886138550`.

## Proof boundary

This run proves one bounded live State-native frontier, compact provider contracts, one-round
State-history Search, trusted admission rejection, independent seed completion, call-free replay,
source invariance and clone cleanup on the exact qualified bytes.

It does not prove an admitted learned-State write, Investigation creation, challenge-first revision
of an existing learned belief, carryover across a later frontier, third-seed quality, scheduler or
concurrency recovery, deployment or production operation. The unqualified first attempt has an
operator reconstruction rather than a model receipt; its exact call count and outputs remain
unknown and are not combined with the successful attempt's four-call accounting.

## Provider-free fallback follow-up

The later user-approved representation repair did not alter this historical live receipt. Trusted
CompanyYear composition now supplies one deterministic Organization Object only when no natural
owner exists. Natural-owner ambiguity and all other admission failures remain rejections.

A provider-free regression restored the same retained dump to a disposable clone and replayed the
exact four saved response payloads from this receipt. Both prior `natural_owner_unavailable`
outcomes became admitted learned beliefs on the same CompanyYear Object. Synthesized State rose by
two, Investigation count remained unchanged, the replay made zero physical provider calls, the
source dump stayed byte-identical and the clone was removed. This proves the new representation and
write path against the saved live semantics; it is not a second live qualification and does not
change the proof boundary of the original run.

## Fallback live attempt

A later explicitly authorized attempt used exact fallback source commit `935628d0`, zero-call
preflight v6 and the same one-frontier/two-seed/seven-call bound. It is unqualified. The provider
phase returned, but final receipt construction rejected the absolute preflight path because the
preflight was stored in a sibling review worktree. No original receipt exists; therefore physical
calls and semantic outputs are unknown and are not combined with either the earlier successful
v11 run or the provider-free replay.

The source dump stayed byte-identical, no matching disposable clone or provider process remained
and no automatic retry ran. A versioned operator reconstruction preserves only those verified
facts. The receipt serializer now handles external verified paths under focused provider-free
tests; that repair and any later preflight do not retroactively qualify this attempt or authorize a
new live call.

## Successful fallback live qualification

After fresh explicit authorization, one second attempt ran against exact repaired commit
`f46a4adc`, zero-call preflight v7 and the unchanged one-frontier/two-seed/seven-call cap. It passed
with three physical calls: one discovery and one terminal hypothesis call for each processed seed.
Discovery queued three seeds; the third remained queued by design. No Search was requested, and all
processed work replayed without another call.

The first seed reproduced the proposal-to-governance tracked-value association across two distinct
Object histories. The learned statement limits the observation to an immediate +3 difference,
rejects causality and notes the later product-value reversal. Trusted admission selected the
CompanyYear fallback and wrote synthesized State version 1. The second seed proposed a repeated
exact-production-configuration vendor-readiness control across draft and approved staged plans, but
its full observed-State support exceeded the establishing-Evidence capacity. It terminalized as
`admission_rejected`, opened no Investigation and wrote no State.

Final invariants:

- physical calls: 3 of 7;
- learned writes: 1;
- Evidence: unchanged at 9,855;
- observed State versions: unchanged at 162;
- synthesized State versions: 0 to 1;
- Investigations: unchanged at 130;
- replay: call-free;
- source dump: byte-identical;
- disposable clone: removed without cleanup error.

Receipt SHA-256:
`9222117bd19a8db0b9730be8eba9da564a2fb7579910d402f8014ab15d311a93`.
This is bounded live proof of direct fallback admission and persistence. It is not proof of
automatic CompanyYear scheduling, later contradiction/revision, downstream use, deployment or
production operation.
