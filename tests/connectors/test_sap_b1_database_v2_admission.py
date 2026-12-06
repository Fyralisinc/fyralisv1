"""New V2 producer admission: no credential/process I/O before exact validation."""

import pytest

from fyralis.connectors.sap_b1.database_v2 import read_database_page_v2
from fyralis.connectors.sap_b1.extraction_v2 import encode_native_cursor_v2
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

from .test_sap_b1_database_metadata_v2 import config_v2
from .test_sap_b1_database_v2 import RealFixtureFactory, read, trace


def test_v2_profile_cursor_and_credentials_refuse_before_process_then_correct(
    tmp_path, monkeypatch
):
    config, path, contexts, resolved = config_v2(), tmp_path / "trace", [], []
    with monkeypatch.context() as scoped:
        scoped.setattr(
            "fyralis.connectors.sap_b1.database.multiprocessing.get_context", contexts.append
        )
        invalid = [
            config.model_copy(update={"resource": "Payments"}),
            config.model_copy(update={"query_set_version": "other"}),
            config.model_copy(update={"database": "OTHER"}),
            config.model_copy(
                update={"tls": config.tls.model_copy(update={"verify_certificate": False})}
            ),
            config.model_copy(
                update={"bounds": config.bounds.model_copy(update={"max_header_rows": 10})}
            ),
        ]
        for wrong in invalid:
            with pytest.raises(SapB1Failure, match="database_profile_mismatch"):
                read_database_page_v2(
                    wrong,
                    "",
                    resolved.append,
                    check_authority=lambda: None,
                    driver_factory=RealFixtureFactory(str(path)),
                )
        for wrong_cursor in (0, encode_native_cursor_v2(config_v2("BusinessPartners"), "A")):
            with pytest.raises(SapB1Failure, match="invalid_continuation"):
                read_database_page_v2(
                    config,
                    wrong_cursor,
                    resolved.append,
                    check_authority=lambda: None,
                    driver_factory=RealFixtureFactory(str(path)),
                )
        assert not resolved and not contexts and not trace(path)
        for field in ("user_name", "password"):
            for wrong in ("", None, 7, b"secret", "secret\x00marker", "secret" * 683):
                values = {
                    "company_db": config.company_db,
                    "user_name": "reader",
                    "password": "secret",
                }
                values[field] = wrong
                with pytest.raises(SapB1Failure) as caught:
                    read_database_page_v2(
                        config,
                        "",
                        lambda _, v=values: SapB1CredentialsV1(**v),
                        check_authority=lambda: None,
                        driver_factory=RealFixtureFactory(str(path)),
                    )
                assert str(caught.value) == "sap_b1 database_credentials_mismatch"
        assert not contexts and not trace(path)
    assert read(config, tmp_path / "corrected", count=1).cycle_complete
