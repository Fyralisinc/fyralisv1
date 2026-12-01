#!/usr/bin/env python3
"""Qualify one exact local ONNX code-embedding model without runtime activation."""

import argparse
import hashlib
import importlib.metadata
import json
import resource
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fyralis.evaluation.github_code_embedding_ablation import CodeAblationCaseV1
from fyralis.evaluation.github_learned_code_embedding_ablation import (
    LearnedCodeEmbeddingIdentityV1,
    evaluate_learned_code_embedding_ablation_v1,
)

from scripts.run_github_code_embedding_ablation import (
    DEFAULT_FIXTURE,
    _documents,
    _load_fixture,
    _write_immutable,
)

PINNED_MODEL_REPOSITORY = "jinaai/jina-embeddings-v2-base-code"
PINNED_MODEL_REVISION = "516f4baf13dec4ddddda8631e019b5737c8bc250"
PINNED_MODEL_FILES = {
    "onnx/model_quantized.onnx": (
        "ed45870251c9f0cf656e78aab0d37a23489066df8a222bb1c8caf8a45f2cb16d"
    ),
    "tokenizer.json": "b01c78a902aa4facb2f47f95449f48e2f7bbfea5d2472ee2f6ce92323c6f86e5",
    "tokenizer_config.json": ("f477aeb15ff9f78d3c1ddf2361d2b0b8b20cf55220f839f29a37f3a18efddd89"),
    "special_tokens_map.json": ("06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f"),
    "config.json": "e426aa684c7f9a95c5f020aa855faf93a24f065f5fad0c9e17b124670cabdea6",
    "1_Pooling/config.json": ("6401a8eeaeca1f1fe2b1b46be987dcf2ee6085ec73f7d2263318ffc191dd91d3"),
    "README.md": "d3fcc84f4fa0b18b54e54a62171b7bb363109e776226edd02c96e105c097f494",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _canonical_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def _verify_model_files(model_root: Path, expected: Mapping[str, str]) -> dict[str, str]:
    verified: dict[str, str] = {}
    for relative_path, expected_digest in sorted(expected.items()):
        path = model_root / relative_path
        if not path.is_file():
            raise ValueError(f"pinned model file is missing: {relative_path}")
        observed = _sha256(path)
        if observed != expected_digest:
            raise ValueError(f"pinned model file digest mismatch: {relative_path}")
        verified[relative_path] = observed
    return verified


class _JinaOnnxCodeEmbedder:
    def __init__(self, model_root: Path, verified: Mapping[str, str]) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as error:
            raise RuntimeError(
                "local model evaluation requires numpy, onnxruntime and tokenizers"
            ) from error

        self._np = np
        self._tokenizer = Tokenizer.from_file(str(model_root / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=8192)
        self._tokenizer.enable_padding(pad_id=0, pad_token="<pad>")
        self._session = ort.InferenceSession(
            str(model_root / "onnx/model_quantized.onnx"),
            providers=["CPUExecutionProvider"],
        )
        input_names = tuple(item.name for item in self._session.get_inputs())
        output_names = tuple(item.name for item in self._session.get_outputs())
        if input_names != ("input_ids", "attention_mask"):
            raise ValueError("pinned ONNX model has an unexpected input contract")
        if output_names != ("last_hidden_state",):
            raise ValueError("pinned ONNX model has an unexpected output contract")

        runtime_id = ";".join(
            (
                f"onnxruntime=={importlib.metadata.version('onnxruntime')}",
                f"tokenizers=={importlib.metadata.version('tokenizers')}",
                f"numpy=={importlib.metadata.version('numpy')}",
                "provider=CPUExecutionProvider",
                "pooling=attention-mask-mean-l2-v1",
            )
        )
        configuration_digest = _canonical_digest(
            {
                name: verified[name]
                for name in (
                    "config.json",
                    "tokenizer_config.json",
                    "special_tokens_map.json",
                )
            }
        )
        self.identity = LearnedCodeEmbeddingIdentityV1(
            repository_id=PINNED_MODEL_REPOSITORY,
            repository_revision=PINNED_MODEL_REVISION,
            artifact_sha256=verified["onnx/model_quantized.onnx"],
            tokenizer_sha256=verified["tokenizer.json"],
            configuration_sha256=configuration_digest,
            pooling_sha256=verified["1_Pooling/config.json"],
            runtime_id=runtime_id,
            dimensions=768,
            maximum_tokens=8192,
        )

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        if not texts:
            return ()
        encodings = self._tokenizer.encode_batch(list(texts), add_special_tokens=True)
        input_ids = self._np.asarray([item.ids for item in encodings], dtype=self._np.int64)
        attention_mask = self._np.asarray(
            [item.attention_mask for item in encodings], dtype=self._np.int64
        )
        hidden = self._session.run(
            ["last_hidden_state"],
            {"input_ids": input_ids, "attention_mask": attention_mask},
        )[0]
        expanded_mask = self._np.expand_dims(attention_mask, axis=-1)
        pooled = (hidden * expanded_mask).sum(axis=1) / expanded_mask.sum(axis=1).clip(min=1)
        norms = self._np.linalg.norm(pooled, axis=1, keepdims=True)
        if bool(self._np.any(norms == 0)):
            raise ValueError("pinned ONNX model returned a zero pooled vector")
        normalized = pooled / norms
        return tuple(tuple(float(value) for value in row) for row in normalized)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args(argv)

    verified = _verify_model_files(args.model_root, PINNED_MODEL_FILES)
    fixture, fixture_bytes = _load_fixture(args.fixture)
    fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
    generation_id = "gix_v1_" + fixture_digest
    documents = _documents(fixture, generation_id)
    cases = tuple(CodeAblationCaseV1.model_validate(item, strict=True) for item in fixture["cases"])
    embedder = _JinaOnnxCodeEmbedder(args.model_root, verified)

    started = time.perf_counter()
    report = evaluate_learned_code_embedding_ablation_v1(
        documents, cases, embedder=embedder, limit=args.limit
    )
    replay = evaluate_learned_code_embedding_ablation_v1(
        tuple(reversed(documents)),
        tuple(reversed(cases)),
        embedder=embedder,
        limit=args.limit,
    )
    elapsed_milliseconds = round((time.perf_counter() - started) * 1000)
    maximum_rss_native = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    maximum_rss_bytes = (
        maximum_rss_native if sys.platform == "darwin" else maximum_rss_native * 1024
    )
    body: dict[str, Any] = {
        "schema_version": 1,
        "kind": "github_learned_code_embedding_ablation_v1",
        "provider_free": True,
        "network_access_performed": False,
        "physical_model_calls": 0,
        "local_inference_passes": 2,
        "fixture_sha256": fixture_digest,
        "fixture_unchanged_from_gh_f0": fixture_digest
        == "ea07aa2ff601b1a470b6694c1fad7ee3b3037f70adf9b78973592b3b4d104d9f",
        "claim_boundary": (
            "Pinned public model on a small sanitized Python fixture only; no company code, "
            "persistence, runtime search, code-to-State, Think, deployment or production claim."
        ),
        "model_source": {
            "repository": PINNED_MODEL_REPOSITORY,
            "revision": PINNED_MODEL_REVISION,
            "license_from_model_card": "Apache-2.0",
            "files": verified,
            "remote_model_code_executed": False,
        },
        "model_identity": embedder.identity.model_dump(mode="json"),
        "model_identity_digest": embedder.identity.identity_digest,
        "report": report.model_dump(mode="json"),
        "model_value_observed": report.model_value_observed,
        "replay_verified": report == replay,
        "resource_observation": {
            "elapsed_milliseconds_for_two_passes": elapsed_milliseconds,
            "maximum_rss_bytes": maximum_rss_bytes,
            "model_artifact_bytes": (args.model_root / "onnx/model_quantized.onnx").stat().st_size,
        },
        "authorizes_persistence": False,
        "authorizes_runtime": False,
    }
    receipt = {**body, "receipt_digest": _canonical_digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if report.model_value_observed and report == replay else 1


if __name__ == "__main__":
    raise SystemExit(main())
