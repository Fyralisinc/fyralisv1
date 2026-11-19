// Fyralis core publishes confirmed Kafka records with Zstandard compression.
// KafkaJS requires this one-time codec registration before any consumer starts.
import "@sensejs/kafkajs-zstd-support";
