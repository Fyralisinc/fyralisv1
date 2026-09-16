"""Generate deterministic sanitized Jira CSVs for the owner-sandbox trial.

The files deliberately omit user, email, timestamp, attachment, status, and custom-field data.
They are intended for Jira's administrator CSV import into existing spaces.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PopulationProfileV1:
    canary_issues_per_project: int = 10
    canary_comments_per_issue: int = 3
    load_issues_per_project: int = 500
    load_comments_per_issue: int = 10
    pagination_comment_count: int = 120
    long_description_characters: int = 18_000

    def __post_init__(self) -> None:
        for name in (
            "canary_issues_per_project",
            "canary_comments_per_issue",
            "load_issues_per_project",
            "load_comments_per_issue",
            "pagination_comment_count",
            "long_description_characters",
        ):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be positive")
        if self.pagination_comment_count <= self.load_comments_per_issue:
            raise ValueError("pagination_comment_count must exceed load_comments_per_issue")
        if self.long_description_characters > 30_000:
            raise ValueError("long_description_characters must not exceed 30000")


PROJECTS = (
    ("ATL", "Atlas Engineerings", "engineering"),
    ("OPS", "Atlas Operations", "operations"),
)

THEMES = (
    "release readiness",
    "indexing latency",
    "customer onboarding",
    "authorization review",
    "incident recovery",
    "capacity planning",
    "data quality",
    "service ownership",
)

STATUSES = ("proposed", "investigating", "blocked", "validated", "monitoring")


def _description(project_key: str, stage: str, ordinal: int, *, long_size: int | None) -> str:
    theme = THEMES[ordinal % len(THEMES)]
    status = STATUSES[ordinal % len(STATUSES)]
    metric = 12 + (ordinal * 17) % 487
    owner = f"{project_key.lower()}-team-{ordinal % 7 + 1}"
    lines = [
        f"Atlas {theme} workstream for the {owner}.",
        "",
        f"Current assessment: {status}.",
        f"Observed metric: {metric} units during synthetic trial window {ordinal % 12 + 1}.",
        f"Dependency: {('OPS' if project_key == 'ATL' else 'ATL')}-service-{ordinal % 11 + 1}.",
        f"Decision: review checkpoint {ordinal % 9 + 1} before the next rollout.",
        "Risk: stale access or incomplete evidence could delay the planned milestone.",
        "Evidence note: sanitized text only; café normalization and Unicode ✅ are intentional.",
        f"Dataset: jira-{stage}; record ordinal: {ordinal + 1}.",
    ]
    rendered = "\n".join(lines)
    if long_size is not None and len(rendered) < long_size:
        paragraph = (
            "\n\nLong-form design note: the team measured throughput, reviewed failure recovery, "
            "checked ownership, and recorded the next validation step."
        )
        repeats = (long_size - len(rendered) + len(paragraph) - 1) // len(paragraph)
        rendered = (rendered + paragraph * repeats)[:long_size]
    return rendered


def _comment(project_key: str, stage: str, issue_ordinal: int, comment_ordinal: int) -> str:
    actor_label = f"synthetic-role-{comment_ordinal % 9 + 1}"
    movement = (issue_ordinal * 13 + comment_ordinal * 7) % 101
    return (
        f"[{actor_label}] {project_key} {stage} update {comment_ordinal + 1}: "
        f"metric moved to {movement}; dependency checkpoint "
        f"{(issue_ordinal + comment_ordinal) % 11 + 1} was reviewed. "
        "This is sanitized synthetic trial content."
    )


def _csv_bytes(
    project_key: str,
    stage: str,
    *,
    issue_count: int,
    comments_per_issue: int,
    pagination_comment_count: int | None,
    long_description_characters: int,
) -> tuple[bytes, int, int]:
    maximum_comments = pagination_comment_count or comments_per_issue
    header = ["Summary", "Description", "Work Type", "Labels", "Labels"] + [
        "Comment Body"
    ] * maximum_comments
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header)
    total_comments = 0
    for ordinal in range(issue_count):
        comment_count = (
            maximum_comments if pagination_comment_count and ordinal == 0 else comments_per_issue
        )
        total_comments += comment_count
        theme = THEMES[ordinal % len(THEMES)]
        summary = f"Atlas {theme} — {project_key} {stage} {ordinal + 1:04d}"
        description = _description(
            project_key,
            stage,
            ordinal,
            long_size=long_description_characters if stage == "load" and ordinal == 0 else None,
        )
        work_type = "Bug" if ordinal % 5 == 0 else "Task"
        row = [summary, description, work_type, "fyralis-synthetic", f"fyralis-{stage}"]
        row.extend(
            _comment(project_key, stage, ordinal, comment_ordinal)
            for comment_ordinal in range(comment_count)
        )
        row.extend("" for _ in range(maximum_comments - comment_count))
        writer.writerow(row)
    return stream.getvalue().encode("utf-8"), issue_count, total_comments


def generate_population(
    output_directory: Path, *, profile: PopulationProfileV1 | None = None
) -> dict[str, Any]:
    selected = profile or PopulationProfileV1()
    output_directory.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []
    totals = {
        "canary_issue_count": 0,
        "canary_comment_count": 0,
        "load_issue_count": 0,
        "load_comment_count": 0,
    }
    for project_key, _, _ in PROJECTS:
        for stage in ("canary", "load"):
            is_canary = stage == "canary"
            issue_count = (
                selected.canary_issues_per_project
                if is_canary
                else selected.load_issues_per_project
            )
            comments_per_issue = (
                selected.canary_comments_per_issue
                if is_canary
                else selected.load_comments_per_issue
            )
            pagination_count = None if is_canary else selected.pagination_comment_count
            payload, issues, comments = _csv_bytes(
                project_key,
                stage,
                issue_count=issue_count,
                comments_per_issue=comments_per_issue,
                pagination_comment_count=pagination_count,
                long_description_characters=selected.long_description_characters,
            )
            name = f"jira-{stage}-{project_key.lower()}.csv"
            (output_directory / name).write_bytes(payload)
            files.append(
                {
                    "name": name,
                    "project_key": project_key,
                    "stage": stage,
                    "issue_count": issues,
                    "comment_count": comments,
                    "maximum_comments_per_issue": pagination_count or comments_per_issue,
                    "content_sha256": hashlib.sha256(payload).hexdigest(),
                    "content_bytes": len(payload),
                }
            )
            totals[f"{stage}_issue_count"] += issues
            totals[f"{stage}_comment_count"] += comments
    manifest: dict[str, Any] = {
        "schema_version": "jira-trial-population-manifest-v1",
        "projects": [{"key": key, "name": name} for key, name, _ in PROJECTS],
        **totals,
        "files": files,
    }
    serialized = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    (output_directory / "manifest.json").write_text(serialized, encoding="utf-8")
    return manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--canary-issues-per-project", type=int, default=10)
    parser.add_argument("--canary-comments-per-issue", type=int, default=3)
    parser.add_argument("--load-issues-per-project", type=int, default=500)
    parser.add_argument("--load-comments-per-issue", type=int, default=10)
    parser.add_argument("--pagination-comment-count", type=int, default=120)
    parser.add_argument("--long-description-characters", type=int, default=18_000)
    return parser


def main() -> None:
    args = _parser().parse_args()
    profile = PopulationProfileV1(
        canary_issues_per_project=args.canary_issues_per_project,
        canary_comments_per_issue=args.canary_comments_per_issue,
        load_issues_per_project=args.load_issues_per_project,
        load_comments_per_issue=args.load_comments_per_issue,
        pagination_comment_count=args.pagination_comment_count,
        long_description_characters=args.long_description_characters,
    )
    manifest = generate_population(args.output_directory, profile=profile)
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
