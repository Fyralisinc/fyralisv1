import io
import json
import time

from pydantic import SecretStr

from fyralis.app.jira_byoc_provider import AtlassianJiraBrokerProvider


def test_official_provider_adapter_keeps_exchange_refresh_secrets_inside_service():
    requests = []

    class Opener:
        def open(self, request, timeout):
            requests.append(request)
            if request.full_url.endswith("/oauth/token"):
                return io.BytesIO(
                    json.dumps(
                        {
                            "access_token": "access",
                            "refresh_token": "PRIVATE-REFRESH",
                            "expires_in": 3600,
                            "token_type": "Bearer",
                        }
                    ).encode()
                )
            if request.full_url.endswith("/accessible-resources"):
                return io.BytesIO(
                    json.dumps(
                        [
                            {
                                "id": "site",
                                "name": "QA",
                                "url": "https://qa.atlassian.net",
                                "scopes": ["read:jira-user", "read:jira-work"],
                            }
                        ]
                    ).encode()
                )
            assert request.full_url == "https://api.atlassian.com/ex/jira/site/rest/api/3/myself"
            return io.BytesIO(b'{"accountId":"account-qa"}')

    provider = AtlassianJiraBrokerProvider(
        origin="https://auth.fyralis.example",
        client_id="publisher-id",
        client_secret=SecretStr("PUBLISHER-SECRET"),
    )
    provider._oauth._opener = Opener()
    first = provider.exchange("one-use-code")
    second = provider.refresh(first["provider_bundle"])
    assert first["account_id"] == second["account_id"] == "account-qa"
    assert first["expires_at"] > time.time() + 300
    exchange = [r for r in requests if r.full_url.endswith("/oauth/token")]
    assert len(exchange) == 2
    assert all(json.loads(r.data)["client_secret"] == "PUBLISHER-SECRET" for r in exchange)
    assert json.loads(exchange[1].data)["refresh_token"] == "PRIVATE-REFRESH"
    assert all("/issue" not in r.full_url and "/search" not in r.full_url for r in requests)
