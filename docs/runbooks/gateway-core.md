# Gateway Core V1

Gateway Core connects explicitly installed channel and source plugins to existing native owners.
Registration selects trusted code and installation scope; it grants no principal, source access,
review, worker activation or model allowance. The implementation/report ledger is
[Gateway V1](../reports/gateway-core-v1-20261207/p0-inventory.md).

## Install the matching candidate

Development uses the root uv workspace:

```sh
uv sync --frozen --all-groups
```

The default development groups include the three inert Python plugins. Pytest and mypy source
paths are committed; existing commands do not depend on a private `.pth` adjustment. Python3.12
is the selected root/plugin profile. Optional SAP clients and drivers are not installed by this.

Build the controlled root wheel with the existing Hatch backend:

```sh
python -m hatchling build -t wheel
```

It contains three separate inert plugin wheels under `fyralis/gateway_plugins/`. The existing
root-wheel digest therefore covers the complete selected code. The Docker build installs those
wheels with `--no-index --no-deps` after the root wheel; its controlled input inventory is unchanged.
An ordinary root sdist includes the plugin Python sources and shared build hooks and can rebuild
the bundle. Individual plugin sdists deliberately refuse: build candidate wheels from the complete
root source instead of distributing detached source trees with missing external version inputs.

Each plugin's version and exact Fyralis dependency come from the root version source. A generated
pin also binds every root Python source byte. Installed plugin import refuses a missing/mismatched
pin before native worker ownership. Install the root and three extracted plugin wheels together;
matching semantic version alone does not identify the tested candidate. Keep wheel hashes and
module-origin receipts with the release. No SDK/driver is bundled or redistributed.

## Active channel paths

The configured ProductGoalApiHttpApp mounts the web ChannelPort. Finite requests become closed
serializable native wire contracts; exact response status/headers/body/digest return through core
render/delivery. The fixed native dispatcher owns authentication, parsing, native journals and
fresh release. Ephemeral bearer/cookie/CSRF/session credentials never enter serializable replay
data. ProductBrowserSessionApp remains the outer origin/session/CSRF/logout boundary.

Web installation identity is canonically framed from tenant, principal and native actor; permission
sets, policy revisions, session tokens and filesystem locations cannot rename it on restart.
Native permissions are rechecked independently. Streaming/events and existing binary custody use
the explicitly listed native transport exceptions in [web routes](../../plugins/web/python/ROUTES.md).
Admin/auth/static and unavailable optional APIs retain their native classifications.

HTTP write/admission/202/SSE-start is not browser presentation. The selected six-routine profile
uses explicit native review tokens and exposes no implicit browser approval. Broader analytics
parent-preview confirmation requires a separate authenticated presentation contract before it can
be selected; this delivery does not advertise it as a gateway-qualified profile.

The configured WhatsApp runner wraps the exact ProductAskApplication and WorkspaceActions owners
once. Text, voice and approved uploads share it. Native stores still own verified sender/pairing,
principal/chat/installation/generation, original cutoff, request mapping, selected scope,64-turn
limit/reset, claims, retained bytes and suppression. Native admitted thread/cutoff references pass
through core; workspace controls do not invent per-command conversations.

WhatsApp plugin render/delivery stages the same exact native bytes through confirmed broker
custody. Physical encrypted session/inbox/send custody remains in `plugins/whatsapp/edge`.
Only its exact native Sent record before the original cutoff supplies implicit authority.
Pending/ambiguous sends and Kafka acceptance never approve a review. Unknown external sends are
not blindly retried or described as exactly-once. Passive Work/trial notifications reuse this
delivery binding and never progress Work.

Native required Work decisions render the complete digest basis once, with Work/version/status,
objective/question, expiry, full proposed action/source basis and explicit native control fields.
Repeated frame/audit history is omitted. Every required byte must fit the existing8192-character
limit; an oversized complete basis returns safe feedback without a partial digest/approval command.
The native Work owner still rechecks requester, version, source, expiry, results and exact action.

After a complete `work.read` decision review has reached the same WhatsApp chat, the CEO can
reply **Confirm** to approve that exact version, wait and basis. A pending or oversized review
cannot authorize this reply. Source withdrawal, expiry or a changed Work still requires correction
and a fresh review. This uses the existing Work control path; a generic command without a delivered
exact review gains no approval authority. [Synthetic company proof and current limits](../reports/sap-b1-ceo-e2e-20261209.md).

