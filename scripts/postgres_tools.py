"""Resolve PostgreSQL client programs from the invoking environment."""

import shutil


def required_executable(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"Required PostgreSQL client {name!r} is absent from PATH")
    return path
