"""Compatibility imports for existing GitHub callers; one shared implementation."""

from fyralis.app.source_prethink import (
    ManagedSourcePreThinkWorker as GitHubPreThinkWorker,
)
from fyralis.app.source_prethink import (
    compose_managed_prethink_role_process as compose_github_prethink_role_process,
)

__all__ = ["GitHubPreThinkWorker", "compose_github_prethink_role_process"]
