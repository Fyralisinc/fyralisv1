# Rendered environment admission — December 3

Requirement: malformed rendered environment structures must return actionable, content-free
violations before bundle normalization. Explicit correction must complete through the real native
file-publication boundary without bypassing identity, credential or migration controls. This resumes
the recorded malformed-env deployment debt; it is not a chart rollout or blanket release claim.
See [the scoped plan and lifecycle](../plans/deployment-environment-admission-20261203.md).

## Failure, affected owners and replacement

The original identity/selector mutation test reproduces AttributeError in _github_code_bundle:
its cross-workload gate comparison reads a scalar webhook env entry before common role validation.
Other existing environment readers assume hashable names/plain values and mapping references.
Thus filtering only that one scalar would leave current producers and normalizers uncovered.

Pinned Helm produces Deployment and migration Job container env lists. parse_rendered_documents
performs YAML decoding. validate_rendered_documents calls GitHub code, onboarding API network,
Evidence approved-state, Miro/Notion app and Notion webhook normalizers before its common exact-role
checks. These owners consume env for credentials, mount policy, Secret aliases and gate consistency.
CLI main consumes returned violations, and write_migration_attempt_documents validates before
publishing three private YAML documents. Its read-only selector is not a publication authorization.

A small structural gate now runs once at validate_rendered_documents entry, before all normalizers.
For existing container envelopes it requires an explicit env list, object entries with nonempty
string names, string plain values, mapping references and string/boolean reference fields. It
reports zero-based document/container/entry locations and a correction/rerun instruction, without
echoing malformed values. It does not remove, default, normalize or mutate caller entries. Valid
structures still traverse every existing role/credential/security/image/migration check. Incorrect
keys, duplicate/unknown variables, reference identities and mutually invalid fields retain their
existing semantic denial owners. General malformed non-env Pod/document structures are outside
this narrow claim; no generic recursive YAML validator is introduced.

Added: one private structural helper, focused tests, plan/report and private proof receipts.
Modified: only the deployment-checker entry and meaningful records. Superseded: normalizing unsafe
env structures before their shape is checked. Preserved: parser/chart/schema, all bundle/role checks,
CLI/public function signatures, signed-artifact/source fences, migration identities, writer modes,
no-overwrite behavior, historical fixtures and all prior assertions. No chart/schema/migration,
dependency, feature flag, compatibility path, signing/image/release/cluster action, database copy,
source credential/state or resource-policy change. The existing release-contracts target discovers
the new test file; Makefile and consolidation fingerprints are unchanged.

## Executed proof and failed approaches

The unchanged original mutation test fails before repair; the complete same test passes afterward,
including all identity/selector/security/scaling cases following its formerly crashing scalar case.
The structural RED uses three profiles: active roles, a stopped current migration attempt, and
combined optional Miro/Notion app/webhook/onboarding/Evidence-state configuration. Seven initial
shape families fail in all three profiles (21 cases), plus the native publication correction case.
Three additional reference-field cases fail before repair. Original RED XML and all setup failures
are preserved, not overwritten.

The final focused command passes 35 cases, zero skips: 24 shape/profile cases iterate every current
rendered container producer; one native serialized-YAML/migration-writer correction; the original
identity/selector mutation witness; exact operator password/Secret wiring; and eight native code
profile/authority correction checks. Malformed values never enter feedback, both invalid/original
documents remain unchanged, and the same original render passes after explicit correction.

The native writer receives malformed decoded YAML and rejects before creating its destination.
Correction with the same current pinned render writes exactly ServiceAccount/NetworkPolicy/Job to
three 0600 files in a 0700 directory. Reusing the output directory remains forbidden without changing
bytes; a wrong installed-bundle digest still rejects before publication. These are real local writer
operations, not a fake publisher or production deployment. No database migration is applied.

