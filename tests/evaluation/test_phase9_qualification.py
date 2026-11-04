import hashlib
from pathlib import Path

from fyralis.foundation import FairnessBudget, UsageAccounting
from fyralis_evaluation import (
    PHASE9_EXECUTION_VARIANTS,
    PHASE9_ROBUSTNESS_VARIANTS,
    BlindedAdjudication,
    EvaluationObservation,
    EvaluationVerdict,
    ExecutionVariant,
    FailureOwner,
    QualificationCorpusManifest,
    QualificationThresholds,
    RobustnessVariant,
    SyntheticCompanyGenerator,
    blinded_case_id,
    run_qualification,
    score_observation,
)

MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "fyralis"
    / "evaluation"
    / "phase9_corpus_manifest.json"
)
BUDGET = FairnessBudget(
    max_model_calls=1,
    max_input_characters=10_000,
    max_output_characters=2_000,
)


class ExactExecutor:
    def execute_biography(self, biography, execution_variant, robustness_variant, budget):
        del budget
        return tuple(
            self.observation(biography, signal, execution_variant, robustness_variant)
            for signal in biography.signals
        )

    def observation(self, biography, signal, execution_variant, robustness_variant):
        meaning = " ".join(
            fragment for slot in signal.slots for fragment in slot.required_fragments
        )
        digest = hashlib.sha256(f"{biography.biography_id}:{signal.signal_id}".encode()).hexdigest()
        return EvaluationObservation(
            biography_id=biography.biography_id,
            signal_id=signal.signal_id,
            execution_variant=execution_variant,
            robustness_variant=robustness_variant,
            observed_effects=signal.expected_effects,
            current_meanings=(meaning,),
            answer_text=meaning if signal.requires_citation else None,
            citation_count=1 if signal.requires_citation else 0,
            canonical_effect_digest=digest,
        )


def test_complete_phase9_matrix_passes_with_exact_provider_free_executor() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))

    receipt = run_qualification(
        corpus.biographies,
        ExactExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest="runtime-digest",
        configuration_digest="configuration-digest",
        budget=BUDGET,
        thresholds=QualificationThresholds(),
        execution_variants=PHASE9_EXECUTION_VARIANTS,
        robustness_variants=PHASE9_ROBUSTNESS_VARIANTS,
    )

    assert receipt.passed
    assert receipt.provider_free
    assert receipt.live_model_calls == 0
    assert receipt.pass_rate == 1.0
    assert receipt.replay_digest_equal
    assert len(receipt.evaluations) == 8 * 10 * 7 * 7
    assert set(receipt.observed_execution_variants) == set(PHASE9_EXECUTION_VARIANTS)
    assert set(receipt.observed_robustness_variants) == set(PHASE9_ROBUSTNESS_VARIANTS)


def test_executor_can_run_and_return_a_whole_biography_in_variant_order() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    biography = corpus.biographies[0]

    class ReversedBiographyExecutor(ExactExecutor):
        def execute_biography(self, biography, execution_variant, robustness_variant, budget):
            observations = super().execute_biography(
                biography, execution_variant, robustness_variant, budget
            )
            return tuple(reversed(observations))

    receipt = run_qualification(
        (biography,),
        ReversedBiographyExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest="runtime-digest",
        configuration_digest="configuration-digest",
        budget=BUDGET,
        thresholds=QualificationThresholds(
            require_all_robustness_variants=False,
            require_replay_digest_equality=False,
        ),
        execution_variants=(ExecutionVariant.FULL_SYSTEM,),
        robustness_variants=(RobustnessVariant.REVERSED_DELIVERY,),
    )

    assert receipt.passed
    assert len(receipt.evaluations) == len(biography.signals)


def test_semantic_matcher_rejects_forbidden_meaning_and_missing_citation() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    revised = corpus.biographies[0].signals[2]
    answer = corpus.biographies[0].signals[8]
    revised_score = score_observation(
        revised,
        EvaluationObservation(
            biography_id=corpus.biographies[0].biography_id,
            signal_id=revised.signal_id,
            execution_variant=ExecutionVariant.FULL_SYSTEM,
            observed_effects=revised.expected_effects,
            current_meanings=(revised.visible_text,),
        ),
        BUDGET,
    )
    answer_score = score_observation(
        answer,
        EvaluationObservation(
            biography_id=corpus.biographies[0].biography_id,
            signal_id=answer.signal_id,
            execution_variant=ExecutionVariant.FULL_SYSTEM,
            answer_text="October without a receipt",
        ),
        BUDGET,
    )

    assert revised_score.verdict == EvaluationVerdict.FAIL
    assert any(item.forbidden_fragments for item in revised_score.slots)
    assert "required_citation_missing" in answer_score.failures

    wrong_basis = score_observation(
        answer,
        EvaluationObservation(
            biography_id=corpus.biographies[0].biography_id,
            signal_id=answer.signal_id,
            execution_variant=ExecutionVariant.FULL_SYSTEM,
            answer_text=" ".join(
                fragment for slot in answer.slots for fragment in slot.required_fragments
            ),
            citation_count=1,
            citation_basis_matches=False,
        ),
        BUDGET,
    )
    assert wrong_basis.verdict == EvaluationVerdict.FAIL
    assert "citation_basis_mismatch" in wrong_basis.failures


