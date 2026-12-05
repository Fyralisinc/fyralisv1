"""Store one copy of each background Learning pass and rebuild its result projection."""

from typing import Any

from fyralis.tools import canonical_json

_SUMMARIES = ("frontier", "learning_pass", "seed_outcomes")


def read_learning_result(saved: dict[str, Any] | None) -> dict[str, Any] | None:
    if saved is None:
        return None
    result = dict(saved)
    if result.get("result_format") == "pass_receipts":
        del result["result_format"]
        passes = result["passes"]
        for field in ("frontier", "learning_pass"):
            for item in reversed(passes):
                if field in item:
                    result[field] = item[field]
                    break
        result["seed_outcomes"] = [
            outcome for item in passes for outcome in item.get("seed_outcomes", [])
        ]
    if "previous_completion" in result:
        result["previous_completion"] = read_learning_result(result["previous_completion"])
    return result


def compact_learning_result(result: dict[str, Any] | None) -> dict[str, Any] | None:
    if result is None or result.get("result_format") == "pass_receipts":
        return result
    candidate = dict(result)
    if "previous_completion" in candidate:
        candidate["previous_completion"] = compact_learning_result(candidate["previous_completion"])
    if candidate.get("passes") and any(field in candidate for field in _SUMMARIES):
        receipts = {key: value for key, value in candidate.items() if key not in _SUMMARIES}
        receipts["result_format"] = "pass_receipts"
        restored = read_learning_result(receipts)
        assert restored is not None
        if canonical_json({key: restored[key] for key in _SUMMARIES if key in restored}) == (
            canonical_json({key: result[key] for key in _SUMMARIES if key in result})
        ):
            return receipts
    return candidate
