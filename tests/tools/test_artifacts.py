import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.foundation import AccessLabel
from fyralis.tools import ToolRejected
from tests.tools.test_dispatch import P


def service(tmp_path):
    return WorkArtifactService(
        {
            "local": (
                tmp_path,
                AccessLabel(tenant_id=P.tenant_id, required_compartments=P.compartments),
            )
        },
        authorize=lambda p, r: p == P,
    )


def test_immutable_head_correction_replay_restart_and_a_b_a(tmp_path):
    s = service(tmp_path)
    a = s.put(P, "a", "local", "orders", b"A", "text/plain")
    with pytest.raises(ToolRejected, match="expected_revision"):
        s.put(P, "wrong", "local", "orders", b"B", "text/plain")
    b = s.put(P, "b", "local", "orders", b"B", "text/plain", expected_revision=a.logical_revision)
    c = s.put(P, "c", "local", "orders", b"A", "text/plain", expected_revision=b.logical_revision)
    assert (a.logical_revision, b.logical_revision, c.logical_revision) == (1, 2, 3)
    assert a.sha256 == c.sha256 and a != c
    restored = service(tmp_path)
    assert restored.read(P, a) == b"A"
    assert restored.receipt(P, "local", "a") == a
    assert restored.put(P, "a", "local", "orders", b"A", "text/plain") == a
    assert not restored.is_current(P, a) and restored.is_current(P, c)
    with pytest.raises(ToolRejected, match="another artifact"):
        restored.put(P, "a", "local", "orders", b"changed", "text/plain")


def test_lost_ack_is_read_only_and_unpublished_manifest_is_not_confirmed(tmp_path, monkeypatch):
    s = service(tmp_path)
    write = s._write

    def fail(path, raw, **kw):
        if "heads" in path.parts:
            raise OSError("controlled failure before head publication")
        return write(path, raw, **kw)

    monkeypatch.setattr(s, "_write", fail)
    with pytest.raises(OSError):
        s.put(P, "lost", "local", "packet", b"draft", "text/plain")
    assert service(tmp_path).receipt(P, "local", "lost") is None
    with pytest.raises(PermissionError, match="never published"):
        service(tmp_path).reference(P, "local", "packet", 1)
    fresh = service(tmp_path)
    ref = fresh.put(P, "other", "local", "packet", b"correct", "text/plain")
    assert fresh.receipt(P, "local", "lost") is None
    assert fresh.receipt(P, "local", "other") == ref


def test_derived_custody_physical_currentness_and_revocation(tmp_path):
    allowed = {"local"}
    s = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: r in allowed,
    )
    (tmp_path / "source.csv").write_bytes(b"id,n\nx,1\n")
    source = s.put(
        P,
        "source",
        "local",
        "source",
        (tmp_path / "source.csv").read_bytes(),
        "text/csv",
        imported_path="source.csv",
    )
    out = s.put(P, "out", "local", "report", b"Result", "text/plain", sources=(source,))
    assert s.is_current(P, out)
    (tmp_path / "source.csv").write_bytes(b"id,n\nx,2\n")
    assert not s.is_current(P, out) and s.read(P, out) == b"Result"
    allowed.clear()
    with pytest.raises(PermissionError):
        s.read(P, out)
    allowed.add("local")
    assert s.read(P, out) == b"Result"


def test_tampering_paths_empty_and_bounded_preview(tmp_path):
    s = service(tmp_path)
    empty = s.put(P, "empty", "local", "empty", b"", "text/plain")
    assert s.read(P, empty) == b""
    ref = s.put(P, "large", "local", "large", b"x" * 300000, "text/plain")
    view = s.preview(P, ref)
    assert len(view.text) == 8000 and view.processing_complete and not view.preview_complete
    for path in ["../escape", "/outside", ".fyralis-managed/blobs/changed", ".git/config"]:
        with pytest.raises(ToolRejected):
            s.location(P, "local", path)
    (tmp_path / "link").symlink_to(tmp_path.parent)
    with pytest.raises(ToolRejected):
        s.location(P, "local", "link/x")
    blob = tmp_path / ".fyralis-managed" / "blobs" / ref.sha256
    blob.write_bytes(b"tamper")
    with pytest.raises(PermissionError, match="custody"):
        s.read(P, ref)


def test_installed_workspace_root_cannot_be_replaced_by_symlink(tmp_path):
    workspace, outside = tmp_path / "workspace", tmp_path / "outside"
    workspace.mkdir()
    outside.mkdir()
    s = service(workspace)
    ref = s.put(P, "before", "local", "packet", b"original", "text/plain")
    workspace.rename(tmp_path / "original-root")
    workspace.symlink_to(outside, target_is_directory=True)
    with pytest.raises(PermissionError):
        s.put(P, "root-switch", "local", "packet", b"redirected", "text/plain")
    with pytest.raises(PermissionError):
        s.read(P, ref)
    assert not (outside / ".fyralis-managed").exists()
    workspace.unlink()
    (tmp_path / "original-root").rename(workspace)
    assert s.read(P, ref) == b"original"


def test_current_workspace_and_transitive_source_restrictions_preserve_original_manifests(tmp_path):
    import hashlib

    import pytest

    from fyralis.app.work_artifacts import WorkArtifactService
    from fyralis.foundation import AccessLabel
    from tests.tools.test_dispatch import P

    public = AccessLabel(tenant_id=P.tenant_id)
    private = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    roots = {key: tmp_path / key for key in ("source", "derived", "private")}
    for path in roots.values():
        path.mkdir()
    s = WorkArtifactService(
        {key: (path, private if key == "private" else public) for key, path in roots.items()},
        authorize=lambda p, r: True,
    )
    source = s.put(P, "original", "source", "source.txt", b"Original bytes", "text/plain")
    derived = s.put(
        P, "derived", "derived", "derived.txt", b"Derived bytes", "text/plain", sources=(source,)
    )
    original = {
        path: hashlib.sha256(path.read_bytes()).hexdigest() for path in tmp_path.rglob("*.json")
    }
    s.workspaces["source"] = (roots["source"], private)
    assert s.manifest(P, source).access == private
    assert s.manifest(P, derived).access == private
    with pytest.raises(PermissionError):
        s.put(
            P,
            "public-copy",
            "derived",
            "public-copy.txt",
            b"Copy",
            "text/plain",
            sources=(derived,),
        )
    copied = s.put(
        P, "private-copy", "private", "private-copy.txt", b"Copy", "text/plain", sources=(derived,)
    )
    assert s.read(P, copied) == b"Copy" and s.read(P, source) == b"Original bytes"
    assert all(
        hashlib.sha256(path.read_bytes()).hexdigest() == digest for path, digest in original.items()
    )
