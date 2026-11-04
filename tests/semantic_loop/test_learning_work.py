from fyralis.semantic_loop.learning_work import LearningWork, select_learning_work


def test_over_capacity_keeps_both_kinds_moving_and_drains():
    pending = tuple(LearningWork(f"m{i}", "maintenance", i, i + 10) for i in range(9)) + tuple(
        LearningWork(f"s{i}", "subject", i, i + 10) for i in range(3)
    )
    first = select_learning_work(pending)
    assert [item.kind for item in first] == ["maintenance"] * 3 + ["subject"]
    seen = []
    while pending:
        selected = select_learning_work(pending)
        assert 1 <= len(selected) <= 4
        seen.extend(selected)
        pending = tuple(item for item in pending if item not in selected)
    assert len(seen) == len({item.key for item in seen}) == 12


def test_unused_capacity_is_borrowed_and_replay_order_is_stable():
    maintenance = tuple(LearningWork(f"m{i}", "maintenance", i, 99) for i in range(5))
    subjects = tuple(LearningWork(f"s{i}", "subject", i, 99) for i in range(5))
    assert len(select_learning_work(maintenance)) == 4
    assert len(select_learning_work(subjects)) == 4
    mixed = maintenance[:1] + subjects
    assert len(select_learning_work(mixed)) == 4
    assert select_learning_work(mixed) == select_learning_work(tuple(reversed(mixed)))
