# Alpen engineering contact routing — 2026-10-24

**Partial result: the real model finds the engineering candidate, but Fyralis cannot yet issue
the question to him.** It independently identifies Abishek Bashyal from STR-4392's archived
assignment and does not ask the release owner again. It leaves compatibility, capacity and
current responsibility as explicit gaps. No engineering question is issued; the requested
direct handoff is not qualified.

One fresh `gpt-6.1-sol:high` conversation ran through the actual Requests browser/native service
with company APIs disconnected. No candidate name was supplied in the request, no answer was
scripted, and no employee was contacted. No product code, prompt, schema or policy changed.

## Requirement → affected paths → executed proof → remaining gap

| Requirement | Existing path examined/exercised | Result |
| --- | --- | --- |
| Find a relevant engineer from archived evidence | Native scientific Learning → Search/history/source reads → Request assessment | Model reads STR-4392, identifies Abishek Bashyal and searches his exact name/assignment without an operator selecting him |
| Prefer engineering evidence to another release-owner scope question | Engineering-focused Request terms → live assessment → same inquiry | Target is explicitly requested as releases/0.3.0, excluding main front-port; model honours this scope and does not repeat the release-owner question |
| Issue a source-grounded question to that engineer | Scientific `_owners_and_active` candidate issuance → `validate_capability_need_result` → inquiry review → Requests UI | Fails end to end: existing canonical Person is not issued as a recipient, and no responsibility State is owned by him; company/system-owned assignment evidence cannot satisfy the current routing guard |
| Preserve unknowns and authority | Native accepted assessment → linked Request → browser saved reads | Revision 2 / needs information, feasibility unknown, three explicit missing conditions, no `human_question` or `question_id`, unchanged terms, no commitment/delivery |
| Separate discovery from admission | Saved-context pure probes with actual quoted evidence and an existing recipient control | Engineer rejected in actual context; adding only the existing Person to a diagnostic context still rejects; existing release-owner Person-owned responsibility control accepts. These are component probes, not issued questions or a successful engineering workflow |

The live model did not submit a fabricated engineering question and receive a rejection. It
recognised the missing eligible Person record and successfully submitted an assessment without
a human question. The native submission was accepted on its first attempt. The pure probes
separately confirm the structural constraint; they do not replace the failed direct-routing proof.

## Source-led result

The September 8 archived original `jira://offline/STR-4392`, Evidence
`ev_dd3f3212abff98ce4c33fe03eda2fe1c`, names:

> Jira assignee: Abishek Bashyal [jira:user:712020:e8916ae2-5e31-4965-addb-659289393bb5]

The record assigns the bounded hotfix backport, default-1 test, harness separation, sizing
documentation and image-lineage investigation. This is stronger issue-specific engineering
evidence than a release/chainspec role, but it is historical assignment—not proof of original
code authorship, current responsibility, compatibility or present capacity. The model preserves
those limits. The exact original is opened and checked in the actual browser.

The live Search arguments explicitly recognise Abishek as a grounded candidate distinct from
the release owner, then search for his Person responsibility/implementation State. The final
assessment cites the actual assignment quote in State
`olstev_8aaf41cc5a6f4e58a2b26c51e8c0c34c`, owned by system Object
`obj_deab64975ac3bdb856068af95cf4efd1` (“Alpen”). It keeps the same inquiry
`inv_d64669763213b4aab0a1ec8df304b675`, advancing its resolution need to the engineering assessment.

Final missing conditions are:

1. A dated target-specific engineering compatibility assessment, including applicable divergence,
   ELF/VK and validation prerequisites.
2. Present capacity for the specified testing, harness separation, sizing documentation and
   image-lineage work; timing only if availability depends on it.
3. Confirmation that Abishek remains responsible, or evidence of a current delegate; no eligible
   Person routing record for him was issued.

These are actual model findings, not a claim that the engineer has answered or accepted work.

## Why discovery does not become a routed question

Abishek already exists as canonical Person `obj_8142dfdcaea3d4cc792d87cf94251481`. This is not a
missing-name or missing-people-directory problem. Read-only before/after inventories find no
State owned by that Person, while the assignment is visible in company/system State and the
original ticket.

Two existing boundaries matter:

- `src/fyralis/semantic_loop/scientific_learning.py::_owners_and_active` issues focus Objects,
  trajectory owners and selected shared non-Person connectors, with the existing eight-owner
  bound. A Person merely named in a system-owned assignment is not automatically issued.
  The saved context contains the release owner and other Person trajectory owners, but not Abishek.