Initial migration setup used an immutable November fixture whose old digest no longer matches the
installed bundle. Its rejection is retained. The new test makes a separate temporary values copy
with the exact current load_migration_bundle digest; the historical fixture and its assertions are
not edited or relabeled as current proof. No old migration evidence is retired. That historical
full-suite expectation, the separately recorded long-name test helper and unrelated prior import
failures are not repaired or counted as passing here.

An early matrix redundantly round-tripped the whole unchanged YAML for every container. Only that
owned pytest process was stopped with SIGINT; its partial receipt is preserved and not counted as
a complete gate. The final matrix checks every producer/type at the native validator owner, reuses
immutable original renders, and retains the actual YAML decoder/private-writer correction. This
removes redundant test work without dropping malformed shapes, producer coverage or meaningful
assertions. The existing model worker/source was never stopped by this test adjustment.

Private receipts: /home/sarthak/fyralis-live-qualification/production-foundation-20261201,
deployment-environment-{original-red,shape-red,current-shape-red,reference-red,positive,
focused-positive}-20261203.xml and the owned-matrix-stop receipt. The pinned Helm v3.21.4 executable
matches validation.json SHA256; no tool/dependency version changes. Scoped Ruff/format/mypy pass.
Static consolidation preservation passes; existing Makefile recipes and witness fingerprints remain unchanged. No larger release aggregate,
model/provider call, allowance change, paid/paused resumption or frontend test is needed here.

## Limits and current indexing

This closes the scoped malformed-environment correction gate, not full signed-release, arbitrary
manifest-shape, cloud, load, restore, privacy-profile or production readiness qualification. No
new compatibility path, persistent test server or owned database remains. Local fixture files are
isolated synthetic outputs; original data and failed receipts remain preserved.

At 07:12:04 UTC current default coverage is 16,038/85,181 canonical inputs cached, 69,143 missing
and zero published vectors; global cache 62,802. The retained qualifier passes fresh authority,
exact capture pin, strict 2 CPU/2 GiB and all 12 retired-view denials. The same authorized local
campaign continues; full publication/input-vector/current-read/final-restart and sustained memory
qualification remain OPEN. Think/route release remain disabled. Final pod/cgroup/cleanup evidence
is recorded below; no running image or deployment is changed by this work.

At 07:15:00 UTC the same managed Pod as the initial 06:11:46 handoff remains Ready, attempt 11
RUNNING with a fresh lease, zero restarts and zero parent oom/oom_kill/oom_group_kill. The unchanged
2 GiB memory.max is 2,147,483,648 bytes; current/peak charge is 2,136,256,512/2,147,667,968 and
max-pressure count is 584. Anonymous/file charges are 1,863,925,760/243,384,320 bytes. Reclaim
pressure stays explicit; this observed interval is not full/sustained qualification. Global cache
is 62,930. All 56 explicit Think/release settings are false; source state and runtime source hashes
match. No owned fixture DB is retained (none was created for this proof), and free space at that
check is 7,755,370,496 bytes. Current snapshots/counter/pod-identity and source/cleanup receipts are
private in deployment-environment-managed-closeout-20261203.json; no production data is copied.

The completed implementation adds only the early structural gate and its tests. No existing
validator/test/fixture/role contract is removed. Existing per-role shape checks still protect the
normalized envelopes and exact policies. All local test outputs are synthetic isolated files; no
new database, compatibility mode, observer or ongoing test server remains. The long-release-name
inspection helper and historical full-suite fixture expectations remain separate open debt.

Final exact-target observation at 07:18:49 UTC: 16,382/85,181 inputs cached, 68,799 missing, zero
published vectors and 63,146 global entries. At 07:18:40 the same initial managed Pod remains Ready
with zero OOM/restarts, all 56 flags false, source state and two-module runtime pins unchanged; no
fixture database is retained. Free space is 7,474,692,096 bytes. These are dated progress/resource
observations, not passed capacity, retention, recovery or complete indexing gates. Final private
receipt: deployment-environment-final-managed-20261203.json.
