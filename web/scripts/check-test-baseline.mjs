import { spawnSync } from "node:child_process";
import { readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const baseline = JSON.parse(
  readFileSync(resolve(root, "test-failure-baseline.json"), "utf8"),
);
if (baseline.format !== "fyralis-vitest-failure-baseline-v1")
  throw new Error("Unsupported Vitest failure baseline format");

const output = resolve(tmpdir(), `fyralis-vitest-${process.pid}.json`);
const result = spawnSync(
  process.execPath,
  [
    resolve(root, "node_modules/vitest/vitest.mjs"),
    "run",
    "--reporter=json",
    `--outputFile=${output}`,
  ],
  { cwd: root, stdio: "inherit" },
);
if (result.signal) throw new Error(`Vitest terminated by ${result.signal}`);

let report;
try {
  report = JSON.parse(readFileSync(output, "utf8"));
} finally {
  rmSync(output, { force: true });
}

if (report.numTotalTests < baseline.minimum_test_count)
  throw new Error(
    `Vitest collected ${report.numTotalTests} tests; baseline requires at least ${baseline.minimum_test_count}`,
  );

const allowed = new Set(baseline.failures);
const failures = report.testResults.flatMap((suite) =>
  suite.assertionResults
    .filter((test) => test.status === "failed")
    .map((test) => {
      const file = suite.name.startsWith(`${root}/`)
        ? suite.name.slice(root.length + 1)
        : suite.name;
      return `${file} :: ${[...test.ancestorTitles, test.title].join(" > ")}`;
    }),
);
const observed = new Set(failures);
const regressions = failures.filter((failure) => !allowed.has(failure));
const resolved = baseline.failures.filter((failure) => !observed.has(failure));
if (regressions.length || resolved.length) {
  if (regressions.length)
    console.error("New Vitest failures beyond the reviewed baseline:");
  regressions.forEach((failure) => console.error(`- ${failure}`));
  if (resolved.length)
    console.error("Vitest baseline entries that now pass and must be removed:");
  resolved.forEach((failure) => console.error(`- ${failure}`));
  process.exit(1);
}

console.log(
  `Vitest baseline: PASS (${report.numPassedTests}/${report.numTotalTests} passing; ` +
    `${failures.length} reviewed failure(s); no new failures)`,
);
