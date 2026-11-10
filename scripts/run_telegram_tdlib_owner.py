"""Compatibility entry point for existing operator scripts and runbooks."""

from fyralis.connectors.telegram.tdlib_owner_cli import main

if __name__ == "__main__":
    raise SystemExit(main())
