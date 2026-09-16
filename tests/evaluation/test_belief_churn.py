from fyralis_evaluation.belief_churn import (
    BeliefVersionObservation,
    analyze_belief_churn,
)


def _version(
    version: int,
    statement: str,
    source: str,
    signal_type: str,
) -> BeliefVersionObservation:
    return BeliefVersionObservation(
        entry_id="atlas-status",
        object_id="atlas",
        entry_version=version,
        operation="add" if version == 1 else "revise",
        dimension="execution status",
        statement=statement,
        basis_sources=(source,),
        basis_signal_types=(signal_type,),
        basis_size=1,
    )


def test_cross_source_status_oscillation_fails_qualification() -> None:
    observations = (
        _version(1, "Atlas is queued.", "jira", "jira.status"),
        _version(2, "Atlas is blocked.", "slack", "slack.message"),
        _version(3, "Atlas is queued.", "vanta", "vanta.control"),
        _version(4, "Atlas is in review.", "zoom", "zoom.summary"),
        _version(5, "Atlas is complete.", "github", "github.commit"),
        _version(6, "Atlas is blocked.", "lattice", "lattice.review"),
        _version(7, "Atlas is queued.", "ariba", "ariba.document"),
        _version(8, "Atlas is in review.", "finance", "finance.memo"),
    )

    report = analyze_belief_churn(observations)
    lineage = report.lineages[0]

    assert report.high_churn_lineage_count == 1
    assert lineage.revision_count == 7
    assert lineage.single_evidence_revision_count == 7
    assert lineage.oscillation_count == 1
    assert lineage.qualification_failures == (
        "cross_source_revision_churn",
        "cross_source_status_oscillation",
    )


def test_normal_governing_progression_does_not_trip_churn_gate() -> None:
    report = analyze_belief_churn(
        (
            _version(1, "Atlas is queued.", "jira", "jira.status"),
            _version(2, "Atlas is in review.", "jira", "jira.status"),
            _version(3, "Atlas is blocked.", "jira", "jira.status"),
            _version(4, "Atlas is live.", "deployment", "deployment.result"),
        )
    )

    assert report.high_churn_lineage_count == 0
    assert report.lineages[0].qualification_failures == ()
