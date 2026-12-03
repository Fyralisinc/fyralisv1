from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO


def _parser() -> argparse.ArgumentParser:
    from fyralis.app.commands import RuntimeRole

    parser = argparse.ArgumentParser(prog="fyralis")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version")

    onboarding = commands.add_parser("source-onboarding")
    onboarding.add_argument("--config", type=Path, required=True)
    onboarding.add_argument("--host", default="127.0.0.1")
    onboarding.add_argument("--port", type=int, default=8790)
    onboarding.add_argument("--tls-certificate", type=Path)
    onboarding.add_argument("--tls-private-key", type=Path)

    telegram = commands.add_parser("telegram-onboarding")
    telegram.add_argument("--host", default="127.0.0.1")
    telegram.add_argument("--port", type=int, default=8789)
    telegram.add_argument("--authority", type=Path, required=True)
    telegram.add_argument("--library", type=Path, required=True)
    telegram.add_argument("--native-pin", type=Path, required=True)
    telegram.add_argument("--session-root", type=Path, required=True)
    telegram.add_argument("--output", type=Path, required=True)
    telegram.add_argument("--application-version", default="fyralis-v1")

    release = commands.add_parser("release")
    release_commands = release.add_subparsers(dest="release_command", required=True)
    release_commands.add_parser("inspect")

    migrations = commands.add_parser("migrations")
    migration_commands = migrations.add_subparsers(dest="migration_command", required=True)
    migration_commands.add_parser("inspect")
    migration_commands.add_parser("apply")

    roles = commands.add_parser("roles")
    role_catalog_commands = roles.add_subparsers(dest="roles_command", required=True)
    role_catalog_commands.add_parser("inspect")

    role = commands.add_parser("role")
    role_commands = role.add_subparsers(dest="role_command", required=True)
    role_names = tuple(item.value for item in RuntimeRole)
    run = role_commands.add_parser("run")
    run.add_argument("role", choices=role_names)
    probe = role_commands.add_parser("probe")
    probe.add_argument("role", choices=role_names)
    probe.add_argument("kind", choices=("live", "ready"))
    return parser


