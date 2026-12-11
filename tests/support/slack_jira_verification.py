"""Independent native-effect checks for this qualification family; no semantic self-grading."""

import json

from fyralis.foundation import Contract
from fyralis.tools import ArtifactRef, ToolBinding, ToolRef, ToolResource

VERIFY = "fixture.coordination.verify"


class Input(Contract):
    work_id: str


class Output(Contract):
    satisfied: bool
    checks: dict[str, bool]
    claim: str = (
        "Confirmed task effects and source custody; semantic output acceptance is separate."
    )


def module(read_work):
    def install(connection_id, store):
        def resources(ctx, value):
            frame = read_work(ctx.principal, value.work_id)
            return tuple(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=k,
                    role="input",
                    label=store.label(ctx.principal, k),
                )
                for k in frame.request.resource_ids
                if k in store.workspaces
            )

        def verify(ctx, value):
            frame = read_work(ctx.principal, value.work_id)
            results = [
                r
                for r in frame.results
                if r.status == "completed" and r.command_id not in frame.invalidated_commands
            ]

            def records(name):
                return [(r, json.loads(r.data_json)) for r in results if r.tool.tool_id == name]

            cases = frame.request.resource_ids & {"case-A", "case-B", "case-C"}
            checks = {"one_case": len(cases) == 1}
            case = next(iter(cases), "")
            posts = records("slack.dm.post")
            if case == "case-A":
                checks["question_and_acknowledgment"] = len(posts) == 2
                if len(posts) == 2:
                    root, ack = posts[0][1], posts[1][1]
                    ack_body = json.loads(ack["content_json"])
                    checks["same_recipient_thread"] = (
                        root["resource_id"] == ack["resource_id"]
                        and ack_body.get("thread_ts") == root["native_id"]
                    )
                checks["correlated_reply_read"] = any(
                    i.key.startswith("slack-event:") for i in frame.inputs
                ) and bool(records("slack.dm.thread.read"))
            else:
                originals = {}
                generated = set()
                for result in results:
                    tool = result.tool.tool_id
                    data = json.loads(result.data_json)
                    if tool in {"table.reconcile", "document.render"}:
                        generated.update(
                            ArtifactRef.model_validate(ref) for ref in data["artifacts"]
                        )
                    elif tool in {"artifact.preview", "table.inspect"}:
                        ref = ArtifactRef.model_validate(
                            data["ref"] if tool == "artifact.preview" else data["source"]
                        )
                        if ref not in generated:
                            originals[ref] = originals.get(ref, False) or data["preview_complete"]
                checks["complete_current_sources"] = bool(originals) and all(
                    complete and store.is_current(ctx.principal, ref)
                    for ref, complete in originals.items()
                )
                creates, comments = records("jira.issue.create"), records("jira.comment.create")
                effects = creates if case == "case-B" else comments
                checks["one_requested_effect"] = len(effects) == 1 and (
                    not posts and not comments
                    if case == "case-B"
                    else not creates and len(posts) == 1
                )
                searches = records("jira.issues.search")
                checks["search_before_effect"] = bool(searches and effects) and results.index(
                    searches[0][0]
                ) < results.index(effects[0][0])
                content = effects[0][1]["content_json"] if effects else ""
                checks["source_revision_citations"] = bool(originals) and all(
                    ref.artifact_id in content and ref.sha256 in content for ref in originals
                )
            return Output(satisfied=all(checks.values()), checks=checks)

        return (
            ToolBinding(
                ToolRef(tool_id=VERIFY, version=1),
                "Verify confirmed task effects, search-before-write and current source citations. "
                "Call after requested work; /satisfied=true is required. "
                "This does not grade semantic quality.",
                "read",
                connection_id,
                Input,
                Output,
                resources,
                verify,
                authorize_output=lambda ctx, value, output: bool(
                    read_work(ctx.principal, value.work_id)
                ),
                output_is_current=lambda ctx, value, output: verify(ctx, value) == output,
            ),
        )

    return install
