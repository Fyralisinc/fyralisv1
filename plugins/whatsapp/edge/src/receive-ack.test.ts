import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";

for (const scenario of ["text", "audio", "image", "pdf", "offline", "storage_failure", "ack_failure", "ciphertext", "msmsg"]) {
  test(`installed native receive ACK: ${scenario}`, () => {
    const result = spawnSync(process.execPath, ["--experimental-test-module-mocks",
      "scripts/receive-ack-native-probe.mjs", scenario], { encoding: "utf8", timeout: 10_000, cwd: new URL("../", import.meta.url) });
    assert.equal(result.status, 0, result.stderr + result.stdout);
  });
}
test("native receive gate fails when the clean-decrypt ACK is removed", () => {
  const result = spawnSync(process.execPath, ["--experimental-test-module-mocks",
    "scripts/receive-ack-native-probe.mjs", "text", "remove-clean-ack"],
    { encoding: "utf8", timeout: 10_000, cwd: new URL("../", import.meta.url) });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /AssertionError/);
});
