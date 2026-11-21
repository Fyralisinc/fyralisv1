"""Official-shaped TDLib removal crosses existing managed RawV3/current native boundary."""

import pytest

from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from tests.app import test_telegram_native_prethink_postgres as native
from tests.connectors.test_telegram_access_updates import sdk_access_page


@pytest.mark.postgres
def test_official_own_banned_update_rawv3_denies_current_reads_and_publication(
    tmp_path, monkeypatch
):
    original = native._bundle
    observed = []

    def bundle(provider=None, *, configuration=None, method="history_page"):
        events = (provider or {}).get("events", [])
        if (
            events
            and events[0].get("resource_kind") == "dialog"
            and events[0].get("lifecycle_state") == "revoked"
        ):
            page, payload, exact, client = sdk_access_page(configuration)
            assert payload["events"] == events
            assert exact.raw
            assert client.requests == [
                {"@type": "getChat", "chat_id": configuration.selected_dialogs[0].chat_id}
            ]
            observed.append(page.item_count)
            return telegram_raw_page_bundle_v1(configuration, page)
        return original(provider, configuration=configuration, method=method)

    monkeypatch.setattr(native, "_bundle", bundle)
    native._exercise_telegram_native_boundary(tmp_path, monkeypatch)
    assert observed == [1]
