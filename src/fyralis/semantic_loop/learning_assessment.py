"""Claim-relative Learning assessments, with reference checks rather than identity proxies.

Cases are model judgments retained in a decision receipt, not registered episode entities.
This pure core grants no write authority; the caller still checks access and current support.
"""

from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, ObjectId

Text = Annotated[str, Field(min_length=1, max_length=2_000)]
Reference = Annotated[str, Field(min_length=1, max_length=500)]


class LearningReadCoverage(Contract):
    """Authored scope intent, not a claim that the host can judge entailment."""

    mode: Literal["bounded", "selected_scopes"] = Field(
        description="Omission preserves exhaustive selected-scope completion. Bounded uses only "
        "delivered complete records and must state unread scope/claim limits; it cannot certify "
        "absence, persistence, or exhaustive coverage. selected_scopes requires all selected pages."
    )
    limits: Annotated[tuple[Text, ...], Field(min_length=1, max_length=12)]


def resolve_learning_quote(quote: str, statement: str) -> str | None:
    """Resolve display whitespace, initial case and clause endings to exact source wording.

    Return the normalized source span so permitted formatting variants cannot become
    independently counted observations. Original State and response bytes remain untouched.
    """
    quote = " ".join(quote.split())
    statement = " ".join(statement.split())
    if not quote:
        return None
    for candidate in (quote, quote[:1].lower() + quote[1:], quote[:1].upper() + quote[1:]):
        if candidate in statement:
            return candidate
        # A displayed sentence end can stand in for an existing clause separator.
        # Resolve to the exact source words, not the model-added punctuation.
        if candidate.endswith("."):
            span = candidate[:-1]
            if span and any(span + separator in statement for separator in (";", ",", ":")):
                return span
    return None


class LearningObservation(Contract):
    entry_version_id: Reference
    quote: Text


class LearningAssessedCase(Contract):
    scope: Text
    observations: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]
    grounding: bool
    falsification_test: bool
    counterexample: bool

    @model_validator(mode="after")
    def coherent_case(self) -> "LearningAssessedCase":
        if self.counterexample and not self.falsification_test:
            raise ValueError("a counterexample must be an explicit falsification test")
        refs = [(item.entry_version_id, item.quote) for item in self.observations]
        if len(refs) != len(set(refs)):
            raise ValueError("duplicate observation references do not add support")
        return self


class LearningMeaningAssessment(Contract):
    claim_change: Literal["new", "retained", "narrowed", "strengthened", "retired"]
    comparison_unit: Text
    cases: Annotated[tuple[LearningAssessedCase, ...], Field()]
    case_separation: Text
    contribution: Literal["additional_understanding", "already_represented"]
    contribution_explanation: Text
    related_entry_version_ids: Annotated[tuple[Reference, ...], Field(max_length=64)]
    owner_object_id: ObjectId | None
    owner_reason: Text


class LearningAssessmentResult(Contract):
    assessed_grounding_case_count: int
    basis_entry_version_ids: tuple[str, ...]
    rejection_reasons: tuple[str, ...]


def assess_learning_meaning(
    assessment: LearningMeaningAssessment,
    *,
    observed_statements: Mapping[str, str],
    related_entry_ids: frozenset[str],
    owner_ids: frozenset[ObjectId],
    operation: Literal["add", "revise", "close"],
    target_entry_version_id: str | None = None,
    target_owner_id: ObjectId | None = None,
    include_assessed_provenance: bool = True,
) -> LearningAssessmentResult:
    """Check a model assessment; counts certify declared cases, not real independence.

    One entry may establish several observations. Shared background support is legal, but
    repeating precisely the same set of observation clauses is not another grounding case.
    Retirement can be warranted by one contrary case and is not a new empirical claim.
    """

    reasons: list[str] = []
    allowed_changes = {
        "add": {"new"},
        "revise": {"retained", "narrowed", "strengthened"},
        "close": {"retired"},
    }
    if assessment.claim_change not in allowed_changes[operation]:
        reasons.append("learning_claim_change_operation_mismatch")
    if not set(assessment.related_entry_version_ids) <= related_entry_ids:
        reasons.append("unissued_related_state")
    fingerprints: set[frozenset[tuple[str, str]]] = set()
    basis: set[str] = set()
    grounding_count = 0
    has_establishing_or_contrary = False
    for case in assessment.cases:
        canonical_refs: set[tuple[str, str]] = set()
        for reference in case.observations:
            text = observed_statements.get(reference.entry_version_id)
            if text is None:
                reasons.append("unissued_observation_state")
            else:
                canonical = resolve_learning_quote(reference.quote, text)
                if canonical is None:
                    reasons.append("observation_quote_not_supported")
                else:
                    canonical_refs.add((reference.entry_version_id, canonical))
            # Citation lineage includes limiting/excluded cases without granting support.
            if case.grounding or case.counterexample:
                has_establishing_or_contrary = True
            if include_assessed_provenance or case.grounding or case.counterexample:
                basis.add(reference.entry_version_id)
        if case.grounding:
            refs = frozenset(canonical_refs)
            if refs in fingerprints:
                reasons.append("duplicate_grounding_observation")
            else:
                fingerprints.add(refs)
                grounding_count += 1
    if not has_establishing_or_contrary:
        reasons.append("learning_assessment_requires_observed_basis")
    if operation == "add":
        if target_entry_version_id is not None:
            reasons.append("learning_add_cannot_target_existing_belief")
        if assessment.contribution == "already_represented":
            reasons.append("learning_contribution_already_represented")
        if assessment.owner_object_id not in owner_ids:
            reasons.append("unissued_learning_owner")
    else:
        if target_entry_version_id is None or target_owner_id is None:
            reasons.append("learning_lifecycle_target_required")
        if assessment.owner_object_id not in (None, target_owner_id):
            reasons.append("learning_lifecycle_owner_changed")
        # A retained positive claim still needs grounding; a counterexample alone may close it.
        if operation == "revise" and grounding_count == 0:
            reasons.append("learning_revision_requires_grounding")
    if assessment.claim_change in {"new", "retained", "strengthened"} and grounding_count < 2:
        reasons.append("insufficient_assessed_grounding_cases")
    if not any(case.falsification_test for case in assessment.cases):
        reasons.append("learning_assessment_requires_falsification_test")
    return LearningAssessmentResult(
        assessed_grounding_case_count=grounding_count,
        basis_entry_version_ids=tuple(sorted(basis)),
        rejection_reasons=tuple(sorted(set(reasons))),
    )