- `src/fyralis/semantic_loop/capability_inquiries.py::validate_capability_need_result` requires
  both an issued Person and at least one quoted routing State whose owner equals that Person.
  A precise quote saying that a ticket is assigned to Abishek is insufficient when that State
  is owned by the system. Merely issuing his canonical Person therefore would not suffice.

`probe_routing.py` calls the current validator on copies of saved native data. It changes no
runtime context, permissions, State or Question. Its actual-context and candidate-only probes
reject with `Choose an issued Person with quoted responsibility evidence`; a control using the
already-issued release owner and their responsibility State accepts. This isolates mechanics;
it does not establish that the release owner is the correct engineering assessor.

The missing connection is **evidence-backed assignment → eligible question recipient**. A future
repair must reuse canonical identity and provenance, distinguish a responsibility claim's
subject from its State owner, preserve exact identity/access checks, and keep historical versus
current responsibility explicit. This assay does not choose between producing Person responsibility
knowledge through existing Learning and safely admitting responsibility evidence owned elsewhere.
No separate directory, relaxed guard or manually supplied Person State was introduced to make
the test appear successful.

## Runtime and experimental boundary

- Backend: clean tracked `8abced5a`, branch `codex/alpen-engineer-routing-20261024`; runtime source,
  migration and host hashes captured before inference and verified unchanged after.
- Existing host: `scripts/serve_capability_pilot.py`, actual protected browser session/CSRF,
  Requests service, canonical capability and native Learning. Company connectors, execution,
  employee messaging, shell/web tools and embeddings remain disconnected.
- UI: frozen prior shared `index-Eup01VEJ.js`, SHA256
  `dcb9587c368fb52e66514bdc76ff39a28487458040647388e4b68c04144b2cf7`.
  It includes preexisting founder/Ask working-copy edits; it is not a clean-commit frontend release.
- Owned copy: `fyralis_alpen_eng_route_f0069e964404`, OID `564153000`, restored into a normally
  migrated current schema from the preserved small pilot's business/evidence data. Original
  migration history is unchanged; this does not qualify the old pilot's in-place upgrade.
- New request: `request:afec3b156f4649518a82ab375df23ca4`, selected existing preparation capability
  `capability:4f61d95aa17b67c629f9daaaadd6390bb107ab83` version 1. The requested target is supplied
  as engineering-assessment test terms, not as a newly confirmed real-company scope report.
  The prior live assay's retired simulated State/capability is not backfilled into this copy.
- Fresh allowance: one native CLI invocation, 600-second timeout, native correction limits
  unchanged. It completes in 176.361 seconds, reporting 1,471,791 input tokens including
  1,354,624 cached tokens, and 6,339 output tokens. These are conversation accounting metrics,
  not individual hidden provider-request counts or estimated cost. The allowance is closed.
- Existing learned context remains available. No expected engineer name/ID is placed in the
  Request terms; the independent pre-run rubric and source review are external proof metadata.

Saved browser refresh/reopen restores the same revision 2 JSON and unchanged invocation counter.
No question goes to either the engineer or the release owner. No answer, State revision,
capability revision, commitment, execution or acceptance is supplied by this assay. Current
role/contact and the actual compatibility/capacity answer remain unverified.

## Cleanup and records

The test host stopped normally. Native/model/source/Request/context receipts, the failed handoff
and pure boundary probes were preserved before normal DROP of the exact owned OID. No active
clients existed immediately before DROP, final catalog lookup confirms absence and no other
`fyralis_alpen_eng_route_*` copy remains. The temporary dump and seven local test credentials
are removed; no forced disconnection, cluster-file deletion or real credential change occurred.
Retirement records 33,875,734,528 free bytes (about 31.55 GiB).

The real Request and broader capability JSON both exactly match pre-test revision/version 5.
Source DB `fyralis_cap_autonomy_0062a2e8868f`, OID `562604865`, remains 21,003,287 bytes with its
actual saved-review app on 5198. No real company data, old allowance or pause changed.

Current position and the dated journey record state the direct-routing failure. The reusable
lesson records the difference between a State owner and the Person named in an assignment.
No product decision or new deferral was agreed, so decisions.md and todo.md are unchanged.
Product source/schema/configuration/contracts/tests are unchanged; no application suite is
rerun for documentation-only closeout. Executed proof is the live/browser/native result,
readback, source comparison, focused pure admission probes, archive and whitespace checks.

The [compact receipt archive](artifacts/alpen-engineer-routing-20261024/receipts.tar.gz) contains
67 files (986,229 bytes), SHA256
`7ba5306dbf928ca0366d1f091da724378606d0c44ebb3c75cd3d3f2bcdb658c8`. Its
[manifest](artifacts/alpen-engineer-routing-20261024/manifest.json) records each member hash
and explicitly marks the requested routing goal unmet. No database dump or credentials are archived.
