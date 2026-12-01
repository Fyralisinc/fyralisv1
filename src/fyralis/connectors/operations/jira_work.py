"""Scoped Jira discovery/creation and directed links over the same action journal."""

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any, cast

from pydantic import Field

from fyralis.connectors.operations.company import OperationalHttpClient, ProviderRecord
from fyralis.connectors.operations.read_feedback import with_source_read_feedback
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import confirmed_readback


class ProjectInput(Contract):
    resource_id: str = Field(pattern=r"^project:[0-9]{1,30}$")


class IssueSearch(ProjectInput):
    text: str = Field(min_length=1, max_length=500)
    cursor: str | None = Field(default=None, max_length=2000)


class IssueCreate(ProjectInput):
    issue_type_id: str = Field(pattern=r"^[0-9]{1,30}$")
    summary: str = Field(min_length=1, max_length=255)
    # Preserve existing title-only v1 journal identities, including reconciliation.
    description: str | None = Field(
        default=None, min_length=1, max_length=20000, exclude_if=lambda value: value is None
    )


class IssueLink(Contract):
    resource_id: str = Field(pattern=r"^[0-9]{1,30}$")
    outward_issue_id: str = Field(pattern=r"^[0-9]{1,30}$")
    link_type_id: str = Field(pattern=r"^[0-9]{1,30}$")


