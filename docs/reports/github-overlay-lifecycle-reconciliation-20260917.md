# GitHub PR-overlay lifecycle reconciliation — 2026-09-17

GH-K12B2B adds an inactive fail-closed reconciler. It retires active overlay registrations when the
source is disabled, installation ID/generation changes, Repository access is removed, or a PR is no
longer in the trusted open-PR inventory. Rows and graph evidence are preserved; only active
authority is withdrawn. A real disposable PostgreSQL test passed retain-then-close reconciliation.
No provider, reader, MCP, model or production path is activated.
