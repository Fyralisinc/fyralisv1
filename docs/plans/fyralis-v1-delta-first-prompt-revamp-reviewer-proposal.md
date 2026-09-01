# Bottom line

Replace the current **9,549-character semantic instruction block** with a roughly **2,300-character capability-shaped prompt**. Do not compress the company context; simplify only the semantic policy.

The current prompt is not merely verbose. It gives the model **two competing definitions of Object State**:

1. State contains only what changed in the active local world.
2. State contains information relevant to likely developments, relationships, dependencies, risks, and unresolved points.

CP-9 satisfies the second definition even while dormant. That makes the wrong output defensible under the prompt:

```text
CP-9 is inactive.
But CP-9 describes an Orion–Selene dependency.
State preserves dependencies.
Therefore include CP-9 in State.
```

The isolated and integrated calls had byte-identical Evidence and semantic context. The major differences were the instructions and available actions. The isolated call used about 1,000 characters and forced explicit independent judgments; the integrated call used about 9,500 characters, offered five write/search actions, and exposed three writable Objects.  

The model then wrote CP-9 into both Orion/Selene State **and** a canonical Proposition. 

---

# What is wrong with the current prompt

## 1. It has multiple competing objective functions

The beginning says:

> Write only semantic deltas.

Later, Object State is defined using broad concepts such as likely developments, dependencies, risks, relationships, and unresolved points. It also says to preserve useful dimensions and remove only superseded or obsolete meaning. 

Those are not equivalent objectives:

```text
What changed now?
```

is narrow.

```text
What might help interpret future developments?
```

is broad.

```text
What useful information is not obsolete?
```

is broader still.

When an LLM receives all three, it does not formally resolve the contradiction. It finds a plausible interpretation that satisfies several instructions at once. For CP-9, comprehensive retention does exactly that.

The prompt should have **one State objective**:

> What changed in this Object’s active local world?

Everything else must be subordinate to that.

---

## 2. The most specific positive categories overpower the negative rule

The prompt says to omit inactive conditional rules from State. But it also positively names:

* dependencies;
* relationships;
* constraints;
* durable conditional rules;
* named requirements;
* governance premises.

CP-9 is a near-perfect lexical and semantic match for several of those categories. The forensic report identifies this exact conflict: CP-9 is dormant, but it is also rendered as an authoritative cross-Object dependency connected to expansion. 

LLMs tend to follow concrete positive classifications more reliably than abstract exclusions. The model sees:

```text
named requirement
durable conditional rule
cross-Object dependency
authoritative source
```

and concludes that the record deserves explicit representation.

The fix is not another exclusion. It is a hard separation:

> **Proposition-worthiness never implies State-worthiness.**

---

## 3. “Full replacement” is defined incorrectly

A full-replacement State is necessary. But the current wording suggests:

> Preserve useful dimensions; remove only what is superseded or obsolete.

That makes current State resemble a continuously maintained knowledge dossier.

The correct definition is:

> **A complete replacement of the active current local world—not a complete replacement of everything known about the Object.**

“Complete” should describe coverage of active dimensions, not coverage of knowledge.

This distinction matters even more after State already exists: otherwise anything admitted once persists until explicitly proven obsolete.

---

## 4. The prompt strongly primes action

Several phrases push toward writing:

* assimilate into durable Memory;
* update useful Object State;
* produce the complete valuable effect;
* create durable Propositions;
* up to 16 Memory actions.

The schema permits up to 32 calls, and `remember` accepts any nonempty statement. All three Objects were writable. 

The prompt does contain anti-retention instructions, but its overall shape is:

```text
Read ten records
→ classify useful current meaning
→ classify durable meaning
→ produce complete effects
```

That creates **action bias**.

The prompt needs one explicit principle:

> **Understanding information does not require persisting it. Omission is the correct disposition for meaning that belongs only in Evidence or history.**

No new `ignore` or `dormant` action is needed. Non-action should remain omission.

---

## 5. State and Proposition admission are interleaved

The model is simultaneously deciding:

```text
Does this belong in State?
Does this deserve a Proposition?
```

But the prompt does not sufficiently protect those decisions from influencing each other.

For CP-9:

```text
Durable conditional rule?
Yes → Proposition.

Important dependency?
Yes → accidentally also State.
```

The judgments must be explicitly independent:

```text
State:
Is it active locally now?

Proposition:
Is it independently reusable later?
```

A meaning can legitimately be:

```text
Proposition = yes
State = no
```

That is precisely the intended status of dormant CP-9 and VL-4.

---

## 6. The prompt includes irrelevant modules in every call

The Batch-1 prompt explains:

* historical State, even though no historical State was supplied;
* lifecycle mutation, even though no mutable Proposition handles existed;
* reconciliation/correction behavior, although this was initial assimilation;
* Investigation concepts, although no Investigation action was available;
* detailed Search policy, although the core task was ordinary initial formation.

This adds cognitive branches that cannot be acted upon.

The prompt should be assembled conditionally:

```text
CORE ASSIMILATION
always

SEARCH MODULE
only when Search is available

HISTORICAL-STATE MODULE
only when historical State is present

LIFECYCLE MODULE
only when mutable Propositions are issued

RECONCILIATION MODULE
only during correction/reconciliation

REPAIR MODULE
only during repair
```

This is more powerful than one universal constitution because the model sees only the decisions available in that turn.

---

## 7. Runtime-enforced details do not belong in the semantic prompt

Keep these outside the semantic instruction block:

* tool and handle authorization;
* access control;
* flat response structure;
* action exclusivity;
* result budgets;
* maximum reference counts;
* repair scope;
* citation syntax;
* schema limits.

The wrapper, schema, and trusted runtime already enforce most of them.

The semantic prompt should answer only:

```text
What changes State?
What becomes reusable Memory?
When is more information needed?
```

---

# Recommended prompt architecture

## Stable core

Use one short semantic core for all assimilation turns.

## Conditional modules

Append only the relevant modules based on actual capabilities and context.

Conceptually:

```python
instructions = ASSIMILATION_CORE

if remaining_search_rounds > 0:
    instructions += SEARCH_MODULE

if historical_states:
    instructions += HISTORICAL_STATE_MODULE

if mutable_proposition_handles:
    instructions += LIFECYCLE_MODULE

if mode == "reconcile":
    instructions += RECONCILIATION_MODULE

if repair_scope:
    instructions += REPAIR_MODULE
```

Do not expose this Python to the model; this is prompt composition logic.

---

# Proposed production prompt

This is the exact semantic core I recommend.

```text
Assimilate the visible Evidence into Fyralis.

Read all visible Evidence and current semantic context. Persist only semantic changes. It is valid to understand information and take no action; omission is the correct disposition for meaning that belongs only in Evidence or history.

OBJECT STATE

For each writable Object, ask: what changed in its active local world because of this batch?

- Update only those Objects.
- Write a complete replacement of the active current local world, not a complete record of everything known.
- Include current conditions, relationships or dependencies that currently constrain, enable, or block action, current decisions or risks, and material unresolved uncertainty.
- Carry forward only prior dimensions that remain active.
- Omit routine or no-change events, completed or superseded episodes, inactive incidents, and possible future relevance.
- A conditional rule stays out of State until its antecedent is active or current work or a current decision explicitly concerns entering, satisfying, avoiding, or resolving that condition.
- A rule’s importance, durability, future consequence, or mere relationship does not activate it.
- Preserve attribution, uncertainty, stable identifiers, and currentness. Do not infer causality from sequence alone.

PROPOSITIONS

Independently ask: what reusable structure became newly established?

- Create the smallest non-overlapping set only for durable rules, continuing commitments or obligations, governance premises, stable dependencies or constraints, reusable mechanisms, patterns or counterexamples, and independently referenceable decisions.
- Do not create Propositions for routine status, one-off activity, scheduled or completed actions, transient blockers, isolated incidents, or meaning already represented by a current Proposition.
- Proposition-worthiness never implies State-worthiness.
- A dormant durable rule may be a Proposition while remaining absent from current State.

If no State or Proposition change remains, use `no_change`.
```

This is approximately **2,050 characters**, versus the current 9,549-character instruction block.

---

# Search module

Append only when Search is available:

```text
SEARCH

Before writing, decide whether one focused Search could materially change what you would persist because necessary meaning or exact proof is missing.

If so, emit only `search_memory`.

Do not Search for meaning already visible, inactive rules, generic confirmation, or mere absence.
```

For the Batch-1 call, the core plus this module is about **2,300 characters**, approximately 76% shorter than the existing semantic instructions.

---

# Historical-State module

Append only when historical States are actually present:

```text
HISTORICAL STATE

Historical State is superseded orientation only. It may suggest a hypothesis, precedent, contrast, relationship, or question, but it is not current truth, source proof, corroboration, or Memory basis.

Inspect Evidence before treating an exact historical claim as established.
```

---

# Lifecycle module

Append only when mutable Proposition handles are issued:

```text
LIFECYCLE

If this batch changes the continuing validity or applicability of an issued mutable Proposition, replace or retire it.

Otherwise leave it unchanged.
```

This is important: do not explain lifecycle mutation when the model has no lifecycle authority.

---

# Reconciliation module

Append only during source revision or governed correction:

