from scripts.run_complex_20_assay import (
    EXPECTED_CURRENT_TARGET_PATTERNS,
    PREREQUISITES,
    _current_target_availability,
)


def test_every_declared_dependency_has_a_predeclared_current_target_question() -> None:
    assert set(EXPECTED_CURRENT_TARGET_PATTERNS) == set(PREREQUISITES)


def test_target_availability_requires_a_matching_mutable_current_target() -> None:
    patterns = EXPECTED_CURRENT_TARGET_PATTERNS["summit-commercial-corrected"]
    available, details = _current_target_availability(
        [
            {
                "mutable_proposition_handles": ["proposition:p-commercial"],
                "issued_current_propositions": [
                    {
                        "handle": "proposition:p-commercial",
                        "meaning": (
                            "The Summit Retail Nova agreement has $3.0 million in annual "
                            "subscription value."
                        ),
                    },
                    {
                        "handle": "proposition:p-schedule",
                        "meaning": "Nova activation is scheduled for April 1, 2027.",
                    },
                ],
            }
        ],
        patterns,
    )

    assert available is True
    assert details == [
        {
            "label": "commercial",
            "available": True,
            "matching_handles": ["proposition:p-commercial"],
        }
    ]


def test_target_availability_does_not_treat_unrelated_mutable_state_as_a_target() -> None:
    patterns = EXPECTED_CURRENT_TARGET_PATTERNS["summit-commercial-corrected"]
    available, details = _current_target_availability(
        [
            {
                "mutable_proposition_handles": ["proposition:p-schedule"],
                "issued_current_propositions": [
                    {
                        "handle": "proposition:p-schedule",
                        "meaning": "Nova activation is scheduled for April 1, 2027.",
                    }
                ],
            }
        ],
        patterns,
    )

    assert available is False
    assert details[0]["available"] is False


def test_restoration_target_question_matches_the_current_negative_gate_state() -> None:
    patterns = EXPECTED_CURRENT_TARGET_PATTERNS["nova-security-restored-and-monitored"]
    available, details = _current_target_availability(
        [
            {
                "mutable_proposition_handles": ["proposition:p-security"],
                "issued_current_propositions": [
                    {
                        "handle": "proposition:p-security",
                        "meaning": (
                            "Security Operations withdrew Nova clearance for Summit Retail "
                            "because of a critical vendor-library vulnerability."
                        ),
                    }
                ],
            }
        ],
        patterns,
    )

    assert available is True
    assert details == [
        {
            "label": "withdrawn_clearance",
            "available": True,
            "matching_handles": ["proposition:p-security"],
        }
    ]
