"""Check the pinned CLI's offline startup/configuration contract without model inference."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

from fyralis.providers.codex_cli import _mcp_command_config
from fyralis.providers.codex_transport import CodexCliConfig, _command

EXPECTED_VERSION = "0.165.0-alpha.1.2"
TOKEN_ENVIRONMENT = "FYRALIS_CLI_PREFLIGHT_BEARER"
LOCAL_URL = "http://127.0.0.1:9/mcp"


def check(executable: str) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="fyralis-cli-preflight-") as directory:
        workspace = Path(directory)
        cli_home = workspace / "cli-home"
        cli_home.mkdir()
        environment = dict(os.environ)
        environment["CODEX_HOME"] = str(cli_home)
        environment[TOKEN_ENVIRONMENT] = "offline-preflight-placeholder"
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
            environment.pop(key, None)

        def run(arguments: tuple[str, ...]) -> str:
            if "exec" in arguments and "--help" not in arguments:
                raise RuntimeError("This preflight permits exec only with --help")
            result = subprocess.run(
                arguments,
                input="",
                cwd=workspace,
                env=environment,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if result.returncode:
                raise RuntimeError(
                    f"Offline command failed ({result.returncode}): {arguments!r}\n"
                    f"{result.stderr[-4000:]}"
                )
            return result.stdout

        version = run((executable, "--version")).strip()
        if version != f"codex-cli {EXPECTED_VERSION}":
            raise RuntimeError(
                f"Expected codex-cli {EXPECTED_VERSION}; received {version!r}. "
                f"Install npm package @openai/codex@{EXPECTED_VERSION}, "
                "or select its executable with --codex."
            )
        schema = workspace / "response.schema.json"
        schema.write_text(
            json.dumps(
                {
                    "type": "object",
                    "properties": {"ok": {"type": "boolean"}},
                    "required": ["ok"],
                    "additionalProperties": False,
                }
            )
        )
        native = _command(
            CodexCliConfig(executable=executable), workspace, schema, workspace / "response.json"
        )
        feature_arguments = tuple(
            value
            for index, flag in enumerate(native[:-1])
            if flag in {"--enable", "--disable"}
            for value in (flag, native[index + 1])
        )
        selected = {
            native[index + 1]: flag == "--enable"
            for index, flag in enumerate(native[:-1])
            if flag in {"--enable", "--disable"}
        }
        feature_output = run((executable, "features", "list", *feature_arguments))
        features = {}
        for line in feature_output.splitlines():
            fields = line.split()
            if len(fields) >= 3 and fields[-1] in {"true", "false"}:
                features[fields[0]] = fields[-1] == "true"
        # This pinned build reports unified_exec=true even for a standalone
        # --disable unified_exec. Record that fact; an accepted legacy flag is
        # not evidence that it disabled a tool. Check the effective code-mode,
        # shell, app and multi-agent controls independently.
        for name, enabled in selected.items():
            if name == "unified_exec":
                if name not in features:
                    raise RuntimeError("CLI did not report the legacy unified_exec feature")
                continue
            if features.get(name) is not enabled:
                raise RuntimeError(f"CLI feature {name!r} must be {enabled}")

        profiles = {
            "native_search": {
                "identity_enabled": True,
                "identity_lookup_enabled": True,
                "state_review_enabled": True,
                "investigation_lookup_enabled": True,
                "goal_lookup_enabled": True,
                "evidence_read_enabled": True,
            },
            "learning_result": {"learning_enabled": True},
            "learning_pass": {"learning_pass": True},
            "goal_reasoning": {"goal_reasoning_enabled": True},
            "identity_review": {"identity_review_enabled": True},
            "goal_review": {"goal_review_enabled": True},
            "person_goals": {"person_goals_enabled": True},
            "person_goal_review": {"person_goals_enabled": True, "person_goals_review": True},
        }
        parsed_profiles = []
        for name, options in profiles.items():
            configuration = _mcp_command_config(LOCAL_URL, TOKEN_ENVIRONMENT, 30, **options)
            servers = json.loads(run((executable, "mcp", "list", "--json", *configuration)))
            if len(servers) != 1:
                raise RuntimeError(f"Profile {name} did not isolate one native MCP server")
            server = servers[0]
            transport = server["transport"]
            if (
                server["name"] != "fyralis_search"
                or not server["enabled"]
                or transport["type"] != "streamable_http"
                or transport["url"] != LOCAL_URL
                or transport["bearer_token_env_var"] != TOKEN_ENVIRONMENT
                or server["tool_timeout_sec"] != 24.0
            ):
                raise RuntimeError(f"Profile {name} changed the native MCP configuration")
            parsed_profiles.append(name)
            if name == "native_search":
                run((*native[:-1], *configuration, "--help", native[-1]))

        resume_help = run((executable, "exec", "resume", "--help"))
        for option in (
            "--ignore-user-config",
            "--ignore-rules",
            "--output-schema",
            "--output-last-message",
            "--json",
            "--config",
            "--enable",
            "--disable",
        ):
            if option not in resume_help:
                raise RuntimeError(f"Resume does not expose required option {option}")
        if (workspace / "response.json").exists():
            raise RuntimeError("A help-only preflight unexpectedly generated a model response")
        return {
            "platform": platform.system(),
            "architecture": platform.machine(),
            "version": version,
            "requested_features": selected,
            "reported_features": {name: features[name] for name in selected},
            "legacy_flag_limit": {
                "unified_exec_requested": selected["unified_exec"],
                "unified_exec_reported": features["unified_exec"],
                "scope": "reported settings do not qualify host-tool confinement",
            },
            "native_exec_help": "accepted",
            "resume_options": "present",
            "mcp_configuration_profiles": parsed_profiles,
            "credentials": "empty temporary CLI home; no model credentials supplied",
            "model_execution": "not invoked",
            "scope": (
                "offline startup/configuration only; authenticated inference remains unverified"
            ),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default=CodexCliConfig().executable)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    try:
        result = check(arguments.codex)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        result = {"status": "incompatible", "reason": str(error), "model_execution": "not invoked"}
        status = 1
    else:
        result["status"] = "startup_configuration_accepted"
        status = 0
    rendered = json.dumps(result, indent=2) + "\n"
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered)
    print(rendered, end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