LEARNING_MEANING_GUIDANCE = """Assess the claim, not the number of Objects in its context.
Object histories are containers of facts: several histories can describe one occurrence, and one
history can describe several occurrences. Define the comparison unit for this hypothesis, then
identify the actual cases using their participants, events or periods and conditions. Cite exact
clauses from issued observed State for each case. Group multiple perspectives on the same case
together. Shared sources or background policy do not themselves establish or disprove separation;
different Object IDs, entry IDs or source IDs are not independent observations. Explain any limits
to the case separation. Do not manufacture cases to meet a minimum count.

Grounding and falsification may overlap. Mark actual contrary observations as counterexamples.
A relevant case with unresolved decisive facts may have all three roles false; it contributes no
grounding count or positive support for a learned conclusion. Every explicitly cited assessed
observation remains in publication provenance, including limits, exclusions, and unsuccessful
falsification tests; provenance does not establish the hypothesis. For an investigation, cite the
actual observed gap in cases[].observations even when all three roles are false. Those observations
motivate the inquiry without establishing its hypothesis. related_entry_version_ids alone is
context, not an inquiry basis. Do not relabel missing information as support or a test.
Use only the specific clauses establishing or constraining the judgment. Unselected histories need
no bookkeeping. A new empirical claim needs at least two distinct assessed grounding cases and a
real falsification test; this minimum does not establish causality or broad generalizability.

For a new belief, identify what understanding it adds beyond observed State and existing learned
beliefs. A copied operational status, an explicit source-stated rule, or a rephrased conclusion
already represented in State is not new Learning. Return no_candidate for that duplication.
A new comparison or relationship can add understanding even when every individual fact is known.
Search if a missing material comparison can be recovered. Otherwise preserve actual uncertainty.

Choose the owner from issued candidates by whose property, behavior or question the claim concerns.
An incidental common participant is not the owner just because several histories reference it.
An owner candidate marked is_company_fallback is the configured company owner. Use it for a
supported cross-project or cross-person conclusion when no more specific issued owner fits.
Where a conclusion belongs is distinct from how broadly it applies: the company can own a
comparison limited to two projects without that comparison establishing a company-wide rule.
Keep the supported scope and qualifications; this fallback supplies neither evidence nor license
to generalize. Prefer a more specific owner for a claim about that project's or person's own
property. Do not reject a supported cross-project conclusion for lack of an owner when the issued
company fallback fits. Never infer the company fallback from organization kind or invent an owner.
If no issued candidate appropriately owns a new conclusion, return no_candidate and identify the
missing owner context in the reason. Do not propose an unwritable learned_belief with a null owner
or turn this representational limitation into an empirical Investigation.
For a targeted revision or retirement, preserve the exact issued target and its owner; one contrary
case can justify correction or retirement. Do not demand two cases supporting a rejected belief.
Classify the claim change as new, retained, narrowed, strengthened or retired. A narrowed claim must
actually reduce its previous warranted scope or strength; retaining or strengthening a positive
empirical claim still needs distinct grounding cases. Classification alone is not proof of warrant.
Do not evade a challenge with no_candidate, a new population, or an unrelated replacement claim.
"""
