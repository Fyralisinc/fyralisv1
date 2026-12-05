"""Portable release profile for ERP exports and inbound WhatsApp."""

from pathlib import PurePosixPath

PROFILE_SOURCES = {
    "src/fyralis/connectors/__init__.py": "deploy/jagadamba/connectors.py",
    "src/fyralis/connectors/operations/__init__.py": "deploy/jagadamba/operations.py",
    "src/fyralis/app/cli.py": "deploy/jagadamba/cli.py",
    "src/fyralis/app/release_profile.py": "deploy/jagadamba/release_profile.py",
    "services/whatsapp-gateway/src/release-profile.ts": (
        "deploy/jagadamba/gateway-release-profile.ts"
    ),
    "services/whatsapp-gateway/.env.example": "deploy/jagadamba/whatsapp.env.example",
    "services/whatsapp-gateway/README.md": "deploy/jagadamba/whatsapp.md",
}
PROFILE_FILES = (
    "deploy/local/ingestion/.env.example",
    "deploy/local/ingestion/compose.yaml",
    "scripts/jagadamba_release.py",
    "scripts/run_whatsapp_gateway_core.py",
    "scripts/setup_local_whatsapp_gateway.py",
    "services/whatsapp-gateway/Dockerfile",
    "services/whatsapp-gateway/.env.example",
    "services/whatsapp-gateway/src/release-profile.ts",
    "services/whatsapp-gateway/package-lock.json",
    "services/whatsapp-gateway/package.json",
    "services/whatsapp-gateway/README.md",
    "services/whatsapp-gateway/tsconfig.json",
)

CONNECTOR_PACKAGES = (
    "ashby",
    "aws",
    "discord",
    "figma",
    "fireflies",
    "github",
    "gmail",
    "google_calendar",
    "google_drive",
    "google_workspace",
    "grafana",
    "hibob",
    "jira",
    "miro",
    "notion",
    "signal",
    "slack",
    "telegram",
)

SHARED_CONNECTOR_FILES = {
    "__init__.py",
    "api.py",
    "document_projection.py",
    "document_runtime.py",
    "documents.py",
    "http.py",
    "media.py",
    "normalization.py",
}
SHARED_OPERATION_FILES = {
    "__init__.py",
    "document_handoff.py",
    "jagadamba_inventory.py",
    "jagadamba_invoice.py",
    "jagadamba_procurement.py",
    "jagadamba_receivables.py",
    "jagadamba_review.py",
    "jagadamba_sales.py",
    "jagadamba_profitability.py",
    "jagadamba_cash_forecast.py",
    "jagadamba_expense_audit.py",
    "jagadamba_working_capital.py",
    "jagadamba_freight_audit.py",
    "local_formats.py",
    "workbench.py",
    "workflow_records.py",
}
UNUSED_SOURCE_PREFIXES = (
    "source_activation_",
    "source_document_projection_runtime_",
    "source_onboarding",
    "source_poll_runtime_",
    "source_raw_normalizer_runtime_",
    "source_trial",
    "source_webhook_runtime_",
    "telegram_",
    "trial_onboarding",
)
UNUSED_APP_FILES = {"local_role_entrypoint.py", "work_replies.py"}
UNUSED_SCRIPTS = {"scripts/qualify_goal_work_loop.py"}


def permits_path(name: str) -> bool:
    parts = PurePosixPath(name).parts
    if len(parts) > 3 and parts[:3] == ("src", "fyralis", "connectors"):
        domain = parts[3]
        if domain == "runtime":
            return True
        if domain == "operations":
            return len(parts) == 5 and parts[4] in SHARED_OPERATION_FILES
        return len(parts) == 4 and domain in SHARED_CONNECTOR_FILES
    if len(parts) == 4 and parts[:3] == ("src", "fyralis", "app"):
        module = parts[3]
        return (
            module not in UNUSED_APP_FILES
            and not module.startswith(UNUSED_SOURCE_PREFIXES)
            and all(
                not module.startswith((provider + "_", "source_" + provider + "_"))
                for provider in CONNECTOR_PACKAGES
            )
        )
    if parts[:2] == ("services", "whatsapp-gateway"):
        return "node_modules" not in parts[2:] and "dist" not in parts[2:] and ".test." not in name
    return name not in UNUSED_SCRIPTS
