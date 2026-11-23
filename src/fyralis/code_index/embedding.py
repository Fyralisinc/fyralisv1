"""Pinned local code embeddings; model artifacts are injected and verified, never downloaded."""

import hashlib
import importlib
import importlib.metadata
import unicodedata
from pathlib import Path
from typing import Any

from fyralis.code_index.types import CodeChunkV1

JINA_CODE_MODEL_DIMENSIONS_V1 = 768
JINA_CODE_MODEL_REPOSITORY_V1 = "jinaai/jina-embeddings-v2-base-code"
JINA_CODE_MODEL_REVISION_V1 = "516f4baf13dec4ddddda8631e019b5737c8bc250"
JINA_CODE_MODEL_DIGEST_V1 = "5a61ebfb132e7b68793af480dff3386e1ce6f4c6b7370a4a2f75bc860bf5f795"
PINNED_JINA_CODE_MODEL_FILES_V1 = {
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


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def canonical_code_embedding_input_bytes_v1(chunk: CodeChunkV1) -> bytes:
    if type(chunk) is not CodeChunkV1:
        raise TypeError("embedding input requires exact CodeChunkV1")
    validated = CodeChunkV1.model_validate(chunk.model_dump(mode="python"), strict=True)
    value = "\n".join(
        (
            unicodedata.normalize("NFC", validated.path),
            "/".join(unicodedata.normalize("NFC", item) for item in validated.structural_path),
            unicodedata.normalize("NFC", validated.text),
        )
    )
    return value.encode("utf-8")


def derive_code_embedding_input_digest_v1(chunk: CodeChunkV1) -> str:
    return hashlib.sha256(canonical_code_embedding_input_bytes_v1(chunk)).hexdigest()


class PinnedJinaCodeEmbedderV1:
    """Local-only pinned ONNX model. Construction performs no network access."""

    model_digest = JINA_CODE_MODEL_DIGEST_V1
    dimensions = JINA_CODE_MODEL_DIMENSIONS_V1

    def __init__(self, model_root: Path, *, intra_op_threads: int = 2) -> None:
        if type(intra_op_threads) is not int or intra_op_threads not in (2, 4):
            raise ValueError("code inference threads must use the qualified 2 or 4 thread profile")
        for relative_path, expected in sorted(PINNED_JINA_CODE_MODEL_FILES_V1.items()):
            path = model_root / relative_path
            if not path.is_file():
                raise ValueError(f"pinned code model file is missing: {relative_path}")
            if _file_sha256(path) != expected:
                raise ValueError(f"pinned code model file digest mismatch: {relative_path}")
        try:
            np = importlib.import_module("numpy")
            ort = importlib.import_module("onnxruntime")
            tokenizers = importlib.import_module("tokenizers")
        except ImportError as error:
            raise RuntimeError(
                "install the code-embeddings optional dependency to use the pinned model"
            ) from error
        expected_versions = {
            "numpy": "2.5.3",
            "onnxruntime": "1.22.1",
            "tokenizers": "0.22.0",
        }
        observed_versions = {name: importlib.metadata.version(name) for name in expected_versions}
        if observed_versions != expected_versions:
            raise RuntimeError(
                "code-embedding runtime versions do not match the pinned model identity"
            )

        self._np: Any = np
        self._tokenizer: Any = tokenizers.Tokenizer.from_file(str(model_root / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=8192)
        self._tokenizer.enable_padding(pad_id=0, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = intra_op_threads
        options.inter_op_num_threads = 1
        self._session: Any = ort.InferenceSession(
            str(model_root / "onnx/model_quantized.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        if tuple(item.name for item in self._session.get_inputs()) != (
            "input_ids",
            "attention_mask",
        ):
            raise ValueError("pinned code model has an unexpected input contract")
        if tuple(item.name for item in self._session.get_outputs()) != ("last_hidden_state",):
            raise ValueError("pinned code model has an unexpected output contract")

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        if not texts:
            return ()
        # Long code chunks padded together exceed the managed worker's memory
        # budget. Keep service checkpoint batches, but bound each model execution.
        return tuple(self._embed_one(text) for text in texts)

    def _embed_one(self, text: str) -> tuple[float, ...]:
        encodings = self._tokenizer.encode_batch([text], add_special_tokens=True)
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
            raise ValueError("pinned code model returned a zero vector")
        normalized = pooled / norms
        return tuple(float(value) for value in normalized[0])
