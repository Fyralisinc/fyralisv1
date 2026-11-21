"""App-bundle saves need directory projection and exact onboarding-only custody."""

import copy
import os

import pytest
import yaml

from tests.deployment.test_collaboration_managed_source_profile import (
    BASE,
    ROLES,
    documents,
    index,
    mounted_secrets,
    pod,
)
from tests.deployment.test_notion_webhook_setup_helm import render, resource, values

APPS = ("slack-app", "jira-publisher-app")


def projection(name, *, writable):
    return {
        "name": name,
        "key": "credential",
        "mountPath": "/var/run/secrets/fyralis/" + name,
        "directoryMount": True,
        "optional": True,
        "writable": writable,
    }


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_generic_directory_projection_bootstraps_exact_writers_and_readonly_poll(tmp_path):
    config = values()
    config["sourceOnboarding"]["apiServerNetwork"] = {"cidr": "10.96.0.1/32", "port": 443}
    writable = [projection(name, writable=True) for name in APPS]
    writable.append(projection("approved-google-key", writable=True))
    config["sourceOnboarding"]["credentialSecrets"] = [
        *writable,
        projection("read-only-context", writable=False),
    ]
    config["roles"]["pollBackfill"]["runtime"]["credentialSecrets"] = [
        projection(name, writable=False) for name in APPS
    ]
    docs = render(tmp_path, config)
    for role in ("source-onboarding", "poll-backfill"):
        spec = resource(docs, "Deployment", role)["spec"]["template"]["spec"]
        mounts = {m["mountPath"]: m for m in spec["containers"][0]["volumeMounts"]}
        volumes = {v["name"]: v for v in spec["volumes"]}
        for name in APPS:
            mount = mounts["/var/run/secrets/fyralis/" + name]
            assert mount["readOnly"] is True and "subPath" not in mount
            assert volumes[mount["name"]]["secret"] == {
                "secretName": name,
                "defaultMode": 0o440,
                "optional": True,
                "items": [{"key": "credential", "path": "credential"}],
            }
    rule = resource(docs, "Role", "source-onboarding")["rules"][0]
    assert set(rule["resourceNames"]) == {*APPS, "approved-google-key", "notion-webhook-signing"}
    assert rule["resources"] == ["secrets"] and rule["verbs"] == ["patch"]
    assert (
        resource(docs, "RoleBinding", "source-onboarding")["subjects"][0]["namespace"]
        == "fyralis-contract"
    )
    assert resource(docs, "Role", "poll-backfill")["rules"] == []
    from scripts.check_deployment import validate_rendered_documents

    assert validate_rendered_documents(docs) == []


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_legacy_file_projection_defaults_and_egress_remain_unchanged(tmp_path):
    config = values()
    config["sourceOnboarding"]["apiServerNetwork"] = {"cidr": "10.96.0.1/32", "port": 443}
    before = render(tmp_path, config)
    legacy = resource(before, "Deployment", "source-onboarding")["spec"]["template"]["spec"]
    mount = next(m for m in legacy["containers"][0]["volumeMounts"] if m["name"] == "credential-0")
    assert mount["subPath"] == "credential"
    assert (
        "optional"
        not in next(v for v in legacy["volumes"] if v["name"] == "credential-0")["secret"]
    )
    changed = copy.deepcopy(config)
    changed["sourceOnboarding"]["credentialSecrets"].append(projection("slack-app", writable=True))
    after = render(tmp_path, changed)
    assert resource(before, "NetworkPolicy", "source-onboarding") == resource(
        after, "NetworkPolicy", "source-onboarding"
    )
    assert not any(d["kind"] == "Secret" and d["metadata"]["name"] in APPS for d in after)


