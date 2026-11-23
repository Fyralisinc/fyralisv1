"""Local adapter capabilities must support inspection and review without source writes."""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from fyralis.foundation import FrozenClock
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation
from tests.support import alpen_alerting as case
from tests.tools.test_dispatch import NOW, P


@pytest.fixture
def world(tmp_path):
    with patch.object(
        case, "LocalReplay", return_value=SimpleNamespace(output=tmp_path / "replay")
    ):
        value = case.AlertWorld(tmp_path, tmp_path)
    value.checkout.mkdir(parents=True)
    for name in case.MUTABLE:
        p = value.checkout / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(f"line-{i}" for i in range(1, 251)) + "\n")
    return value


def test_inspection_has_an_explicit_continuation_without_guessing_another_substring(world):
    first = world.inspect(
        None,
        case.Inspect(
            resource_id="company-files",
            work_id="w",
            path="common/errors.go",
            start_line=1,
            lines=100,
        ),
    )
    assert first.first_line == 1 and first.next_line == 101
    second = world.inspect(
        None,
        case.Inspect(
            resource_id="company-files",
            work_id="w",
            path="common/errors.go",
            start_line=first.next_line,
            lines=100,
        ),
    )
    assert second.first_line == 101 and second.text.splitlines()[0] == "line-101"
    final = world.inspect(
        None,
        case.Inspect(
            resource_id="company-files",
            work_id="w",
            path="common/errors.go",
            start_line=second.next_line,
            lines=100,
        ),
    )
    assert final.next_line is None and final.text.splitlines()[-1] == "line-250"


@pytest.mark.parametrize("source_name", [*case.MUTABLE, "go.mod"])
def test_source_inspection_cannot_follow_a_symlink_outside_its_owned_checkout(
    world, tmp_path, source_name
):
    outside = tmp_path / "unrelated"
    outside.write_text("unrelated private canary")
    target = world.checkout / source_name
    target.unlink(missing_ok=True)
    target.symlink_to(outside)
    with pytest.raises(case.ToolRejected, match=r"regular|scope|symlink"):
        world.inspect(
            None, case.Inspect(resource_id="company-files", work_id="w", path=source_name)
        )


def test_reviewable_exact_patch_is_a_read_only_native_result(world):
    before = {p: (world.checkout / p).read_bytes() for p in case.MUTABLE}
    ref = case.PREPARE
    connection = ToolConnection(
        connection_id="local",
        tenant_id=P.tenant_id,
        provider="local",
        actor_id="owner",
        generation=1,
    )
    grant = ToolGrant(
        grant_id="draft-only",
        issuer_id="owner",
        tenant_id=P.tenant_id,
        principal_id=P.principal_id,
        tool=ref,
        connection_id="local",
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({"company-files"}),
        valid_until=NOW + timedelta(hours=1),
    )
    dispatcher = ToolDispatcher(
        connections=lambda key: connection, grants=lambda p, t: grant, clock=FrozenClock(NOW)
    )
    binding = next(b for b in case.bindings(world, "local", P.tenant_id) if b.ref == ref)
    assert binding.effect == "read"
    dispatcher.register(binding)
    args = case.Patch(
        resource_id="company-files",
        work_id="w",
        source_revision=case.revision(world.checkout),
        edits=(case.Edit(path="common/errors.go", before="line-1\n", after="reviewed-line-1\n"),),
    )
    result = dispatcher.invoke(
        P, ToolInvocation(command_id="prepare", tool=ref, arguments_json=args.model_dump_json())
    )
    assert result.status == "completed"
    data = json.loads(result.data_json)
    assert data["ready"] and data["patch"] == args.model_dump(mode="json")
    assert before == {p: (world.checkout / p).read_bytes() for p in case.MUTABLE}
    assert not world.path.exists()
    bad = args.model_copy(update={"source_revision": "stale"})
    result = dispatcher.invoke(
        P, ToolInvocation(command_id="stale", tool=ref, arguments_json=bad.model_dump_json())
    )
    assert result.status == "rejected" and result.feedback.code == "source_changed"
    assert before == {p: (world.checkout / p).read_bytes() for p in case.MUTABLE}
