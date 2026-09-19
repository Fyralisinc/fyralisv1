from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from typing import Annotated

from pydantic import Field

from fyralis.foundation import Contract
from fyralis.objects import normalize_alias

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_TOKEN = re.compile(r"[\w]+", re.UNICODE)


class PromotionRawSignal(Contract):
    feature_family_id: NonEmpty
    bucket_id: NonEmpty
    provenance_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    semantic_only: bool = False
    model_digest: Digest | None = None
    input_digest: Digest | None = None


class PromotionSignalExtractor:
    def extract_pair(
        self,
        left_name: str,
        right_name: str,
        *,
        provenance_ids: tuple[str, ...],
        left_context: str = "",
        right_context: str = "",
        embedding_similarity_ppm: int | None = None,
        embedding_model_digest: str | None = None,
        embedding_input_digest: str | None = None,
        authoritative_name_count: int | None = None,
    ) -> tuple[PromotionRawSignal, ...]:
        if not provenance_ids or tuple(sorted(set(provenance_ids))) != provenance_ids:
            raise ValueError("signal provenance IDs must be non-empty, unique and ordered")
        if embedding_similarity_ppm is not None and not 0 <= embedding_similarity_ppm <= 1_000_000:
            raise ValueError("embedding similarity must be in ppm")
        if (embedding_model_digest is None) != (embedding_input_digest is None):
            raise ValueError("embedding model and input digests must be supplied together")
        if embedding_similarity_ppm is not None and embedding_model_digest is None:
            raise ValueError("embedding similarity requires model and input digests")
        if authoritative_name_count is not None and authoritative_name_count < 0:
            raise ValueError("authoritative name count cannot be negative")

        left = normalize_alias(left_name)
        right = normalize_alias(right_name)
        left_tokens = set(_TOKEN.findall(left))
        right_tokens = set(_TOKEN.findall(right))
        union = left_tokens | right_tokens
        token_ppm = 0 if not union else len(left_tokens & right_tokens) * 1_000_000 // len(union)
        fuzzy_ppm = round(SequenceMatcher(None, left, right).ratio() * 1_000_000)
        strongest = max(token_ppm, fuzzy_ppm, embedding_similarity_ppm or 0)
        if left and left == right:
            name_bucket = "exact"
            semantic_only = False
        elif strongest >= 850_000:
            name_bucket = "strong"
            semantic_only = max(token_ppm, fuzzy_ppm) < 850_000
        elif strongest >= 650_000:
            name_bucket = "weak"
            semantic_only = max(token_ppm, fuzzy_ppm) < 650_000
        else:
            name_bucket = "none"
            semantic_only = False
        if authoritative_name_count is not None:
            if authoritative_name_count >= 100:
                name_bucket = f"{name_bucket}_common"
            elif authoritative_name_count >= 2:
                name_bucket = f"{name_bucket}_rare"
        signals = [
            PromotionRawSignal(
                feature_family_id="name",
                bucket_id=name_bucket,
                provenance_ids=provenance_ids,
                semantic_only=semantic_only,
                model_digest=embedding_model_digest,
                input_digest=embedding_input_digest,
            )
        ]
        context_bucket = _context_bucket(left_context, right_context)
        if context_bucket is not None:
            signals.append(
                PromotionRawSignal(
                    feature_family_id="context",
                    bucket_id=context_bucket,
                    provenance_ids=provenance_ids,
                )
            )
        return tuple(signals)


def embedding_input_digest(left: str, right: str) -> str:
    return hashlib.sha256(f"{left}\x00{right}".encode()).hexdigest()


def _context_bucket(left: str, right: str) -> str | None:
    left_tokens = set(_TOKEN.findall(normalize_alias(left)))
    right_tokens = set(_TOKEN.findall(normalize_alias(right)))
    if not left_tokens or not right_tokens:
        return None
    overlap = len(left_tokens & right_tokens)
    if overlap >= 3:
        return "strong_overlap"
    if overlap >= 1:
        return "weak_overlap"
    return "no_overlap"