def test_local_optional_app_slots_are_onboarding_poll_only_and_patch_is_exact():
    docs = index(documents())
    for role in ROLES:
        spec = pod(docs, role)
        secrets = mounted_secrets(spec)
        for name in APPS:
            assert (name in secrets) == (role in {"onboarding", "poll"})
            if name in secrets:
                assert secrets[name] == {
                    "mountPath": "/var/run/secrets/fyralis/" + name,
                    "name": name,
                    "readOnly": True,
                }
                secret = next(v["secret"] for v in spec["volumes"] if v["name"] == name)
                assert secret["optional"] is True
                assert secret["items"] == [{"key": "credential", "path": "credential"}]
    for (kind, name), doc in docs.items():
        if kind == "Role":
            granted = {n for rule in doc["rules"] for n in rule.get("resourceNames", [])}
            assert (set(APPS) <= granted) == (name == "onboarding")
    slots = list(
        yaml.safe_load_all((BASE.parent / "collaboration-app-bootstrap/slots.yaml").read_text())
    )
    assert {s["metadata"]["name"] for s in slots} == set(APPS)
    assert all(
        s["kind"] == "Secret"
        and s["metadata"]["namespace"] == "local-qualification"
        and s["data"] == {}
        and s["type"] == "Opaque"
        for s in slots
    )
    assert "collaboration-app-bootstrap" not in (BASE / "kustomization.yaml").read_text()
    overlay = yaml.safe_load(
        (BASE.parent / "collaboration-app-bootstrap/kustomization.yaml").read_text()
    )
    assert overlay["resources"] == ["../collaboration", "slots.yaml"]


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize("cidr", ["", "0.0.0.0/0", "10.96.0.0/24", "::/0"])
def test_writable_directory_requires_approved_single_host_api_egress_then_corrects(tmp_path, cidr):
    config = values()
    slot = projection("slack-app", writable=True)
    del slot["writable"]  # Default remains writable; cannot bypass network prerequisite.
    config["sourceOnboarding"]["credentialSecrets"] = [slot]
    config["sourceOnboarding"]["apiServerNetwork"] = {"cidr": cidr, "port": 443}
    with pytest.raises(RuntimeError):
        render(tmp_path, config)
    config["sourceOnboarding"]["apiServerNetwork"]["cidr"] = "10.96.0.1/32"
    docs = render(tmp_path, config)
    egress = resource(docs, "NetworkPolicy", "source-onboarding")["spec"]["egress"]
    assert {
        "to": [{"ipBlock": {"cidr": "10.96.0.1/32"}}],
        "ports": [{"protocol": "TCP", "port": 443}],
    } in egress


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_readonly_directory_needs_no_patch_or_new_api_egress_and_port_is_exact(tmp_path):
    config = values()
    config["notionWebhookSetup"]["enabled"] = False
    config["sourceOnboarding"]["credentialSecrets"] = [projection("slack-app", writable=False)]
    docs = render(tmp_path, config)
    assert resource(docs, "Role", "source-onboarding")["rules"] == []
    policy = resource(docs, "NetworkPolicy", "source-onboarding")["spec"]
    assert not any("ipBlock" in peer for rule in policy["egress"] for peer in rule["to"])
    config["sourceOnboarding"]["apiServerNetwork"] = {"cidr": "fd00::1/128", "port": 443}
    docs = render(tmp_path, config)
    assert any(
        peer.get("ipBlock", {}).get("cidr") == "fd00::1/128"
        for rule in resource(docs, "NetworkPolicy", "source-onboarding")["spec"]["egress"]
        for peer in rule["to"]
    )
    config["sourceOnboarding"]["apiServerNetwork"]["port"] = 80
    with pytest.raises(RuntimeError):
        render(tmp_path, config)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_full_preflight_accepts_only_configured_onboarding_api_host_and_corrects(tmp_path):
    from scripts.check_deployment import validate_rendered_documents

    config = values()
    config["notionWebhookSetup"]["enabled"] = False
    config["sourceOnboarding"]["credentialSecrets"] = [projection("slack-app", writable=True)]
    config["sourceOnboarding"]["apiServerNetwork"] = {"cidr": "10.96.0.1/32", "port": 443}
    docs = render(tmp_path, config)
    assert validate_rendered_documents(docs) == []
    for fault in ("changed_host", "wide_host", "port", "extra_target", "unmarked"):
        changed = copy.deepcopy(docs)
        policy = resource(changed, "NetworkPolicy", "source-onboarding")
        rule = next(r for r in policy["spec"]["egress"] if "ipBlock" in r["to"][0])
        if fault == "changed_host":
            rule["to"][0]["ipBlock"]["cidr"] = "10.96.0.2/32"
        elif fault == "wide_host":
            policy["metadata"]["annotations"]["fyralis.io/credential-api-server-cidr"] = "0.0.0.0/0"
            rule["to"][0]["ipBlock"]["cidr"] = "0.0.0.0/0"
        elif fault == "port":
            rule["ports"][0]["port"] = 80
        elif fault == "extra_target":
            rule["to"].append({"ipBlock": {"cidr": "10.96.0.2/32"}})
        else:
            del policy["metadata"]["annotations"]
        assert validate_rendered_documents(changed), fault
    assert validate_rendered_documents(docs) == []
