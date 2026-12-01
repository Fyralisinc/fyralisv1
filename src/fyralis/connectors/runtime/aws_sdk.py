"""Official Boto3 implementation of the native AWS connector SDK port."""

from __future__ import annotations

from typing import Any


class Boto3AwsSdkV1:
    """Own external SDK construction while source code owns every operation and bound."""

    def __init__(self) -> None:
        try:
            import boto3  # type: ignore[import-not-found]
            from botocore.config import Config  # type: ignore[import-not-found]
            from botocore.exceptions import (  # type: ignore[import-not-found]
                BotoCoreError,
                ClientError,
            )
        except ImportError as error:  # pragma: no cover - packaging boundary
            raise RuntimeError("AWS runtime dependency is unavailable") from error
        self._boto3 = boto3
        self._configuration = Config
        self._errors = (BotoCoreError, ClientError)

    @property
    def request_errors(self) -> tuple[type[Exception], ...]:
        return self._errors

    def configuration(self, **kwargs: Any) -> Any:
        return self._configuration(**kwargs)

    def client(self, service_name: str, **kwargs: Any) -> Any:
        return self._boto3.client(service_name, **kwargs)

    def session(self, **kwargs: Any) -> Any:
        return self._boto3.Session(**kwargs)


__all__ = ["Boto3AwsSdkV1"]
