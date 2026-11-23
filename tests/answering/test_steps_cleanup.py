"""Actual resumable driver: lawful correction and primary error retention."""

import pytest

from fyralis.answering.steps import drive_steps


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt, SystemExit])
def test_responder_failure_survives_real_generator_failure_cleanup(failure):
    primary = failure("controlled response failure")

    def steps():
        try:
            yield "question"
        finally:
            raise OSError("controlled generator cleanup failure")

    def respond(request):
        raise primary

    with pytest.raises(failure) as raised:
        drive_steps(steps(), respond)
    assert raised.value is primary
    assert any("OSError" in note for note in primary.__notes__)


def test_generator_handles_expected_rejection_and_completes_corrected_interaction():
    seen = []

    def steps():
        try:
            yield "mistaken request"
        except ValueError:
            corrected = yield "corrected request"
            return {"learned": corrected}

    def respond(request):
        seen.append(request)
        if request == "mistaken request":
            raise ValueError("Use the issued source selector")
        return "source-backed answer"

    assert drive_steps(steps(), respond) == {"learned": "source-backed answer"}
    assert seen == ["mistaken request", "corrected request"]


def test_explicitly_handled_rejection_can_return_saved_blocked_result():
    def steps():
        try:
            yield "question"
        except ValueError:
            return "saved blocked result"

    def respond(request):
        raise ValueError("current authority denied")

    assert drive_steps(steps(), respond) == "saved blocked result"


def test_responder_stop_iteration_is_failure_instead_of_generator_completion():
    primary = StopIteration("controlled responder failure")

    def steps():
        try:
            yield "question"
        finally:
            raise OSError("controlled generator cleanup failure")

    def respond(request):
        raise primary

    with pytest.raises(StopIteration) as raised:
        drive_steps(steps(), respond)
    assert raised.value is primary
    assert any("OSError" in note for note in primary.__notes__)


class CloseFault:
    def __init__(self, steps):
        self.steps = steps
        self.closed = 0

    def __next__(self):
        return next(self.steps)

    def send(self, response):
        return self.steps.send(response)

    def throw(self, error):
        return self.steps.throw(error)

    def close(self):
        self.closed += 1
        self.steps.close()
        raise OSError("controlled close fault")


def test_no_primary_close_fault_still_fails_instead_of_claiming_success():
    def steps():
        reply = yield "question"
        return reply

    wrapped = CloseFault(steps())
    with pytest.raises(OSError, match="close fault"):
        drive_steps(wrapped, lambda request: "answer")
    assert wrapped.closed == 1


@pytest.mark.parametrize("origin", ["next", "send", "respond"])
def test_close_fault_cannot_mask_each_primary_driver_boundary(origin):
    primary = TypeError("controlled primary " + origin)

    def steps():
        if origin == "next":
            raise primary
        yield "question"
        if origin == "send":
            raise primary

    def respond(request):
        if origin == "respond":
            raise primary
        return "response"

    wrapped = CloseFault(steps())
    with pytest.raises(TypeError) as raised:
        drive_steps(wrapped, respond)
    assert raised.value is primary and wrapped.closed == 1
    assert any("OSError" in note for note in primary.__notes__)