def _print_json(value: object, output: TextIO) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")), file=output)


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    output = stdout or sys.stdout
    error_output = stderr or sys.stderr
    environment = os.environ if environ is None else environ
    args = _parser().parse_args(argv)

    if args.command == "version":
        from fyralis import __version__

        print(__version__, file=output)
        return 0
    if args.command == "source-onboarding":
        import signal

        from fyralis.app.source_onboarding_admin_http import build_source_onboarding_admin_server
        from fyralis.app.source_onboarding_runtime import (
            compose_source_onboarding_runtime_v1,
            load_source_onboarding_runtime_config_v1,
            validate_source_onboarding_listen_v1,
        )

        runtime = None
        try:
            tls_paths = (args.tls_certificate, args.tls_private_key)
            if (tls_paths[0] is None) != (tls_paths[1] is None):
                raise ValueError(
                    "source onboarding TLS certificate and key must be supplied together"
                )
            tls_enabled = tls_paths[0] is not None
            validate_source_onboarding_listen_v1(args.host, args.port, tls_enabled=tls_enabled)
            config = load_source_onboarding_runtime_config_v1(args.config)
            runtime = compose_source_onboarding_runtime_v1(config, environment=environment)
            server = build_source_onboarding_admin_server(
                runtime.application,
                host=args.host,
                port=args.port,
                allow_non_loopback=tls_enabled,
            )
            if tls_enabled:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                assert args.tls_certificate is not None
                assert args.tls_private_key is not None
                context.load_cert_chain(args.tls_certificate, args.tls_private_key)
                server.socket = context.wrap_socket(server.socket, server_side=True)
        except Exception:
            if runtime is not None:
                runtime.close()
            error_output.write(
                "Source onboarding startup failed; check configuration and dependencies\n"
            )
            return 78

        def stop_onboarding(signum: int, frame: object) -> None:
            raise KeyboardInterrupt

        previous_handler = signal.signal(signal.SIGTERM, stop_onboarding)
        scheme = "https" if args.tls_certificate is not None else "http"
        print(f"Sources onboarding: {scheme}://{args.host}:{args.port}", file=output)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            runtime.close()
            signal.signal(signal.SIGTERM, previous_handler)
        return 0
    if args.command == "telegram-onboarding":
        from fyralis.app.telegram_onboarding import write_telegram_installation_v1
        from fyralis.app.telegram_onboarding_http import (
            TelegramOnboardingHttpApp,
            build_telegram_onboarding_server,
        )
        from fyralis.app.telegram_onboarding_runtime import (
            compose_live_telegram_onboarding_v1,
        )

        if args.host != "127.0.0.1" or not 1 <= args.port <= 65535:
            error_output.write("Telegram onboarding must use 127.0.0.1 and a valid port\n")
            return 78
        transport = None
        try:
            telegram_service, transport = compose_live_telegram_onboarding_v1(
                authority_path=args.authority,
                library_path=args.library,
                native_pin_path=args.native_pin,
                session_root=args.session_root,
                application_version=args.application_version,
                environment=environment,
            )
            app = TelegramOnboardingHttpApp(
                telegram_service,
                on_activation=lambda installation: write_telegram_installation_v1(
                    args.output,
                    installation,
                ),
            )
            server = build_telegram_onboarding_server(app, host=args.host, port=args.port)
        except ValueError as exception:
            error_output.write(f"{exception}\n")
            if transport is not None:
                transport.close()
            return 78
        print(f"Telegram onboarding: http://{args.host}:{args.port}", file=output)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            assert transport is not None
            transport.close()
        return 0
    if args.command == "release":
        from fyralis.app.release import runtime_release_inspection

        _print_json(runtime_release_inspection(), output)
        return 0
    if args.command == "roles":
        from fyralis.app.commands import role_inspection

        _print_json(role_inspection(), output)
        return 0
    if args.command == "role":
        from fyralis.app.commands import RuntimeRole
        from fyralis.app.local_role_entrypoint import LocalRoleLifecycle, compose_local_role_process
        from fyralis.app.worker import (
            ProbeKind,
            RoleDisabledError,
            RoleRuntimeUnavailableError,
            compose_role_process,
        )

        try:
            role = RuntimeRole(args.role)
            lifecycle = (
                LocalRoleLifecycle(idle_wait_seconds=5.0)
                if role is RuntimeRole.CODE_INDEX
                else LocalRoleLifecycle()
            )
            if args.role_command == "probe":
                process = (
                    compose_role_process(role, environment)
                    if args.kind == "live"
                    else compose_local_role_process(
                        role,
                        environment,
                        lifecycle=lifecycle,
                        readiness_probe=True,
                    )
                )
                try:
                    result = process.probe(ProbeKind(args.kind))
                finally:
                    process.close()
                _print_json(result.as_dict(), output)
                return 0 if result.ok else 1
            with lifecycle.installed_shutdown_handlers():
                process = compose_local_role_process(role, environment, lifecycle=lifecycle)
                process.run()
            return 0
        except (ValueError, RoleDisabledError, RoleRuntimeUnavailableError) as error:
            error_output.write(f"{error}\n")
            return 78
    if args.command == "migrations" and args.migration_command == "inspect":
        from fyralis.app.migrations import migration_inspection

        _print_json(migration_inspection(), output)
        return 0
    if args.command == "migrations" and args.migration_command == "apply":
        database_url = environment.get("FYRALIS_DATABASE_URL")
        if not database_url:
            error_output.write("set FYRALIS_DATABASE_URL before applying migrations\n")
            raise SystemExit(2)
        expected_migration_set_digest = environment.get("FYRALIS_EXPECTED_MIGRATION_SET_DIGEST")
        migration_attempt_id = environment.get("FYRALIS_MIGRATION_ATTEMPT_ID")
        if not expected_migration_set_digest or not migration_attempt_id:
            error_output.write(
                "set FYRALIS_EXPECTED_MIGRATION_SET_DIGEST and FYRALIS_MIGRATION_ATTEMPT_ID "
                "before applying migrations\n"
            )
            raise SystemExit(2)
        from fyralis.app.migrations import (
            apply_migrations,
            assert_expected_migration_set_digest,
            assert_migration_attempt_id,
            load_migration_bundle,
        )

        bundle = load_migration_bundle()
        assert_expected_migration_set_digest(expected_migration_set_digest, bundle=bundle)
        assert_migration_attempt_id(migration_attempt_id)
        import psycopg

        with psycopg.connect(database_url) as connection:
            apply_migrations(connection, bundle)
        print("migrations: PASS", file=output)
        return 0
    raise AssertionError("argparse accepted an unknown command")