```text
RECONCILIATION

Write only the corrected current meaning. Do not retain or narrate superseded values.

Review every issued directly affected Proposition and retain, replace, qualify, or retire it according to whether its reusable meaning still holds.
```

---

# Why this version is stronger

## It makes State admission binary and active

The model asks:

> What changed in the active local world?

It no longer asks whether something is useful for likely future developments.

For Batch 1:

```text
Orion contract                     active → State
Wednesday/Friday conflict          active → State
Selene production clearance        active → State
Expansion depends on production    active → State

CP-9 before EMEA expansion         inactive → not State
VL-4 before >2× volume             inactive → not State
LT-7 isolated historical incident  inactive → not State
```

---

## It preserves dormant rules without bloating State

CP-9 and VL-4 still qualify as durable Propositions:

```text
CP-9:
EMEA expansion requires Aster.

VL-4:
Volume above 2× requires Lumen certification.
```

So the system does not forget them. It simply puts them at the correct memory temperature.

---

## It removes vague attractors

I would delete these ideas from the general assimilation prompt:

* useful Object State;
* likely next developments;
* complete valuable effect;
* major independently referenceable event;
* material pattern;
* drop only obsolete meaning;
* preserve all useful dimensions;
* current relationship without defining active relationship.

These phrases are semantically broad enough to justify almost any retention decision.

---

## It makes no-action legitimate

The prompt explicitly says:

> Understanding information does not require storing it.

This is crucial for a system that must compress aggressively.

The missing “understood but intentionally omitted” action is not a schema defect. The correct behavior is simply to emit no call for that meaning. The Evidence ledger already preserves it.

---

# Adversarial checks

## Could this cause under-retention?

The prompt preserves:

* current conditions;
* active dependencies;
* current risks and decisions;
* material uncertainty;
* active prior dimensions;
* continuing obligations and rules as Propositions.

It removes only information that is inactive, completed, superseded, routine, or merely possibly useful later.

Historical State and Evidence remain available underneath.

## Could the model drop a dormant but important rule entirely?

No. The Proposition section explicitly permits dormant durable rules while independently excluding them from State.

## Could a resolved dependency disappear even though it remains structurally important?

If it remains a continuing dependency, it qualifies as a Proposition. If it was one completed prerequisite with no continuing relevance, historical State and Evidence are its correct homes.

## Could State lose prior active dimensions during full replacement?

The prompt still instructs the model to carry forward dimensions that **remain active**. It removes the broader instruction to preserve anything merely useful.

## Could Search become too conservative?

Search remains available when missing meaning or proof could change the persistence decision. It is only prohibited for already-visible meaning, inactive rules, generic confirmation, and absence for its own sake.

## Could Proposition creation become too sparse?

The positive admission categories remain explicit, but are limited to independently reusable structure. Contracts, durable requirements, continuing commitments, governance, constraints, mechanisms, and decisions are still retained.

---

# One important caveat

The isolated and integrated calls did not differ only in wording. The isolated call forced six Boolean judgments and allowed only `answer`; the integrated call allowed free-form State and Memory writes. 

Therefore, prompt analysis alone cannot prove causality.

But it does prove something sufficient to justify the rewrite:

> The existing integrated prompt makes the incorrect CP-9 State inclusion semantically defensible.

The rewritten prompt removes that permission.

---

# Validation sequence

Do not immediately replace production behavior.

Run one controlled A/B using the exact same Batch-1 context and action schema:

### A — existing prompt

Expected to reproduce:

```text
CP-9 in Orion State
```

### B — proposed prompt

Expected:

```text
Orion State:
current contract, delivery conflict, active clearance,
current production/expansion relationship

No CP-9
No VL-4
No LT-7

Propositions:
CP-9 and VL-4 may still be retained as durable rules
```

Run more than one repetition because the calls are stochastic.

Then test the same prompt on adversarial cases:

* a conditional whose antecedent is active;
* a conditional explicitly being considered by a current decision;
* an inactive but highly important rule;
* a current active cross-Object dependency;
* a completed one-off prerequisite;
* a current commitment later withdrawn;
* conflicting attributed perspectives;
* no-change routine activity.

Only after those pass should the prompt replace the current production semantic instructions and be rerun on the full 50-signal trajectory.

# Final recommendation

The prompt should stop trying to be:

```text
a semantic constitution
+ a tool manual
+ a lifecycle guide
+ a Search tutorial
+ a correction guide
+ an exception catalog
+ an evaluator rubric
```

Its only permanent semantic job should be:

```text
What changed locally?
What reusable structure was established?
Is necessary information missing?
```

Everything else should be enforced by trusted code or appended only when the relevant capability is actually present.

That produces a prompt that is shorter, but more importantly, **has one coherent optimization target instead of several competing ones**.