def jira_work_bindings(
    connection_id: str,
    client: OperationalHttpClient,
    labels: Mapping[str, AccessLabel],
    *,
    project_issue_types: Mapping[str, frozenset[str]],
) -> tuple[ToolBinding, ...]:
    # Project labels must conservatively cover every returned/created issue, including any
    # provider-side issue security restrictions. Host installation owns that classification.
    installed, types = dict(labels), dict(project_issue_types)

    def resolve(
        context: ToolContext, value: Contract, *, write: bool = False
    ) -> tuple[ToolResource, ...]:
        args = cast(ProjectInput | IssueLink, value)
        ids: tuple[str, ...] = (args.resource_id,)
        if isinstance(args, IssueLink):
            ids = (*ids, args.outward_issue_id)
            if args.resource_id == args.outward_issue_id:
                raise ToolRejected("self_link", "Choose two different native issue IDs.")
        if any(key not in installed for key in ids):
            raise ToolRejected("resource_not_installed", "Choose installed native resources.")
        return tuple(
            ToolResource(
                connection_id=connection_id,
                resource_id=key,
                role=("destination" if index else "target") if write else "input",
                label=installed[key],
            )
            for index, key in enumerate(ids)
        )

    def issue(native_id: str) -> dict[str, Any]:
        payload = client.get(
            "/rest/api/3/issue/" + native_id,
            query={"fields": "project,issuetype,summary,description,issuelinks"},
        ).payload
        if payload.get("id") != native_id or not isinstance(payload.get("fields"), dict):
            raise ValueError("Jira native issue identity/fields mismatch")
        return payload

    def search(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueSearch, value)
        project = args.resource_id.split(":")[1]
        # JSON string encoding is also the quoted JQL literal encoding for quote/backslash.
        # No caller-supplied JQL expression can escape the host-issued project predicate.
        query: dict[str, str | int] = {
            "jql": f"project = {project} AND text ~ {json.dumps(args.text)}",
            "fields": "summary,description,status,project,updated",
            "maxResults": 100,
        }
        if args.cursor is not None:
            query["nextPageToken"] = args.cursor
        payload = client.get("/rest/api/3/search/jql", query=query).payload
        items, cursor, last = (
            payload.get("issues"),
            payload.get("nextPageToken"),
            payload.get("isLast"),
        )
        if not isinstance(items, list) or type(last) is not bool:
            raise ValueError("Jira search completeness was not established")
        if any(
            not isinstance(item, dict)
            or item.get("fields", {}).get("project", {}).get("id") != project
            for item in items
        ):
            raise ValueError("Search returned an issue outside its installed project")
        if not last and (not isinstance(cursor, str) or not cursor or cursor == args.cursor):
            raise ValueError("Jira search cursor made no progress")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=project,
            content_json=canonical_json(payload),
            complete=last,
            next_cursor=None if last else cast(str, cursor),
        )

    def confirm_create(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(IssueCreate, value)
        native_id = json.loads(context.acknowledgment_json)["native_id"]
        if not isinstance(native_id, str) or not native_id.isdecimal():
            raise ValueError("Invalid acknowledged issue identity")
        payload = issue(native_id)
        fields = payload["fields"]
        if (
            fields.get("project", {}).get("id") != args.resource_id.split(":")[1]
            or fields.get("issuetype", {}).get("id") != args.issue_type_id
            or fields.get("summary") != args.summary
            or (args.description is not None and fields.get("description") != description(args))
        ):
            raise ValueError("Created issue fields did not match independent readback")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=native_id,
            content_json=canonical_json(payload),
            complete=True,
        )

    def description(args: IssueCreate) -> dict[str, Any]:
        return {
            "type": "doc",
            "version": 1,
            "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": args.description}]}
            ],
        }

    def create(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueCreate, value)
        if args.issue_type_id not in types.get(args.resource_id, frozenset()):
            raise ToolRejected("issue_type_not_installed", "Select an installed issue type ID.")
        context.check_dispatch()
        payload = client.post_json(
            "/rest/api/3/issue",
            {
                "fields": {
                    "project": {"id": args.resource_id.split(":")[1]},
                    "issuetype": {"id": args.issue_type_id},
                    "summary": args.summary,
                    **({"description": description(args)} if args.description is not None else {}),
                }
            },
        ).payload
        native_id = payload.get("id")
        if not isinstance(native_id, str) or not native_id.isdecimal():
            raise ValueError("Created issue acknowledgment missing native ID")
        ack = canonical_json({"native_id": native_id})
        context.acknowledge(ack)
        result = confirm_create(replace(context, acknowledgment_json=ack), args)
        assert result is not None
        return result

    def confirm_link(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(IssueLink, value)
        # An issueLink POST returns no ID. Read both native endpoints and require the same
        # directed relation ID on each; never resend the write to find out whether it worked.
        inward, outward = issue(args.resource_id), issue(args.outward_issue_id)

        def links(payload: dict[str, Any], field: str, target: str) -> set[str]:
            return {
                link["id"]
                for link in payload["fields"].get("issuelinks", [])
                if link.get("type", {}).get("id") == args.link_type_id
                and link.get(field, {}).get("id") == target
                and isinstance(link.get("id"), str)
            }

        ids = links(inward, "outwardIssue", args.outward_issue_id) & links(
            outward, "inwardIssue", args.resource_id
        )
        if len(ids) != 1:
            raise ValueError("A unique directed issue relation could not be confirmed")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=next(iter(ids)),
            content_json=canonical_json({"inward": inward, "outward": outward}),
            complete=True,
        )

    def link(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueLink, value)
        issue(args.resource_id)
        issue(args.outward_issue_id)
        choices = client.get("/rest/api/3/issueLinkType").payload.get("issueLinkTypes")
        if not isinstance(choices, list) or not any(
            isinstance(item, dict) and item.get("id") == args.link_type_id for item in choices
        ):
            raise ToolRejected("invalid_link_type", "Read the current native link type IDs.")
        context.check_dispatch()
        client.post_json(
            "/rest/api/3/issueLink",
            {
                "inwardIssue": {"id": args.resource_id},
                "outwardIssue": {"id": args.outward_issue_id},
                "type": {"id": args.link_type_id},
            },
        )
        ack = args.model_dump_json()
        context.acknowledge(ack)
        result = confirm_link(replace(context, acknowledgment_json=ack), args)
        assert result is not None
        return result

    return (
        ToolBinding(
            ToolRef(tool_id="jira.issues.search", version=1),
            "Search one installed project, preserving cursor and completeness",
            "read",
            connection_id,
            IssueSearch,
            ProviderRecord,
            resolve,
            with_source_read_feedback(search),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.issue.create", version=1),
            "Create an issue in an installed project/type and confirm exact native fields",
            "write",
            connection_id,
            IssueCreate,
            ProviderRecord,
            lambda c, a: resolve(c, a, write=True),
            create,
            confirmed_readback(confirm_create),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.issue.link", version=1),
            "Link two installed native issues and independently confirm the directed relation",
            "write",
            connection_id,
            IssueLink,
            ProviderRecord,
            lambda c, a: resolve(c, a, write=True),
            link,
            confirmed_readback(confirm_link),
        ),
    )
