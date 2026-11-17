"""Only native source owners receive new provider credentials and private Telegram state."""

from tests.deployment.test_collaboration_managed_source_profile import (
    ROLES,
    documents,
    index,
    mounted_secrets,
    pod,
)


def test_chat_hr_source_keys_and_verifiers_have_exact_existing_owners():
    docs = index(documents())
    expected = {
        "discord-bot-token": ({"onboarding", "poll"}, "discord", "credential"),
        "telegram-app-credentials": ({"onboarding", "poll"}, "telegram-app", "credential"),
        "ashby-api-token": ({"onboarding", "poll"}, "ashby", "credential"),
        "hibob-service-user": ({"onboarding", "poll"}, "hibob", "credential"),
        "ashby-webhook": ({"onboarding", "webhook"}, "ashby-webhook", "webhook-signing-secret"),
        "hibob-webhook": ({"onboarding", "webhook"}, "hibob-webhook", "webhook-signing-secret"),
    }
    for role in ROLES:
        spec = pod(docs, role)
        secrets = mounted_secrets(spec)
        for name, (owners, suffix, key) in expected.items():
            assert (name in secrets) == (role in owners)
            if role in owners:
                assert secrets[name]["readOnly"] is True
                assert secrets[name]["mountPath"] == "/var/run/secrets/fyralis/" + suffix
                volume = next(v["secret"] for v in spec["volumes"] if v["name"] == name)
                assert volume["defaultMode"] == 0o400 and volume["optional"] is True
                assert volume["items"] == [{"key": key, "path": key}]
        for container in spec["containers"] + spec.get("initContainers", []):
            assert not any(
                field["name"].startswith("FYRALIS_TELEGRAM_") for field in container.get("env", [])
            )  # The managed SDK mapping is resolved from its mounted versioned bundle.
            assert not any(
                source.get("secretRef", {}).get("name") in expected
                for source in container.get("envFrom", [])
            )


def test_fresh_private_telegram_volume_is_never_shared_with_metadata_readers():
    docs = index(documents())
    claim = docs[("PersistentVolumeClaim", "telegram-private")]
    assert claim["spec"]["accessModes"] == ["ReadWriteOnce"]
    assert claim["spec"]["resources"]["requests"]["storage"] == "1Gi"
    for role in ROLES:
        spec = pod(docs, role)
        owners = role in {"onboarding", "poll"}
        volume = [v for v in spec["volumes"] if v["name"] == "telegram-private"]
        assert bool(volume) == owners
        if not owners:
            continue
        assert volume == [
            {"name": "telegram-private", "persistentVolumeClaim": {"claimName": "telegram-private"}}
        ]
        main = next(c for c in spec["containers"] if c["name"] == "role")
        mount = next(m for m in main["volumeMounts"] if m["name"] == "telegram-private")
        assert mount == {
            "name": "telegram-private",
            "mountPath": "/var/lib/fyralis/telegram",
            "readOnly": False,
        }
        initializer = next(
            c for c in spec["initContainers"] if c["name"] == "prepare-telegram-private"
        )
        assert initializer["volumeMounts"] == [mount]
        program = initializer["command"][-1]
        assert 'root / "session"' in program and 'root / "app-staging"' in program
        assert "0o700" in program and "is_symlink" in program
        assert "/state" not in program and "/home/" not in program
