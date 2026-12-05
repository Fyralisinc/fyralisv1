"""Check the signed Collections export heads for an independently scheduled cutoff."""

import argparse
import ssl
import stat
import sys
from contextlib import suppress
from pathlib import Path

import httpx2

from fyralis.app.staff_cases import STAFF_PRESET_PREFIX
from fyralis.foundation import parse_bearer_authorization
from fyralis.product.session import BrowserSessionView
from fyralis.product.staff_preset_setup import StaffPresetSetup
from scripts.browser_origin import https_origin
from scripts.check_shaurya_collections_exports import FinancePreflightReceipt, parse_cutoff

_SESSION = "/api/session"
_SETUP = "/api/work/staff-cases/workspace/collections/setup"


class ImportCheckFailure(Exception):
    """An operator-safe message that can be sent to the existing monitor."""


def _origin(value: str) -> str:
    try:
        if "\\" not in value and all(ord(ch) >= 32 and ord(ch) != 127 for ch in value):
            return https_origin(value)
    except argparse.ArgumentTypeError:
        pass
    raise ImportCheckFailure("Supply the exact trusted HTTPS origin without credentials or a path.")


def _credential(path: Path) -> str:
    try:
        mode = path.stat().st_mode
        if stat.S_ISREG(mode) and not mode & 0o077:
            value = path.read_text(encoding="ascii").strip()
            if len(value) >= 32 and parse_bearer_authorization("Bearer " + value) == value:
                return value
    except (OSError, UnicodeError):
        pass
    raise ImportCheckFailure("Provide the existing scoped credential in a private bearer file.")


def _read_setup(
    origin: str,
    credential: str,
    ca_file: Path | None,
    tenant: str,
    release_id: str,
) -> StaffPresetSetup:
    tls = ssl.create_default_context(cafile=str(ca_file) if ca_file else None)
    with httpx2.Client(
        base_url=origin,
        headers={"Origin": origin, "Cache-Control": "no-cache"},
        verify=tls,
        timeout=15,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        login = client.post(_SESSION, headers={"Authorization": "Bearer " + credential})
        if login.status_code != 201:
            raise ImportCheckFailure(f"Signed session request returned HTTP {login.status_code}.")
        session = BrowserSessionView.model_validate_json(login.content)
        client.headers.update(
            {
                "X-Fyralis-Session-Context": session.session_context,
                "X-Fyralis-CSRF": session.csrf_token,
            }
        )
        try:
            if session.identity is None or session.identity.tenant_id != tenant:
                raise ImportCheckFailure("Signed session is for a different tenant.")
            if not session.release_id or session.release_id != release_id:
                raise ImportCheckFailure("Signed session is for a different release.")
            response = client.get(_SETUP)
            if response.status_code != 200:
                raise ImportCheckFailure(
                    f"Signed Collections setup read returned HTTP {response.status_code}."
                )
            if response.headers.get("X-Fyralis-Session-Context") != session.session_context:
                raise ImportCheckFailure(
                    "Collections setup could not be bound to this signed session."
                )
            return StaffPresetSetup.model_validate_json(response.content)
        finally:
            # Retire this one-off session on hosts that retain browser sessions in memory.
            with suppress(httpx2.HTTPError):
                client.delete(_SESSION)


def _check(args: argparse.Namespace) -> None:
    try:
        expected = parse_cutoff(args.expected_cutoff)
    except ValueError:
        raise ImportCheckFailure(
            "Expected cutoff must be an ISO 8601 timestamp with an offset."
        ) from None
    try:
        receipt = FinancePreflightReceipt.model_validate_json(args.finance_receipt.read_bytes())
    except (OSError, ValueError):
        raise ImportCheckFailure("Finance receipt is missing or invalid.") from None
    if parse_cutoff(receipt.cutoff) != expected:
        raise ImportCheckFailure("Finance receipt is for a different reporting cutoff.")

    origin, credential = _origin(args.origin), _credential(args.credential_file)
    try:
        setup = _read_setup(origin, credential, args.ca_file, args.tenant, args.release_id)
    except (OSError, ValueError, httpx2.InvalidURL, httpx2.HTTPError):
        raise ImportCheckFailure(
            "Could not verify the signed Collections setup response."
        ) from None
    expected_digests = {
        "aged-bills.csv": receipt.aged_sha256,
        "bank-allocations.csv": receipt.allocations_sha256,
    }
    sources = {source.key: source for source in setup.sources}
    if (
        setup.method.capability_id != STAFF_PRESET_PREFIX + "collections"
        or sources.keys() != expected_digests.keys()
        or len(setup.sources) != len(sources)
    ):
        raise ImportCheckFailure(
            "Signed Collections setup does not expose both configured exports."
        )
    for filename, digest in expected_digests.items():
        source = sources[filename]
        if source.status != "ready":
            raise ImportCheckFailure(f"{filename} is {source.status}.")
        ref = source.reference
        if (
            ref is None
            or not ref.evidence_id
            or ref.resource_id != source.resource_id
            or ref.artifact_id != source.artifact_id
            or ref.logical_revision != source.revision
        ):
            raise ImportCheckFailure(f"{filename} has no confirmed current import reference.")
        if ref.sha256 != digest:
            raise ImportCheckFailure(f"{filename} does not match the Finance receipt.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, help="trusted HTTPS origin of the signed host")
    parser.add_argument("--credential-file", required=True, type=Path)
    parser.add_argument("--tenant", required=True, help="expected signed tenant ID")
    parser.add_argument("--release-id", required=True, help="expected signed release ID")
    parser.add_argument(
        "--expected-cutoff", required=True, help="scheduled ISO 8601 cutoff with offset"
    )
    parser.add_argument("--finance-receipt", required=True, type=Path)
    parser.add_argument("--ca-file", type=Path, help="trust anchors for a private TLS host")
    try:
        _check(parser.parse_args(argv))
    except ImportCheckFailure as error:
        print(f"ALERT: {error}", file=sys.stderr)
        return 1
    print("OK: both Collections exports match the approved cutoff.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
