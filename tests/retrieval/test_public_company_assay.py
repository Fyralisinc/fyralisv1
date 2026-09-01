import json
import math
from pathlib import Path
from urllib.parse import urlparse

from scripts.run_public_company_retrieval_assay import (
    EMBEDDING_DIMENSIONS,
    GUIDANCE_NEW,
    LocalEvaluationEmbedding,
)

FIXTURE = Path(__file__).parent / "fixtures" / "cloudflare_public_company_v1.json"


def _documents() -> dict[str, dict[str, object]]:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {item["document_id"]: item for item in fixture["documents"]}


def test_public_company_fixture_separates_official_sources_from_synthetic_pointers() -> None:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    documents = _documents()

    assert fixture["fixture_version"] == "cloudflare-public-company-v1"
    assert len(documents) == 10
    public = tuple(
        item for item in documents.values() if str(item["source_locator"]).startswith("https://")
    )
    pointers = tuple(
        item
        for item in documents.values()
        if str(item["source_locator"]).startswith("synthetic://")
    )
    assert len(public) == 8
    assert len(pointers) == 2
    assert {urlparse(str(item["source_locator"])).hostname for item in public} <= {
        "cloudflare.net",
        "www.cloudflare.com",
        "www.sec.gov",
    }
    assert {item["kind"] for item in public} == {"document"}
    assert {item["kind"] for item in pointers} == {"message"}


def test_public_company_pointers_deliberately_omit_the_retrieval_targets() -> None:
    documents = _documents()
    finance_pointer = str(documents["finance-intake-pointer"]["content"])
    product_pointer = str(documents["precursor-intake-pointer"]["content"])

    assert not any(fragment in finance_pointer for fragment in GUIDANCE_NEW)
    assert "Precursor" not in product_pointer
    assert "continuous behavioral validation" not in product_pointer
    assert "requires retrieval" in product_pointer


def test_public_company_guidance_is_a_total_ordered_revision_pair() -> None:
    documents = _documents()
    old = documents["fy2026-outlook-r1"]
    new = documents["fy2026-outlook-r2"]

    assert old["source_instance_id"] == new["source_instance_id"]
    assert old["source_item_key"] == new["source_item_key"]
    assert old["revision_key"] == "r1"
    assert new["revision_key"] == "r2"
    assert new["predecessor_revision_key"] == old["revision_key"]
    assert int(new["revision_order"]) > int(old["revision_order"])
    assert all(fragment in str(new["content"]) for fragment in GUIDANCE_NEW)


def test_local_evaluation_embedding_is_deterministic_and_explicitly_bounded() -> None:
    transport = LocalEvaluationEmbedding()
    first, synonym, unrelated = transport.embed(
        (
            "Cloudflare acquired VoidZero",
            "Cloudflare purchase VoidZero",
            "Precursor detects bot sessions",
        )
    )

    assert len(first) == EMBEDDING_DIMENSIONS
    assert first == synonym
    assert first != unrelated
    assert math.isclose(math.sqrt(sum(value * value for value in first)), 1.0)
    assert transport.model_id.startswith("local-public-company-evaluation-")
    assert transport.calls == [
        (
            "Cloudflare acquired VoidZero",
            "Cloudflare purchase VoidZero",
            "Precursor detects bot sessions",
        )
    ]
