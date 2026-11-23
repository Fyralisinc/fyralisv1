"""Exercise the actual runner's admission boundary without creating allowance or database."""
import json
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE / "study.py"))
run = study["run"]
study["Gate"]()  # Require real passing proofs before fault injection.
def forbidden(*args, **kwargs):
    raise AssertionError("Fault control reached allowance or database construction")
run.__globals__["Database"] = forbidden
run.__globals__["AskCalls"] = forbidden
controls = []
for filename, change in (
    ("native-proof.json", "missing"),
    ("native-proof.json", "failed"),
    ("native-proof.json", "stale"),
    ("learning-audit.json", "failed"),
    ("learning-audit.json", "stale"),
    ("preflight.json", "failed"),
    ("preflight.json", "stale"),
    ("employee-private.json", "changed-resource"),
):
    path = HERE / filename
    original = path.read_bytes()
    try:
        if change == "missing":
            path.unlink()
        elif change == "changed-resource":
            path.write_bytes(original + b"\n")
        else:
            value = json.loads(original)
            if change == "stale": value["source_files"] = {}
            elif filename == "native-proof.json": value["checks"]["native_loop"] = False
            elif filename == "learning-audit.json": value["exit_code"] = 1
            else: value["passed"] = False
            path.write_text(json.dumps(value))
        try:
            run()
        except PermissionError as error:
            controls.append({"file": filename, "change": change,
                "blocked_before_allowance_and_database": True, "reason": str(error)})
        else:
            raise AssertionError("Admission fault was accepted")
        assert not (HERE / "live-01").exists()
    finally:
        path.write_bytes(original)
study["Gate"]()
(HERE / "pre-dispatch-controls.json").write_text(json.dumps({
    "passed": True, "controls": controls, "fingerprint": study["fingerprint"](),
}, indent=2) + "\n")
print("Eight actual-runner admission controls PASS; no allowance or database constructed.")
