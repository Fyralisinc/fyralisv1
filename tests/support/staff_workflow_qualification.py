"""Run and admit frozen staff teaching trials; one paid allowance across all six cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

from tests.support.staff_workflow_freeze import packaged_env, verify_freeze

CASES = ("collections", "orders", "lost_sales", "dispatch", "management", "daily")
CORPUS = "tests/fixtures/staff_taught_workflows/six_cases.json"
SUITE = "tests/product/test_staff_workflow_frozen.py"
TEST = "test_signed_staff_teaching_case"
PAID_ROOT = Path.home() / ".local/share/fyralis/jagadamba-staff-workflows.Qwg8ospj"
FREEZE_DIR = "freeze-complete"
NATIVE_DIR = "native-complete"
LIVE_DIR = "live"
CALL_LIMIT = 36
APPROVAL_FIELDS = (
    "release_sha256",
    "source_sha256",
    "harness_sha256",
    "corpus_sha256",
    "runtime_sha256",
    "collections_junit_sha256",
)
PUBLISH_WITNESS = (
    "authoring_id",
    "method_id",
    "trial_work_id",
    "independent_work_id",
    "fresh_work_id",
    "question_id",
    "verified_report",
    "verified_trial_report",
    "verified_independent_report",
    "subscription_id",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    with path.open("x") as out:
        json.dump(value, out, indent=2, ensure_ascii=False)
        out.write("\n")


def _native_witnesses(root, manifest):
    path = root / "native.xml"
    if path.resolve(strict=True) != path:
        raise ValueError("Foreign native JUnit receipt")
    cases = ET.parse(path).findall(".//testcase")
    if len(cases) != len(CASES):
        raise ValueError("The receipt must cover exactly the six frozen native cases")
    frozen = json.loads(manifest.read_bytes())
    corpus = json.loads((manifest.parent / "source" / CORPUS).read_bytes())
    if tuple(case["id"] for case in corpus) != CASES:
        raise ValueError("Foreign native teaching corpus")
    witnesses = {}
    for case, testcase in zip(corpus, cases, strict=True):
        name = case["id"]
        if (
            testcase.get("name") != f"{TEST}[{name}]"
            or testcase.get("classname") != "tests.product.test_staff_workflow_frozen"
            or any(testcase.find(kind) is not None for kind in ("error", "failure", "skipped"))
        ):
            raise ValueError("Missing or failed native staff journey: " + name)
        bindings = {e.get("name"): e.get("value") for e in testcase.findall("properties/property")}
        if any(
            bindings.get(k) != frozen[k] for k in APPROVAL_FIELDS if k != "collections_junit_sha256"
        ):
            raise ValueError("JUnit belongs to a different frozen runtime: " + name)
        evidence = root / f"{name}.json"
        if evidence.resolve(strict=True) != evidence:
            raise ValueError("Foreign native evidence: " + name)
        data = json.loads(evidence.read_bytes())
        observed = data.get("business_observations", {})
        if (
            data.get("missing_business_evidence") != {}
            or not data.get("business_facts")
            or any(
                set(needs) - set(observed.get(kind, ()))
                for kind, needs in case["business_checks"].items()
            )
        ):
            raise ValueError("Missing native business evidence: " + name)
        if not (
            data.get("mode") == "native"
            and data.get("case") == name
            and data.get("manifest_sha256") == digest(manifest)
            and type(data.get("physical_model_calls")) is int
            and data["physical_model_calls"] == 0
            and all(data.get(k) for k in PUBLISH_WITNESS)
            and len({data[k] for k in ("trial_work_id", "independent_work_id", "fresh_work_id")})
            == 3
        ):
            raise ValueError("Native evidence is incomplete: " + name)
        witnesses[name] = digest(evidence)
    return witnesses


def require_native_proof(manifest: Path, proof: Path):
    """Refuse stale, copied, shortened, skipped or failed suites before contact."""
    try:
        if manifest.resolve(strict=True) != PAID_ROOT / FREEZE_DIR / "manifest.json":
            raise ValueError("This six-trial allowance belongs to another freeze")
        if proof.resolve(strict=True) != PAID_ROOT / NATIVE_DIR / "proof.json":
            raise ValueError("A foreign native proof cannot open the paid allowance")
        freeze = verify_freeze(manifest)
        record = json.loads(proof.read_bytes())
        expected = {
            "status": "passed",
            "manifest_sha256": digest(manifest),
            "identity": {k: freeze[k] for k in APPROVAL_FIELDS},
            "junit_sha256": digest(proof.parent / "native.xml"),
            "scenarios": _native_witnesses(proof.parent, manifest),
            "provider": provider_identity(),
        }
        if record != expected:
            raise ValueError("The frozen native receipt or admitted provider changed")
        return record
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as error:
        raise PermissionError("Frozen staff teaching proof denied: " + str(error)) from error


def provider_identity():
    import shutil

    from fyralis.providers.codex_transport import CodexCliConfig
    from tests.support.jagadamba_model import MODEL, REASONING_EFFORT

    executable = shutil.which(CodexCliConfig().executable)
    if not executable:
        return None
    path = Path(executable).resolve(strict=True)
    return {"path": str(path), "sha256": digest(path), "model": MODEL, "effort": REASONING_EFFORT}


def run(manifest, mode):
    manifest = manifest.resolve(strict=True)
    freeze = verify_freeze(manifest)
    root = manifest.parent.parent
    proof = root / NATIVE_DIR / "proof.json"
    if mode == "live":
        admitted = require_native_proof(manifest, proof)
        if not admitted["provider"]:
            raise PermissionError("No admitted model CLI was present during the native run")
    output = root / (NATIVE_DIR if mode == "native" else LIVE_DIR)
    if mode == "native" and output.exists():
        output = Path(tempfile.mkdtemp(prefix="native-replay-", dir=root))
        proof = output / "proof.json"
    else:
        output.mkdir(mode=0o700, exist_ok=False)
    env = packaged_env(manifest.parent)
    env.update(FYRALIS_STAFF_TRIAL_MODE=mode, FYRALIS_STAFF_TRIAL_OUTPUT=str(output))
    args = [
        sys.executable,
        "-P",
        "-m",
        "pytest",
        "-q",
        "--tb=short",
        "--import-mode=importlib",
        "-o",
        "pythonpath=",
        "-o",
        "junit_family=legacy",
        "-p",
        "no:cacheprovider",
        "-p",
        "tests.support.staff_workflow_freeze",
        "-p",
        "tests.support.staff_workflow_qualification_models",
        "--junitxml=" + str(output / f"{mode}.xml"),
    ]
    target = str(manifest.parent / "source" / SUITE) + "::" + TEST
    if mode == "native":
        # Each pytest process creates and destroys its own Postgres database.
        def run_one(name):
            case_xml = output / (name + ".xml")
            command = [part for part in args if not part.startswith("--junitxml=")]
            command += ["--junitxml=" + str(case_xml), target + "[" + name + "]"]
            with (output / (name + ".log")).open("x") as log:
                result = subprocess.run(
                    command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, check=False
                )
            return result.returncode, case_xml

        with ThreadPoolExecutor(max_workers=3) as pool:
            runs = list(pool.map(run_one, CASES))
        merged = ET.Element("testsuites")
        for _, xml in runs:
            if xml.is_file():
                merged.extend(ET.parse(xml).getroot().findall("testsuite"))
        ET.ElementTree(merged).write(output / "native.xml", encoding="utf-8", xml_declaration=True)
        returncode = max(code for code, _ in runs)
    else:
        with (output / "live.log").open("x") as log:
            result = subprocess.run(
                [*args, "-x", target],
                cwd=root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        returncode = result.returncode
    if mode == "native" and returncode == 0:
        record = {
            "status": "passed",
            "manifest_sha256": digest(manifest),
            "identity": {k: freeze[k] for k in APPROVAL_FIELDS},
            "junit_sha256": digest(output / "native.xml"),
            "scenarios": _native_witnesses(output, manifest),
            "provider": provider_identity(),
        }
        write_json(proof, record)
    summary = {}
    junit = output / f"{mode}.xml"
    if junit.exists():
        for case in ET.parse(junit).findall(".//testcase"):
            name = case.get("name", "")
            issue = next((tag for tag in case if tag.tag in ("error", "failure", "skipped")), None)
            summary[name] = (
                {"status": "passed"}
                if issue is None
                else {"status": issue.tag, "detail": issue.get("message", "")[:2000]}
            )
    usage_path = output / "ledger" / "usage.json"
    usage = json.loads(usage_path.read_bytes()) if usage_path.exists() else None
    write_json(
        output / "summary.json",
        {
            "mode": mode,
            "manifest_sha256": digest(manifest),
            "returncode": returncode,
            "attempts": summary,
            "model_allowance": CALL_LIMIT if mode == "live" else 0,
            "physical_model_calls": usage["physical_calls"] if usage is not None else 0,
        },
    )
    print(f"{mode} receipts: {output}", flush=True)
    return returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "live"))
    parser.add_argument("--manifest", type=Path, required=True)
    opts = parser.parse_args()
    os.umask(0o077)
    raise SystemExit(run(opts.manifest, opts.mode))


if __name__ == "__main__":
    main()
