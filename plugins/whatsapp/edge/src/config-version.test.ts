import assert from "node:assert/strict";
import test from "node:test";
import { parseWebVersion } from "./config.js";

test("an explicit reviewed Web version preserves the bundled default when absent", () => {
  assert.equal(parseWebVersion(undefined), undefined);
  assert.deepEqual(parseWebVersion("2,3000,123456789"), [2, 3000, 123456789]);
});

test("invalid protocol versions fail before connecting", () => {
  for (const raw of ["", "2,3000", "2,3000,1,2", "2,3000,0", "2,3000,-1",
    "2,3000,NaN", "2,3000,1.2", "2,3000,9007199254740992"]) {
    assert.throws(() => parseWebVersion(raw));
  }
});
