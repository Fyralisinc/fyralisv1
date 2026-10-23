"""Drive native resumable reasoning steps with a provider or an existing conversation."""

from collections.abc import Callable, Generator
from typing import cast


def drive_steps[Request, Response, Result](
    steps: Generator[Request, Response, Result], respond: Callable[[Request], Response]
) -> Result:
    try:
        request = next(steps)
        while True:
            try:
                response = respond(request)
            except Exception as error:
                request = steps.throw(error)
            else:
                request = steps.send(response)
    except StopIteration as done:
        return cast(Result, done.value)
    finally:
        steps.close()
