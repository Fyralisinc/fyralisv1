"""Single-host implementation of the existing immutable raw-object interface."""

import contextlib
import hashlib
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from .custody import RawCustodyConflict
from .types import RawObjectReceiptV3


class LocalRawObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()

    def _path(self, key: str) -> Path:
        if re.fullmatch(r"raw/v3/[a-f0-9]{64}", key) is None:
            raise ValueError("invalid raw object key")
        return self.root / key

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV3:
        if hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("raw content digest differs")
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
                with contextlib.suppress(FileExistsError):
                    os.link(temporary, path)
                directory = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
                if path.read_bytes() != content:
                    raise RawCustodyConflict("immutable raw object differs")
            finally:
                temporary.unlink(missing_ok=True)
        return RawObjectReceiptV3(
            object_key=key, content_digest=content_digest, content_length=len(content)
        )

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()
