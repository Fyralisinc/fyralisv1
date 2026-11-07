from fyralis.app.source_connection_catalog import SOURCE_CONNECTION_CATALOG
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_admin import (
    SourceOnboardingAdminService,
    SourceOnboardingBinding,
)


class SlackSetupAdapter:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        if snapshot.state is SourceConnectionStateV1.SETUP:
            return ("authorize",)
        if snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            return ("verify authority",)
        return ()

    def apply_action(
        self,
        *,
        action: str,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None:
        generation = lifecycle.snapshot.installation_generation
        if action == "authorize":
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="vault://tenant/slack/installation"
                ),
            )
            return
        if action == "verify authority":
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference="workspace-T123",
            )
            return
        raise ValueError("unsupported test action")


def service() -> SourceOnboardingAdminService:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="slack-installation",
        installation_generation=3,
        canary_item_limit=20,
    )
    return SourceOnboardingAdminService(
        bindings={
            "slack": SourceOnboardingBinding(
                lifecycle=lifecycle,
                adapter=SlackSetupAdapter(),
            )
        }
    )


def test_hub_lists_every_source_but_only_bound_sources_offer_actions() -> None:
    controller = service()

    cards = controller.list_sources()
    assert [card.key for card in cards] == [entry.source_key for entry in SOURCE_CONNECTION_CATALOG]
    assert cards[0].status == "Needs setup"
    slack = controller.get_source("slack")
    assert slack is not None
    assert slack.actions == ("authorize",)

    notion = controller.get_source("notion")
    assert notion is not None
    assert notion.status == "Setup adapter unavailable"
    assert notion.actions == ()


def test_bound_adapter_advances_only_the_current_generation_and_action() -> None:
    controller = service()

    controller.apply_action(source_key="slack", generation=3, action="authorize")
    detail = controller.get_source("slack")
    assert detail is not None
    assert detail.status == "Authorization ready"
    assert detail.actions == ("verify authority",)

    controller.apply_action(source_key="slack", generation=3, action="verify authority")
    verified = controller.get_source("slack")
    assert verified is not None
    assert verified.status == "Authority verified"
    assert verified.actions == ()


def test_unbound_stale_and_unavailable_actions_fail_closed() -> None:
    controller = service()

    try:
        controller.apply_action(source_key="notion", generation=1, action="authorize")
    except KeyError as error:
        assert "not installed" in str(error)
    else:
        raise AssertionError("unbound source action was accepted")

    try:
        controller.apply_action(source_key="slack", generation=2, action="authorize")
    except PermissionError as error:
        assert "generation" in str(error)
    else:
        raise AssertionError("stale source generation was accepted")

    try:
        controller.apply_action(source_key="slack", generation=3, action="activate")
    except ValueError as error:
        assert "not available" in str(error)
    else:
        raise AssertionError("unavailable source action was accepted")


def test_unknown_source_has_no_detail_and_unknown_binding_is_rejected() -> None:
    controller = service()
    assert controller.get_source("unknown") is None

    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="unknown",
        installation_generation=1,
        canary_item_limit=1,
    )
    try:
        SourceOnboardingAdminService(
            bindings={
                "unknown": SourceOnboardingBinding(
                    lifecycle=lifecycle,
                    adapter=SlackSetupAdapter(),
                )
            }
        )
    except ValueError as error:
        assert "outside the catalog" in str(error)
    else:
        raise AssertionError("out-of-catalog binding was accepted")


def test_multi_service_source_reports_partial_state_without_claiming_suite_activation() -> None:
    gmail = SourceConnectionLifecycleV1(
        connector_installation_id="gmail", installation_generation=1, canary_item_limit=1
    )
    calendar = SourceConnectionLifecycleV1(
        connector_installation_id="calendar", installation_generation=1, canary_item_limit=1
    )
    drive = SourceConnectionLifecycleV1(
        connector_installation_id="drive", installation_generation=1, canary_item_limit=1
    )
    gmail.record_authorization_ready(
        installation_generation=1,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://gmail"),
    )
    gmail.record_authority_verified(
        installation_generation=1, authority_reference="google:example"
    )
    gmail.record_scope_selected(
        installation_generation=1, scope_ids=("user@example.com",)
    )
    gmail.record_bounded_canary_passed(installation_generation=1, item_count=1)
    gmail.record_ready(installation_generation=1)
    gmail.activate(installation_generation=1)
    controller = SourceOnboardingAdminService(
        bindings={
            "google_workspace": SourceOnboardingBinding(
                lifecycle=gmail,
                adapter=SlackSetupAdapter(),
                components={"gmail": gmail, "calendar": calendar, "drive": drive},
            )
        }
    )

    detail = controller.get_source("google_workspace")
    assert detail is not None
    assert detail.status == "Partial setup"
    assert detail.current_step == "1 of 3 services started; 1 active."
    assert "one activation never enables another" in detail.next_action
