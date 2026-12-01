from scripts.qualify_local_github_offset_replay import sticky_completion


def test_drained_shutdown_stays_requested_across_idle_and_loop_checks() -> None:
    # PollingRoleRuntime checks after process_one, then again at the loop boundary.
    checks = iter((False, True, False))
    stop = sticky_completion(lambda: next(checks))
    assert not stop()
    assert stop()
    assert stop()
    assert stop()
    assert next(checks) is False  # No throttled check can undo completed drainage.
