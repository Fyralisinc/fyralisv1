import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from fyralis.app.jira_byoc_broker import (
    JiraBrokerEnrollment,
    JiraBrokerError,
    JiraByocBroker,
    MemoryJiraBrokerStore,
)


class Provider:
    def __init__(self):
        self.exchanges = 0
        self.rotations = 0
        self.fail = False
        self.account = "account-a"

    def authorization_url(self, state):
        return "https://auth.atlassian.com/authorize?state=" + state

    def exchange(self, code):
        self.exchanges += 1
        if code == "bad":
            raise JiraBrokerError("provider_rejected")
        return self.result()

    def result(self):
        return {
            "account_id": self.account,
            "provider_bundle": "PRIVATE-REFRESH",
            "access_token": "access-" + str(self.rotations),
            "expires_at": 10000.0,
            "sites": [{"cloud_id": "site-a", "name": "QA", "site_url": "https://qa.atlassian.net"}],
        }

    def refresh(self, bundle):
        assert bundle == "PRIVATE-REFRESH"
        self.rotations += 1
        if self.fail:
            raise TimeoutError("unknown provider result")
        return self.result()


def setup():
    p = Provider()
    store = MemoryJiraBrokerStore()
    clock = [1000.0]
    enrollments = tuple(
        JiraBrokerEnrollment(
            d,
            "tenant-" + d,
            "jira-" + d,
            "https://" + d + ".example/oauth/jira/callback",
            hashlib.sha256(("secret-" + d).encode()).hexdigest(),
        )
        for d in ["a", "b"]
    )
    b = JiraByocBroker(store=store, provider=p, enrollments=enrollments, now=lambda: clock[0])
    return b, p, store, clock, enrollments


def authorize(b, e, code="good"):
    begun = b.begin(
        e,
        generation=1,
        return_state="local-state-" + "x" * 32,
        challenge=hashlib.sha256(b"verifier").hexdigest(),
    )
    state = parse_qs(urlsplit(begun["authorization_url"]).query)["state"][0]
    url = b.callback(state_token=state, code=code)
    handoff = parse_qs(urlsplit(url).query)["code"][0]
    return state, handoff


def test_core_success_has_no_refresh_secret_and_single_use_handoff():
    b, p, _, _, (a, other) = setup()
    assert b.authenticate("a", "secret-a") == a
    with pytest.raises(JiraBrokerError):
        b.authenticate("a", "secret-b")
    state, code = authorize(b, a)
    for e, verifier in [(other, "verifier"), (a, "wrong")]:
        with pytest.raises(JiraBrokerError):
            b.redeem(e, generation=1, code=code, verifier=verifier)
    lease = b.redeem(a, generation=1, code=code, verifier="verifier")
    assert "PRIVATE-REFRESH" not in json.dumps(lease)
    assert lease["tenant_id"] == "tenant-a"
    with pytest.raises(JiraBrokerError):
        b.redeem(a, generation=1, code=code, verifier="verifier")
    with pytest.raises(JiraBrokerError):
        b.callback(state_token=state, code="good")
    assert p.exchanges == 1


def test_expiry_failure_correction_and_account_ownership():
    b, _p, _, clock, (a, other) = setup()
    with pytest.raises(JiraBrokerError):
        authorize(b, a, "bad")
    _, code = authorize(b, a)
    clock[0] += 301
    with pytest.raises(JiraBrokerError):
        b.redeem(a, generation=1, code=code, verifier="verifier")
    _, code = authorize(b, a)
    lease = b.redeem(a, generation=1, code=code, verifier="verifier")
    with pytest.raises(JiraBrokerError, match="account_already_linked"):
        authorize(b, other)
    assert lease["grant_id"]


def test_refresh_revision_fencing_unknown_result_and_successor():
    b, p, _, _, (a, other) = setup()
    _, code = authorize(b, a)
    lease = b.redeem(a, generation=1, code=code, verifier="verifier")
    gid = lease["grant_id"]
    with pytest.raises(JiraBrokerError):
        b.token(other, generation=1, grant_id=gid, known_revision=1)
    newer = b.token(a, generation=1, grant_id=gid, known_revision=1, force_refresh=True)
    assert newer["revision"] == 2 and p.rotations == 1
    assert b.token(a, generation=1, grant_id=gid, known_revision=1, force_refresh=True) == newer
    assert p.rotations == 1
    p.fail = True
    with pytest.raises(TimeoutError):
        b.token(a, generation=1, grant_id=gid, known_revision=2, force_refresh=True)
    with pytest.raises(JiraBrokerError, match="refresh_pending"):
        b.token(a, generation=1, grant_id=gid, known_revision=2)
    assert p.rotations == 2
    b.retire(a, generation=1)
    with pytest.raises(JiraBrokerError, match="stale_generation"):
        b.token(a, generation=1, grant_id=gid, known_revision=2)
    # Fresh consent in the successor is explicit, not implicit grant transfer.
    b.begin(
        a,
        generation=2,
        return_state="next-state-" + "x" * 32,
        challenge=hashlib.sha256(b"next").hexdigest(),
    )
