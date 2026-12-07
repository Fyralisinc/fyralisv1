// Fyralis core publishes confirmed Kafka records with Zstandard compression.
// KafkaJS requires this one-time codec registration before any consumer starts.
// Node 24 provides Zstandard directly; its built-in implementation also avoids
// loading zstd-napi, whose current binary crashes the pinned Node 24 runtime.
import * as zlib from "node:zlib";

import kafkajs from "kafkajs";

type ZstdZlib = typeof zlib & {
  zstdCompressSync?: (input: Uint8Array) => Buffer;
  zstdDecompressSync?: (input: Uint8Array) => Buffer;
};

const builtin = zlib as ZstdZlib;
if (builtin.zstdCompressSync && builtin.zstdDecompressSync) {
  kafkajs.CompressionCodecs[kafkajs.CompressionTypes.ZSTD] = () => ({
    async compress(encoder: { buffer: Uint8Array }) {
      return builtin.zstdCompressSync!(encoder.buffer);
    },
    async decompress(buffer: Uint8Array) {
      return builtin.zstdDecompressSync!(buffer);
    },
  });
} else {
  // Node 20 CI does not expose node:zlib Zstandard yet.
  await import("@sensejs/kafkajs-zstd-support");
}
