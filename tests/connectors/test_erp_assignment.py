from datetime import timedelta

import pytest
from pydantic import ValidationError
from test_erp_spool import assignment, completion


def test_assignment_closed_bounded_scope_and_expiry():
    a = assignment()
    a.require_local_scope(company_id="synthetic_company_a", now=a.expires_at - timedelta(seconds=1))
    for changed in [
        {"tenant_id": "synthetic_company_b"},
        {"source_instance_id": "erp_synthetic:foreign"},
        {"configuration_reference": "synthetic://synthetic_company_b/semantic"},
    ]:
        with pytest.raises(ValueError, match="scope or expiry"):
            a.model_copy(update=changed).require_local_scope(
                company_id="synthetic_company_a", now=a.expires_at - timedelta(seconds=1)
            )
    with pytest.raises(ValueError, match="expiry"):
        a.require_local_scope(company_id="synthetic_company_a", now=a.expires_at)
    for changed in [
        {"payload_limit": 65537},
        {"record_limit": 9},
        {"page_limit": 2},
        {"provider_secret": "forbidden"},
    ]:
        with pytest.raises(ValidationError):
            type(a).model_validate({**a.model_dump(), **changed})
    assert a.lease_proof not in repr(a)
    c = completion(a)
    assert c.exact_bytes() == b"SENTINEL_FABRICATED_PRIVATE_RESPONSE"
    with pytest.raises(ValueError, match="integrity"):
        c.model_copy(update={"raw_digest": "0" * 64}).exact_bytes()
