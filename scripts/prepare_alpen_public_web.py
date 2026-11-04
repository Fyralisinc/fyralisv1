#!/usr/bin/env python3
"""Capture a reviewed set of primary public sources about Alpen."""

import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.offline_company import (
    OfflinePreparationSummaryV1,
    PublicWebCaptureConfigV1,
    PublicWebDocumentV1,
    capture_public_web_v1,
    normalize_public_web_v1,
)
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.foundation import SourceInstanceId, TenantId


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


DOCUMENTS = (
    PublicWebDocumentV1(
        url="https://www.alpen.org/",
        title="Alpen homepage: Financial markets on Bitcoin",
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/partner-integration-testnet-iii",
        title="Alpen enters partner integration phase",
        published_at=_instant("2026-07-28"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/chainflow-joins-alpen-as-an-independent-operator",
        title="Chainflow joins Alpen as an independent operator",
        published_at=_instant("2026-08-03"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/stakely-joins-alpen-as-an-independent-operator",
        title="Stakely joins Alpen as an independent operator",
        published_at=_instant("2026-07-29"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/introducing-mosaic-glocks-final-piece",
        title="Introducing Mosaic: Glock's final piece",
        published_at=_instant("2026-05-07"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/duty-free-bits-bitcoin",
        title="Shrinking Glock: Duty-Free Bits",
        published_at=_instant("2026-03-09"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/btc-credit-markets",
        title="Size Matters: The Architecture of BTC Credit Markets",
        published_at=_instant("2026-03-02"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/inside-alpens-2025",
        title="Inside Alpen's 2025",
        published_at=_instant("2026-01-05"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/prague-testnet",
        title="Prague support is now live on Alpen testnet",
        published_at=_instant("2025-12-04"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/starknet-shared-glock-verifier",
        title="Starknet and Alpen shared Glock verifier",
        published_at=_instant("2025-10-15"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/glock-is-here",
        title="Glock is here",
        published_at=_instant("2025-08-19"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/alpen-testnet",
        title="Alpen Public Testnet is live",
        published_at=_instant("2025-08-04"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/glock-verification-on-bitcoin",
        title="Glock: A new standard for verification on Bitcoin",
        published_at=_instant("2025-07-15"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/bitcoin-dollar",
        title="Bitcoin-backed stablecoins and the Bitcoin Dollar",
        published_at=_instant("2025-05-08"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/strategic-round",
        title="Alpen Labs raises a strategic round",
        published_at=_instant("2025-01-09"),
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/alpen/main/README.md",
        title="Alpen protocol repository overview",
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/Technical-Whitepaper/master/README.md",
        title="ZK Rollup on Bitcoin technical whitepaper",
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/mosaic/main/README.md",
        title="Mosaic implementation overview",
    ),
    PublicWebDocumentV1(
        url="https://api.github.com/repos/alpenlabs/alpen/releases/latest",
        title="Latest Alpen protocol release",
    ),
)

RESEARCH_DOCUMENTS = (
    PublicWebDocumentV1(
        url="https://eprint.iacr.org/2025/1485",
        title="Glock: Garbled Locks for Bitcoin",
        published_at=_instant("2025-08-20"),
    ),
    PublicWebDocumentV1(
        url="https://eprint.iacr.org/2026/476",
        title="Duty-Free Bits: Projectivizing Garbling Schemes",
        published_at=_instant("2026-03-08"),
    ),
    PublicWebDocumentV1(
        url="https://eprint.iacr.org/2026/812",
        title="Mosaic: Practical Malicious Security for Garbled Circuits on Bitcoin",
        published_at=_instant("2026-04-24"),
    ),
    PublicWebDocumentV1(
        url="https://www.alpen.org/blog/proof-of-work",
        title="Proof of Work: Early research efforts at Alpen Labs",
        published_at=_instant("2024-06-06"),
    ),
    PublicWebDocumentV1(
        url="https://docs.alpen.org/welcome/readme.md",
        title="Introduction to Alpen",
    ),
    PublicWebDocumentV1(
        url="https://docs.alpen.org/how-alpen-works/system-architecture.md",
        title="Alpen system architecture",
    ),
    PublicWebDocumentV1(
        url="https://docs.alpen.org/how-alpen-works/transaction-lifecycle.md",
        title="Alpen transaction lifecycle",
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/dv-pari/main/README.md",
        title="DV-Pari research implementation",
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/dv-pari-circuit/main/README.md",
        title="DV-Pari binary circuit generator",
    ),
    PublicWebDocumentV1(
        url="https://raw.githubusercontent.com/alpenlabs/garbled-circuits/main/README.md",
        title="Alpen generic garbling and evaluation tooling",
    ),
)


def main() -> int:
    root = Path.home() / "fyralis-company-trial-alpen/snapshot-20260616-20260918"
    config = PublicWebCaptureConfigV1(
        tenant_id=TenantId("tenant-alpen"),
        source_instance_id=SourceInstanceId("web:alpen-primary-public-20260920"),
        connector_installation_id="public-web-alpen",
        documents=DOCUMENTS,
        retrieved_at=_instant("2026-09-20"),
    )
    custody = TrialFileCustody(root / "capture/web")
    if not custody.is_sealed():
        capture_public_web_v1(custody, config)
    spool = TrialObservationSpool(root / "spool/web", custody.verify_sealed())
    if not (root / "spool/web/manifest.json").is_file():
        summary = normalize_public_web_v1(custody, spool, config)
    else:
        manifest = spool.verified_manifest()
        summary = OfflinePreparationSummaryV1(
            source_type="web",
            captured_records=len(DOCUMENTS),
            staged_observations=manifest.record_count,
            skips=manifest.skips,
            truncations=manifest.truncations,
        )

    research_config = PublicWebCaptureConfigV1(
        tenant_id=TenantId("tenant-alpen"),
        source_instance_id=SourceInstanceId("web:alpen-primary-research-20260920"),
        connector_installation_id="public-web-alpen-research",
        documents=RESEARCH_DOCUMENTS,
        retrieved_at=_instant("2026-09-20"),
    )
    research_custody = TrialFileCustody(root / "capture/web-research")
    if not research_custody.is_sealed():
        capture_public_web_v1(research_custody, research_config)
    research_spool = TrialObservationSpool(
        root / "spool/web-research", research_custody.verify_sealed()
    )
    if not (root / "spool/web-research/manifest.json").is_file():
        research_summary = normalize_public_web_v1(
            research_custody, research_spool, research_config
        )
    else:
        research_manifest = research_spool.verified_manifest()
        research_summary = OfflinePreparationSummaryV1(
            source_type="web",
            captured_records=len(RESEARCH_DOCUMENTS),
            staged_observations=research_manifest.record_count,
            skips=research_manifest.skips,
            truncations=research_manifest.truncations,
        )
    rendered = {
        "schema_version": "public-web-preparation-v2",
        "tenant_id": str(config.tenant_id),
        "retrieved_at": config.retrieved_at.isoformat(),
        "sources": [
            summary.model_dump(mode="json"),
            research_summary.model_dump(mode="json"),
        ],
        "inputs": [
            {"capture": str(root / "capture/web"), "spool": str(root / "spool/web")},
            {
                "capture": str(root / "capture/web-research"),
                "spool": str(root / "spool/web-research"),
            },
        ],
        "documents": [item.model_dump(mode="json") for item in (*DOCUMENTS, *RESEARCH_DOCUMENTS)],
    }
    receipt = root / "public-web-preparation.json"
    receipt.write_text(json.dumps(rendered, indent=2, sort_keys=True) + "\n")
    receipt.chmod(0o600)
    print(json.dumps(rendered, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