## Active source paths

Both configured SAP poll compositions and the existing retained foreground sync use the explicit
SourceApplicationPort and SAP SourcePort binding. The callback runs only in the existing native
fresh-read branch after receipt/object recovery, approved acquisition, lease, attempt reservation
and I/O guard. Its active single-use operation/config/source binding refuses forged/replayed reads.
SL and DB/DI returned bytes are decoded/accounted again by the existing native executor.

Receipt-first recovery invokes no plugin/provider/object refetch. Acquisition/capture IDs,
allowances, cursor CAS, raw custody, normalizers, sole canonical Evidence writer, grounding,
coverage, withdrawal/effect guards and cutover remain native. Gateway adds no SQL writer or loop.
Source-role Think/route-release remain disabled; inference uses a separate application role.

The selected bounded OFFLINE methods are SL V1, SQL-shaped database V1/V2 and fake DI/COM V1/V2
for Items, BusinessPartners, Orders and Invoices. Real drivers/engines/SDK/Windows/partner profiles
remain separately held. `real_schema_v2.json` retains SHA256
`01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4`.
The native helper stays in `services/sap-b1-di-helper`. Four resources do not prove payment/aging/
complete stock; missing is not deleted/zero and terminal transport is not business coverage.

## Adoption and code rollback

No schema migration or new role grant is required. Native journals/custody are authoritative in
both versions; no gateway state is copied or assigned a new request/command/capture identity.

1. Quiesce the affected installation's existing workers using their current ownership/leases.
   Do not run old/new consumers as competing writers or disconnect another owner's clients.
2. Retain pending/staged/ambiguous native records and exact bytes. Bind the same configured native
   principal, installation/generation and application, then start the new owner once.
3. Re-read through native owners before release. Existing native claims fence concurrent recovery;
   an unseen/stale/withdrawn review remains unusable. Correct with an explicit fresh read/review.
4. For code rollback, quiesce the new owner and run the prior native composition against the same
   compatible schema and retained IDs/bytes. Never replay a completed effect or reset allowance,
   generation, source cursor or uncertainty. Native pending→new-stage→native-publish→ambiguous
   re-adoption is an executable current witness.
5. Source method cutover/rollback uses the existing assessed SAP APIs. Changed assessment inputs
   refuse activation; injected failure rolls back atomically and allows corrected same-assessment
   retry. Rollback takes a strictly newer generation and preserves history/richer-field approvals.

## Offline gates and qualification limits

Configure the existing owned PostgreSQL fixture DSNs through the environment; never put credentials
in the repository or command receipts. `PGOPTIONS='-c jit=off'` is a per-process correctness setting,
not a latency claim. Run:

```sh
make consolidation-check
make test-gateway-current
```

The current target preserves the original full behavior/mutation and WhatsApp89/four-edge recipes,
then adds typed/native/channel/source, package/release and complete journey gates. All109 original
guarantees remain; the new gateway obligation is110th. Individual phase targets are available in
the Makefile. Installed native execution is checked separately with source paths overridden and
every Fyralis module origin asserted; an import/help probe alone is not that execution proof.
`test-gateway-installed` depends on packaging and verifies the four retained wheel hashes,
current core/plugin source bytes and outside-checkout module origins before native execution.
Its marked temporary artifact is retained until that consumer finishes, then retired explicitly.
`gateway-static` checks all three Python plugins and the narrow public/native bridge import
policy. Gateway itself can import only foundation/self; optional vendor SDK imports are forbidden.

The complete provider-free journey uses actual acquired/normalized/canonical/grounded SAP Evidence,
ordinary authorized source reads through both channels, a complete native review, explicit decision,
one real local artifact write/readback, native completion and originating-chat outcome. It does not
seed a precomputed answer or enable Think on source workers.

This engineering does not resume CI, paid/live models, physical handset sends, vendor imports,
live SAP, partner/company activation, production gateway writer installation, held performance,
Windows/larger-history qualification, VPN, SAP writeback or a recurring scheduler. The restricted
Jagadamba release has an inherited native startup failure in its pruned SAP import closure,
reproduced from the baseline wheel. Its web/WhatsApp startup and source entrypoint are not
qualified by the full-root proof. The repository-wide architecture gate also retains the exact
43 baseline violations; the new gateway boundaries add none. See the candidate receipts and matrix.