def test_calibrated_near_match_routes_to_blinded_adjudication() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    signal = corpus.biographies[0].signals[7]
    score = score_observation(
        signal,
        EvaluationObservation(
            biography_id=corpus.biographies[0].biography_id,
            signal_id=signal.signal_id,
            execution_variant=ExecutionVariant.FULL_SYSTEM,
            observed_effects=signal.expected_effects,
            current_meanings=(
                "The 31-minute outage involved an expired client secret and monitoring.",
            ),
        ),
        BUDGET,
    )

    assert score.verdict == EvaluationVerdict.AMBIGUOUS
    assert any(item.requires_adjudication for item in score.slots)


def test_adjudication_cannot_override_access_or_other_structural_failures() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    signal = corpus.biographies[0].signals[7]
    score = score_observation(
        signal,
        EvaluationObservation(
            biography_id=corpus.biographies[0].biography_id,
            signal_id=signal.signal_id,
            execution_variant=ExecutionVariant.FULL_SYSTEM,
            observed_effects=signal.expected_effects,
            current_meanings=(
                "The 31-minute outage involved an expired client secret and monitoring.",
            ),
            access_violation_count=1,
        ),
        BUDGET,
    )

    assert score.verdict == EvaluationVerdict.FAIL
    assert not score.access_satisfied
    assert score.dimensions["access"] == EvaluationVerdict.FAIL


def test_blinded_adjudication_resolves_only_ambiguous_semantic_judgment() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    biography = corpus.biographies[0]
    signal = biography.signals[0]

    class AmbiguousExecutor(ExactExecutor):
        def observation(self, biography, signal, execution_variant, robustness_variant):
            observation = super().observation(
                biography, signal, execution_variant, robustness_variant
            )
            return observation.model_copy(update={"requires_adjudication": True})

    receipt = run_qualification(
        (biography.model_copy(update={"signals": (signal,)}),),
        AmbiguousExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest="runtime-digest",
        configuration_digest="configuration-digest",
        budget=BUDGET,
        thresholds=QualificationThresholds(
            require_all_robustness_variants=False,
            require_replay_digest_equality=False,
        ),
        execution_variants=(ExecutionVariant.FULL_SYSTEM,),
        robustness_variants=(RobustnessVariant.CANONICAL,),
        adjudications=(
            BlindedAdjudication(
                blinded_case_id=blinded_case_id(
                    biography.biography_id,
                    signal.signal_id,
                    ExecutionVariant.FULL_SYSTEM,
                    RobustnessVariant.CANONICAL,
                ),
                verdict=EvaluationVerdict.PASS,
                reviewer_id="reviewer-a",
                rubric_version="v1",
                rationale="Required meaning is present in an acceptable paraphrase.",
            ),
        ),
    )

    assert receipt.passed
    assert receipt.unadjudicated_ambiguities == 0


def test_oracle_retrieval_isolates_retrieval_owned_failure() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    biography = corpus.biographies[0]
    signal = biography.signals[0]

    class RetrievalFaultExecutor(ExactExecutor):
        def observation(self, biography, signal, execution_variant, robustness_variant):
            observation = super().observation(
                biography, signal, execution_variant, robustness_variant
            )
            if execution_variant == ExecutionVariant.FULL_SYSTEM:
                return observation.model_copy(update={"current_meanings": ("missing",)})
            return observation

    receipt = run_qualification(
        (biography.model_copy(update={"signals": (signal,)}),),
        RetrievalFaultExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest="runtime-digest",
        configuration_digest="configuration-digest",
        budget=BUDGET,
        thresholds=QualificationThresholds(
            require_all_robustness_variants=False,
            require_replay_digest_equality=False,
        ),
        execution_variants=(
            ExecutionVariant.FULL_SYSTEM,
            ExecutionVariant.ORACLE_RETRIEVAL,
        ),
        robustness_variants=(RobustnessVariant.CANONICAL,),
    )

    full = next(
        item
        for item in receipt.evaluations
        if item.execution_variant == ExecutionVariant.FULL_SYSTEM
    )
    assert not receipt.passed
    assert full.failure_owner == FailureOwner.RETRIEVAL


def test_capped_non_provider_free_receipt_accounts_physical_calls_without_promotion_claim() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    biography = corpus.biographies[0]
    signal = biography.signals[0]

    class AccountedExecutor(ExactExecutor):
        def observation(self, biography, signal, execution_variant, robustness_variant):
            observation = super().observation(
                biography, signal, execution_variant, robustness_variant
            )
            return observation.model_copy(
                update={
                    "usage": UsageAccounting(
                        physical_model_calls=1,
                        input_characters=100,
                        output_characters=20,
                    )
                }
            )

    receipt = run_qualification(
        (biography.model_copy(update={"signals": (signal,)}),),
        AccountedExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest="runtime-digest",
        configuration_digest="configuration-digest",
        budget=BUDGET,
        thresholds=QualificationThresholds(
            require_all_robustness_variants=False,
            require_replay_digest_equality=False,
        ),
        execution_variants=(ExecutionVariant.FULL_SYSTEM,),
        robustness_variants=(RobustnessVariant.CANONICAL,),
        provider_free=False,
    )

    assert receipt.passed
    assert not receipt.provider_free
    assert receipt.live_model_calls == 1
    assert "automatic promotion" in receipt.claim_boundary
