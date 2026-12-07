# SAP B1 source plugin

Build from this repository with the root candidate. The plugin derives its version from
`src/fyralis/__init__.py` and depends on that exact Fyralis version. Install the matching
core and plugin wheels in the source worker environment before starting
`fyralis-source-gateway`; its arguments and disabled Think/route-release role policy are
the existing SAP native CLI contract.

Service Layer V1 and explicit database/DI V1/V2 profiles delegate to existing native
readers. Database engine, SDK, driver, helper and schema approval/pins remain required.
HANA/ODBC/COM imports stay optional. Helper sources remain in
`services/sap-b1-di-helper`; the core wheel owns their packaging. This plugin includes no
SDK or helper binary and enables no managed polling or production access.

The ingestion bridge binds one SourcePort per approved installation and up to four
resource callbacks. The native executor invokes a callback only after its lease,
attempt slot and fresh authority fence, following retained recovery. Gateway reads are
single-use within that callback scope; a generic fabricated SourceOperation is refused.
The executor decodes exact returned bytes and retains native capture/cursor/custody
ownership. A bounded page result does not establish canonical publication or coverage.

`compose_sap_b1_source_sync` accepts existing delivery and grounding callbacks and returns
the existing bounded SapB1SyncRunnerV1. Raw normalization, canonical Evidence,
grounding, app authorization, cutover and rollback continue through their native owners.
Offline fabricated evidence does not qualify real engines, clients, SDKs or partners.
