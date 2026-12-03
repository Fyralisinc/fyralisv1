"""Goal read navigation reports actual delivered bodies under the existing ledger."""

from copy import deepcopy

from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.native_joint_policy import SEMANTIC_POLICY as POLICY


def test_goal_read_status_is_current_delivery_not_pointer_or_preview():
    original = {
        "handle": "basis",
        "content": "The intended outcome.\n\n" + "Unrelated paragraph.\n" * 180,
    }
    current = {
        "evidence": [original],
        "goals": [
            {
                "handle": "selected",
                "basis_evidence": ["basis"],
            },
            {"handle": "other", "basis_evidence": ["other-basis"]},
        ],
    }
    callbacks = []

    def latest():
        callbacks.append(True)
        return current

    navigation = EvidenceNavigation({"evidence": []}, latest)
    preview = navigation.project({"evidence": {"upsert": current["evidence"]}})
    assert preview["evidence"]["upsert"][0]["content"] is None
    assert navigation.goal_basis_reads(current) == [
        {"goal": "selected", "basis_read": False, "delivered_basis_evidence": []},
        {"goal": "other", "basis_read": False, "delivered_basis_evidence": []},
    ]
    assert not callbacks  # Current authorized payload avoids another preparation callback.
    navigation.read([{"evidence": "basis", "start": 0, "end": 20}])
    assert navigation.goal_basis_reads(current)[0] == {
        "goal": "selected",
        "basis_read": True,
        "delivered_basis_evidence": ["basis"],
    }
    assert not navigation.goal_basis_reads(current)[1]["basis_read"]
    changed = deepcopy(current)
    changed["evidence"][0]["content"] = "A changed original."
    assert not navigation.goal_basis_reads(changed)[0]["basis_read"]
    withdrawn = {**current, "evidence": []}
    assert not navigation.goal_basis_reads(withdrawn)[0]["basis_read"]
    assert navigation.delivered_originals() == {"basis"}  # Guard default reauthorizes.
    assert callbacks


def test_initial_author_policy_states_exact_admission_prerequisite_and_scoped_lookup():
    assert "Before adding ANY new Person" in POLICY
    assert "even when its displayed outcome seems clear" in POLICY
    assert "goal_basis_reads reports delivered prior-basis handles" in POLICY
    assert 'status="active"' in POLICY
    assert "Filtered\ncompleteness covers only that query/status/scope" in POLICY
    assert "without inventing a Goal link" in POLICY
