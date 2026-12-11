"""Fresh installed Jagadamba browser runs backed by production stores and tools."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from contextlib import nullcontext
from pathlib import Path

from scripts.company_release import verify_release
from tests.support.analytics_fixtures import FIXTURES
from tests.support.jagadamba_browser import InvoiceJourney
from tests.support.jagadamba_fixture_models import DeterministicModels
from tests.support.jagadamba_fixtures import CASE_TIME, fixture_sha256
from tests.support.jagadamba_host import mount
from tests.support.jagadamba_model import MAX_CALLS, open_real_models, write_deterministic_proof
from tests.support.jagadamba_shared_ask_browser import SharedAskJourney
from tests.support.jagadamba_text_browser import InvoiceLiveTextJourney, InvoiceTextJourney
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.database import owned
from tests.support.packaged_pilot.pilot_host import Host

ROLES = ("operator", "reviewer", "importer", "use-only")
ASK_ROLES = ("operator", "use-only")
ACCESS = {"operator": "read", "reviewer": "read", "importer": "import", "use-only": "read"}
ANALYTICS_ACCESS = {"operator": {"inventory": "read"}, "importer": {"inventory": "import"}}


REUSE_MAX_CALLS = 12


class ReuseModels:
    """Keep the published fixture deterministic and use real providers only for the fresh case."""

    def __init__(self, live):
        self.active = False
        self.live = live
        scripted = DeterministicModels()
        self.ask = self._switch(scripted.ask, live.ask)
        self.author = self._switch(scripted.author, live.author)
        self.work = self._switch(scripted.work, live.work)

    def _switch(self, scripted, live):
        owner = self

        class Switch:
            def __getattr__(self, name):
                return getattr(live if owner.active else scripted, name)

        return Switch()

    def admit(self):
        if self.live.usage()["physical_calls"] != 0:
            raise ValueError("The reuse rehearsal contacted a model before the fresh case")
        self.active = True


def _configuration_sha256(*, shared_ask=False):
    return hashlib.sha256(
        json.dumps(
            {
                "clock": CASE_TIME,
                "signed_roles": ROLES,
                "ask": ASK_ROLES,
                "invoice_access": ACCESS,
                "workspace": ["erp-invoices", "invoice-reports"],
                "senders": [],
                "tool_profile": "jagadamba-invoice-report-v1",
                "qualification_override": None,
                **(
                    {"analytics_access": ANALYTICS_ACCESS, "shared_ask": True} if shared_ask else {}
                ),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def _guard_deterministic():
    def check(event, payload):
        if event == "socket.connect":
            endpoint = payload[1]
            if isinstance(endpoint, tuple) and endpoint[0] not in ("127.0.0.1", "::1"):
                raise PermissionError("Deterministic Jagadamba permits loopback services only")
        if event == "subprocess.Popen" and Path(payload[0]).name != "node":
            raise PermissionError("Deterministic Jagadamba permits the headless browser only")

    sys.addaudithook(check)


def rehearse_jagadamba(root, directory, *, source, mode, proof, text_first=False, shared_ask=False):
    release = verify_release(root / "release.json", static_root=root / "plugins/web/client/dist")
    if release.profile != "jagadamba":
        raise ValueError("Use a release built with --profile jagadamba")
    runner_sources = (
        source / "scripts/qualify_packaged_pilot.py",
        *(
            Path(__file__).with_name("jagadamba_" + name + ".py")
            for name in (
                "browser",
                "fixture_models",
                "fixtures",
                "host",
                "rehearsal",
            )
        ),
        *(
            Path(__file__).with_name("packaged_pilot") / name
            for name in (
                "database.py",
                "pilot_host.py",
                "browser/browser.mjs",
                "browser/browser_probe.py",
                "browser/pilot_journey.py",
            )
        ),
    )
    if text_first or shared_ask:
        runner_sources += (Path(__file__).with_name("jagadamba_text_browser.py"),)
    fixture = fixture_sha256()
    if shared_ask:
        runner_sources += (Path(__file__).with_name("jagadamba_shared_ask_browser.py"),)
        fixture = hashlib.sha256(
            fixture.encode() + (FIXTURES / "inventory.csv").read_bytes()
        ).hexdigest()
    runner_start = {path: hashlib.sha256(path.read_bytes()).digest() for path in runner_sources}
    scope = dict(
        release_root=root,
        fixture_sha256=fixture,
        configuration_sha256=_configuration_sha256(shared_ask=shared_ask),
        runner_sources=runner_sources,
    )
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.umask(0o077)
    result = {
        "release": release.release_id,
        "source_inventory": release.source_inventory_digest,
        "configuration_sha256": scope["configuration_sha256"],
        "fixture_sha256": scope["fixture_sha256"],
        "mode": mode,
        "status": "running",
        "last_step": "preflight",
        "interaction": "shared_ask" if shared_ask else "text" if text_first else "review_controls",
    }

    def checkpoint(step):
        result["last_step"] = step
        part = directory / "result.part"
        part.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        part.replace(directory / "result.json")

    checkpoint("preflight")
    if mode == "deterministic":
        _guard_deterministic()
        provider_context = nullcontext(DeterministicModels())
    else:
        provider_context = open_real_models(
            proof_path=proof,
            receipt_dir=directory / "contacts",
            max_calls=REUSE_MAX_CALLS if mode == "real-reuse" else MAX_CALLS,
            **scope,
        )

    try:
        with provider_context as models:
            try:
                runtime_models = models
                observe = checkpoint
                if mode == "real-reuse":
                    runtime_models = ReuseModels(models)

                    def observe(step):
                        checkpoint(step)
                        if step == "accepted-invoice-c":
                            runtime_models.admit()

                result["evidence"] = _execute(
                    root,
                    directory,
                    "real" if mode == "real-reuse" else mode,
                    runtime_models,
                    release,
                    observe,
                    journey=(
                        (InvoiceTextJourney if mode == "deterministic" else InvoiceLiveTextJourney)
                        if text_first
                        else SharedAskJourney
                        if shared_ask
                        else InvoiceJourney
                    ),
                    shared_ask=shared_ask,
                )
                if any(
                    hashlib.sha256(path.read_bytes()).digest() != digest
                    for path, digest in runner_start.items()
                ):
                    raise ValueError("The Jagadamba runner inputs changed during qualification")
                if text_first or shared_ask:
                    commands = result["evidence"]["signed_commands"]
                    from fyralis.product.invoice_workflow_text import model_invoice_message

                    expected = [
                        model_invoice_message(command["input"]["message_text"])
                        for name, command in commands.items()
                        if "message_text" in (command.get("input") or {})
                        and (mode != "real-reuse" or name.startswith("text-reuse-c"))
                    ]
                    routed = (
                        models.ask.routed_messages
                        if mode == "deterministic"
                        else models.routed_messages
                    )
                    assert routed == expected, (expected, routed)
                usage = models.usage() if mode == "deterministic" else models.verified_usage()
                result["usage"] = usage
                usage_key = "physical_model_calls" if mode == "deterministic" else "physical_calls"
                result["evidence"]["physical_model_calls"] = usage[usage_key]
                if mode == "deterministic":
                    write_deterministic_proof(
                        directory / "g2.json", evidence=result["evidence"], **scope
                    )
            except BaseException:
                result["usage"] = models.usage()
                raise
    except BaseException as error:
        result.update(status="failed", error=type(error).__name__, detail=str(error))
        checkpoint(result["last_step"])
        raise
    result["status"] = "passed"
    checkpoint("complete")


def _execute(root, directory, mode, models, release, checkpoint, *, journey, shared_ask=False):
    app = Host(directory, release, root, roles=ROLES)
    browser = None
    stop = threading.Event()
    worker_errors = []

    with owned(directory) as connect:
        runtime, work, roles, provider = mount(
            connect, directory, models, mode, shared_ask=shared_ask
        )
        principals = {
            (policy.principal.tenant_id, policy.principal.principal_id): policy.principal
            for _, policy, _ in roles
        }
        worker = work.worker(principal=lambda tenant, actor: principals.get((tenant, actor)))

        def tick():
            while not stop.is_set():
                try:
                    worker.run_once(limit=4)
                except BaseException as error:
                    worker_errors.append(error)
                    return
                stop.wait(0.1)

        thread = threading.Thread(target=tick, name="jagadamba-work-runner", daemon=True)
        try:
            assert runtime.work_installation is work and work.workflow_qualify is None
            app.start(
                roles,
                ask_roles=ASK_ROLES,
                invoice_access=ACCESS,
                analytics_access=ANALYTICS_ACCESS if shared_ask else None,
            )
            thread.start()
            browser = PilotBrowser(
                directory / "browser",
                {
                    "origin": app.origin,
                    "roles": ROLES,
                    "jagadamba": True,
                    **{
                        role: {"credential_file": str(path)}
                        for role, path in app.credentials.items()
                    },
                },
            )
            evidence = journey(browser, app, str(provider), checkpoint).execute()
            if worker_errors:
                raise worker_errors[0]
            return evidence
        finally:
            stop.set()
            try:
                if browser is not None:
                    browser.close()
            finally:
                app.stop()
                if thread.is_alive():
                    thread.join(130)
                if thread.is_alive():
                    raise RuntimeError("Jagadamba worker did not stop within its contact deadline")
