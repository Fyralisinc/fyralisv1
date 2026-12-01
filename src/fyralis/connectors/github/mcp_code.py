"""Historical GitHub MCP code-receipt contracts retained for shared replay compatibility.

The acquisition and materialization implementation was retired with native GitHub restoration.
This module deliberately contains no provider client, MCP transport, or canonical writer. The
integration phase removes the shared export after all historical receipt consumers are accounted
for.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class GitHubMcpExcludedFileV1(Contract):
    path: str = Field(min_length=1, max_length=4096)
    blob_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    byte_size: int = Field(ge=0)
    reason: Literal["oversize", "symlink", "submodule"]


class GitHubMcpSelectedFileV1(Contract):
    path: str = Field(min_length=1, max_length=4096)
    blob_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    byte_size: int = Field(ge=0)


class GitHubMcpCodeSourceReceiptV1(Contract):
    """Content-free historical receipt accepted only by the shared replay adapter."""

    schema_version: Literal["github-mcp-code-source-receipt-v1"] = (
        "github-mcp-code-source-receipt-v1"
    )
    installation_generation: int = Field(ge=1)
    provider_repository_id: int = Field(ge=1)
    repository_commit_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    root_tree_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    workspace_tree_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    upstream_custody_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selected_file_count: int = Field(ge=1)
    selected_byte_count: int = Field(ge=0)
    selected_files: tuple[GitHubMcpSelectedFileV1, ...]
    excluded_files: tuple[GitHubMcpExcludedFileV1, ...]

    @model_validator(mode="after")
    def inventory_is_complete(self) -> GitHubMcpCodeSourceReceiptV1:
        if self.selected_file_count != len(self.selected_files):
            raise ValueError("GitHub MCP selected-file count does not match manifest")
        if self.selected_byte_count != sum(item.byte_size for item in self.selected_files):
            raise ValueError("GitHub MCP selected byte count does not match manifest")
        selected_paths = tuple(item.path for item in self.selected_files)
        excluded_paths = tuple(item.path for item in self.excluded_files)
        if selected_paths != tuple(sorted(set(selected_paths))):
            raise ValueError("GitHub MCP selected-file manifest is not canonical")
        if excluded_paths != tuple(sorted(set(excluded_paths))):
            raise ValueError("GitHub MCP excluded-file manifest is not canonical")
        if set(selected_paths) & set(excluded_paths):
            raise ValueError("GitHub MCP file appears in selected and excluded inventory")
        return self
