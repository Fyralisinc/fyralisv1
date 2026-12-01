# Slack processing and historical-unit rewrite: root causes

2026-11-20, `codex/multimodal-ingestion-20261111`. Read-only runtime investigation using the
[saved realistic-media study](plant-media-qualification-20261120.md). No new model contacts,
database connections, runtime/prompt edits, allowance changes or paused-run resumption.

These are three broken boundaries, not one failed media reader. Reading the file, issuing
context, and citing a record each succeed while the next consumer applies a different contract.

## 1. Governed Slack reading and semantic intake disagree about eligibility

Requirement: a currently authorized captured Slack attachment can reach native understanding
without someone inventing its company owner before identity resolution.

`observe_slack_media` deliberately creates a source submission without a company owner or human
question. It carries governed installation/channel authority instead. `MediaContributionWorker`
explicitly permits this Slack origin despite its configured owner filter and reauthorizes it.
It reads and publishes all four PDF sections. `HumanInquiryWorker` then selects pending work
using a different rule: a scoped worker needs an explicit owner or an earlier owned human
question. The Slack source has neither, so SQL excludes it before native intake.

The saved configured worker returns `completed/items:[]`; the submission remains
`published/understanding:pending`. This is not an OCR failure or an unavailable company match.
Owner resolution has not been given a chance. Existing Slack lifecycle tests construct an
unscoped HumanInquiryWorker, so they do not exercise this production configuration boundary.

**Smallest correction:** make governed Slack-source eligibility consistent across the existing
media and pending-intake stages. Admit the source under its current processor, installation,
channel and source authority, then use existing native identity resolution. Preserve tenant,
source-read, company-write and dispatch gates. Do not remove the worker's scope globally, assign
every Slack message to its configured company, or turn message origin into write authority.

Affected producer/consumers: `slack_media.py`, `media_worker.py`, `human_inquiry_worker.py`,
team-processing composition, then existing `ingest_report` / `review_source_group`.

## 2. Repair feedback delivers an inquiry that publication still calls unseen

Requirement: after newly discovered context is delivered, an author can compare it, retain an
unchanged inquiry, and publish supported sibling State within the existing repair allowance.

The separately authorized unscoped synthetic source worker reaches native intake. Identity
matching exposes an existing inquiry and atomic admission correctly rolls back once with
`new_context_requires_review`. On both subsequent contacts the complete inquiry body is in the
rendered repair feedback, but the initial request still has `activated_investigations:[]`.
The two repair prompts are byte-identical.

The author explicitly says it compared the inquiry and will leave it open without a duplicate
update. Each contact settles its State draft. Publication rejects the same inquiry again.
`_run_atomic_native` updates the older `reviewed_investigation_ids` set, but admission now reads
the version/content fingerprints in `authored_context`. That snapshot is constructed only from
the delivered turn; it excludes full bodies supplied through repair feedback. Rollback removes
the identity-driven activation, so the next pre-identity turn does not restore it. The author
and host therefore disagree about what was supplied for comparison.

This is host bookkeeping, not evidence that the model refused to review the inquiry. Staging's
`settled:true` checks the unpublished draft; it deliberately does not run the later canonical
identity/publication path. More retries would repeat the same disagreement.

**Smallest correction:** account for the exact State/Goal/inquiry content actually delivered in
repair feedback using the existing authored-context fingerprints and recovery checkpoint. Carry
that delivered view into the next author attempt and compare it with fresh canonical context at
publication. An unchanged inquiry needs no artificial update or extra lookup. A genuinely newer
version must still require review. Do not restore ID-only acceptance, disable the guard, or run
canonical writers from staging. Check both full-author repair and local correction/restart paths;
the saved failure uses full-author repair.

## 3. Ask reinterprets an earlier ambiguous claim while describing its correction

Requirement: a later correction updates the current account without changing what the earlier
source said. Standard aliases may be recognized; an unresolved unit cannot be silently resolved
from another record.

The initial transcript says **16 tons**. Corrected State explicitly preserves those words as
unchecked history. The later receiving note says **15.5 metric tonnes**, against a bill for
**17.0 metric tonnes**. The actual Ask request uses original-source mode and supplies the first
transcript with `16 tons`; `16 tonnes` is absent from its input. Its rendered prompt already says
to preserve units and not choose ambiguous meanings without support.

The first model draft nevertheless says “The initial voice reading estimated 16 tonnes
unloaded.” Compilation, persistence and cold reading preserve that draft exactly. There is no
conversion function or State reconciliation rewriting the unit. The observed error is unsupported
normalization of an old claim to the later claim's terminology. The model's hidden reasoning
cannot be established from this output alone.

Existing typed findings check shape and issued support references. A valid citation does not
check whether the prose preserves that source's meaning. The earlier
[unit-alias fix](unit-equivalence-20261112.md) and
[general interpretation fix](evidence-interpretation-20261112.md) prove rendered policy and
scripted native correction; they explicitly do not prove autonomous Ask paraphrasing fidelity.

**Smallest candidate:** sharpen existing same-call composition guidance generically: when
describing a correction, preserve consequential ambiguous wording from the earlier account
literally; later terminology does not retroactively resolve it. Keep the current correction
separate from the old account. Existing finding `claim` / `uncertainty` fields suffice:
“Earlier: ‘16 tons’, unchecked and unit unresolved. Corrected receipt:15.5 metric tonnes.”
No company/unit dictionary, converter, new schema or reviewer. Reuse an exact maintained State
answer when appropriate; keep original-source mode for requests that require it. This prompt
candidate still needs bounded autonomous proof; it is not a deterministic semantic guarantee.

## Executed evidence and the smallest implementation gate

[Rerunnable investigation](artifacts/slack-units-root-cause-20261120/investigate.py),
[source/saved-receipt hashes and findings](artifacts/slack-units-root-cause-20261120/findings.json):

`PYTHONPATH=src:. .venv/bin/python docs/reports/artifacts/slack-units-root-cause-20261120/investigate.py`

- Saved receipts confirm ownerless governed capture, configured-worker omission, three settled
  drafts followed by identical context rejection, and the first-draft unit rewrite.
- Existing pure context guards reproduce rejection when feedback content is absent from the
  authored view, acceptance with its exact content fingerprint, and rejection of later changed
  content. This adapts saved inquiry owner/source navigation to an existing small fixture; it is
  not native publication or a qualified fix.
- The current typed Ask decoder accepts both the rewritten and faithful wording with the same
  valid citation. It checks neither meaning. No fresh semantic qualification is claimed.

Implementation acceptance should cover the actual scoped team worker: governed Slack capture →
reading → owner resolution → late inquiry feedback → explicit comparison with no forced inquiry
write → supported State publication → Learning/current Ask → fresh-process replay. Preserve
revocation/wrong-principal/wrong-scope denial and reject changed context versions. Unit coverage
should retain known aliases, ambiguous historical wording, explicit later clarification and a
non-manufacturing ambiguous-label case in both relevant Ask modes. Native successful correction
must pass before bounded real-model qualification. Do not repeat unrelated suites.

Runtime, contracts, schemas, migrations, configuration, dependencies and frontend are unchanged.
Added this diagnosis and compact probe/receipts; updated current position, journey and the shared
lesson. Removed no runtime path; preserved historical failures and closed allowances. Decisions
and TODO need no change: implementation is proposed, and no cleanup/deferral agreement was made.
Slack workflow repair, autonomous unit fidelity and production plant readiness remain open.
