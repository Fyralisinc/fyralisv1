"""Drive native resumable reasoning steps with a provider or an existing conversation."""

from collections.abc import Callable, Generator
from typing import cast


def drive_steps[Request, Response, Result](
    steps: Generator[Request, Response, Result], respond: Callable[[Request], Response]
) -> Result:
    primary_error: BaseException | None = None
    try:
        try:
            request = next(steps)
        except StopIteration as done:
            return cast(Result, done.value)
        while True:
            try:
                response = respond(request)
            except BaseException as error:
                try:
                    request = steps.throw(error)
                except StopIteration as done:
                    return cast(Result, done.value)
                except BaseException as secondary:
                    if secondary is not error:
                        error.add_note(
                            "Reasoning failure handling also failed: " + type(secondary).__name__
                        )
                    raise error from None
            else:
                try:
                    request = steps.send(response)
                except StopIteration as done:
                    return cast(Result, done.value)
    except BaseException as error:
        primary_error = error
        raise
    finally:
        try:
            steps.close()
        except BaseException as secondary:
            if primary_error is None:
                raise
            if secondary is not primary_error:
                primary_error.add_note("Reasoning cleanup also failed: " + type(secondary).__name__)
