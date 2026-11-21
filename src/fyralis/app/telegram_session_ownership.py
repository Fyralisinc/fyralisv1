"""Process-lifetime exclusion for one explicitly configured private TDLib session."""

from __future__ import annotations

import fcntl
import os
import stat
from pathlib import Path

from fyralis.connectors.telegram import TelegramAcquisitionError
from fyralis.connectors.telegram.tdlib_session import prepare_tdlib_session_root_v1


class TelegramSessionBusyError(TelegramAcquisitionError, ValueError):
    """Another native owner must stop before this session can be used."""


class TelegramSessionAccountMismatchError(TelegramAcquisitionError, ValueError):
    """Fresh account verification differs from the explicitly reviewed session owner."""


class TelegramSessionOwnershipV1:
    def __init__(self) -> None:
        self._descriptor: int | None = None

    def acquire(self, root: Path) -> None:
        if self._descriptor is not None:
            return
        paths = prepare_tdlib_session_root_v1(root)
        descriptor = os.open(
            paths.root / ".fyralis-owner.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600
        )
        try:
            details = os.fstat(descriptor)
            if (
                not stat.S_ISREG(details.st_mode)
                or stat.S_IMODE(details.st_mode) != 0o600
                or details.st_uid != os.getuid()
            ):
                raise ValueError("Telegram session ownership file must remain private")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise TelegramSessionBusyError(
                    "Telegram session is in use; pause current capture and retry setup"
                ) from error
        except Exception:
            os.close(descriptor)
            raise
        self._descriptor = descriptor

    def release(self) -> None:
        if self._descriptor is not None:
            os.close(self._descriptor)
            self._descriptor = None


__all__ = ["TelegramSessionBusyError", "TelegramSessionOwnershipV1"]
