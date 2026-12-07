"""A real child exits after a valid page ACK and while attempting teardown."""

import multiprocessing
import os
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database import read_database_page
from fyralis.connectors.sap_b1.database_v2 import read_database_page_v2
from fyralis.connectors.sap_b1.extraction import decode_extraction
from fyralis.connectors.sap_b1.extraction_v2 import decode_native_extraction_v2
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1

from .test_sap_b1_database import FixtureFactory, db_config
from .test_sap_b1_database_metadata_v2 import config_v2
from .test_sap_b1_database_v2 import RealFixtureFactory, trace


@dataclass
class ExitOnCloseFactory:
    base: object

    def __call__(self, config, credentials):
        return ExitOnCloseSession(self.base(config, credentials))


@dataclass
class ExitOnCloseSession:
    base: object

    def identity(self):
        return self.base.identity()

    def schema(self):
        return self.base.schema()

    def select(self, sql, parameters):
        return self.base.select(sql, parameters)

    def cancel(self):
        return self.base.cancel()

    def close(self):
        self.base.close()
        assert multiprocessing.current_process().name != "MainProcess"
        os._exit(17)


def setup(version, path):
    if version == 1:
        return (
            db_config(),
            read_database_page,
            decode_extraction,
            FixtureFactory(str(path)),
            "ItemCode",
            5,
        )
    return (
        config_v2("Orders"),
        read_database_page_v2,
        decode_native_extraction_v2,
        RealFixtureFactory(str(path)),
        "DocEntry",
        6,
    )


@pytest.mark.parametrize("version", [1, 2])
def test_cleanup_pipe_eof_preserves_acknowledged_page_and_correction_does_not_reread_it(
    tmp_path, version
):
    path = tmp_path / "original"
    config, reader, decoder, factory, key, contacts = setup(version, path)

    def resolve(_):
        return SapB1CredentialsV1(config.company_db, "reader", "secret")

    page = reader(
        config,
        "",
        resolve,
        check_authority=lambda: None,
        driver_factory=ExitOnCloseFactory(factory),
    )
    assert page.session_cleanup_required and len(page.records) == 8
    assert (
        page.physical_contacts,
        page.login_contacts,
        page.read_contacts,
        page.logout_contacts,
    ) == (contacts, 1, contacts - 2, 1)
    original = trace(path)
    assert original.count("connect") == 1 and original.count("close") == 1
    assert decoder(config, page.raw_response).records == page.records
    assert trace(path) == original  # Retained bytes replay without credentials/provider I/O.
    _, _, _, corrected_factory, _, _ = setup(version, tmp_path / "corrected")
    corrected = reader(
        config,
        page.cursor_after,
        resolve,
        check_authority=lambda: None,
        driver_factory=corrected_factory,
    )
    assert not corrected.session_cleanup_required
    assert {r[key] for r in corrected.records}.isdisjoint(r[key] for r in page.records)
    assert trace(path) == original and not multiprocessing.active_children()


@pytest.mark.parametrize("version", [1, 2])
def test_cleanup_authority_withdrawal_still_propagates_after_page_ack(tmp_path, version):
    config, reader, _, factory, _, contacts = setup(version, tmp_path / "revoked")
    calls = []

    def check():
        calls.append(1)
        if len(calls) >= contacts + 1:
            raise PermissionError("revoked")

    with pytest.raises(PermissionError, match="revoked"):
        reader(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "reader", "secret"),
            check_authority=check,
            driver_factory=ExitOnCloseFactory(factory),
        )
    assert not multiprocessing.active_children()


@pytest.mark.parametrize("version", [1, 2])
def test_worker_death_before_cleanup_send_preserves_page_and_does_not_reread(
    tmp_path, monkeypatch, version
):
    config, reader, decoder, factory, _, contacts = setup(version, tmp_path / "trace")
    real_context = multiprocessing.get_context("spawn")
    processes = []

    class ParentPipe:
        def __init__(self, pipe):
            self.pipe = pipe

        def send(self, command):
            if command == "cleanup":
                processes[-1].terminate()
                processes[-1].join(1)
                assert not processes[-1].is_alive()
                self.pipe.send(command)  # The real peer is dead: raises BrokenPipeError.
                raise AssertionError("dead cleanup peer unexpectedly accepted send")
            self.pipe.send(command)

        def poll(self, timeout):
            return self.pipe.poll(timeout)

        def recv_bytes(self, maximum):
            return self.pipe.recv_bytes(maximum)

        def close(self):
            self.pipe.close()

    def pipe():
        parent, child = real_context.Pipe()
        return ParentPipe(parent), child

    def process(**kwargs):
        child = real_context.Process(**kwargs)
        processes.append(child)
        return child

    context = SimpleNamespace(Pipe=pipe, Process=process)
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database.multiprocessing.get_context", lambda _: context
    )
    page = reader(
        config,
        "",
        lambda _: SapB1CredentialsV1(config.company_db, "reader", "secret"),
        check_authority=lambda: None,
        driver_factory=factory,
    )
    assert page.session_cleanup_required and page.logout_contacts == 1
    assert page.physical_contacts == contacts and len(page.records) == 8
    original = trace(tmp_path / "trace")
    assert original.count("connect") == 1 and original.count("close") == 0
    assert decoder(config, page.raw_response).records == page.records
    assert trace(tmp_path / "trace") == original and not multiprocessing.active_children()
