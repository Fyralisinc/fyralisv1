# Managed Jira credential and stale-authority recovery — December 4

## Requirement and active inventory

A broker-only restored-grant test does not qualify the managed application that also restores
SQL lifecycle/OAuth/version state, mounted access leases and reviewed authority artifacts. Prove
that mismatched credentials/authority reject; an explicitly fenced broker rejects its old grant;
and a reviewed successor completes through native onboarding and survives cold reconstruction.
Preserve original stores, historical receipts, generation fences and publication controls.

Added gate:
`tests/deployment/test_managed_jira_recovery_native.py::test_restored_managed_credentials_correct_through_native_successor`.

| Producer / consumer / wiring | Exercised owner and boundary |
| --- | --- |
| Enrollment / issuance | Actual local broker HTTP begin/callback/redeem and generation-bound OAuth; fictional provider/enrollment |
| Managed composition | `_compose_jira`, its current-generation mounted app/bridge and PostgreSQL connection store |
| Credential staging / decoding | Versioned custody, digest-only SQL version store, one-key Kubernetes PATCH contract, mounted resolver and strict broker access lease |
| Authorized credential reads / refresh | Native Jira credential manager, broker enrollment/generation fence and durable retirement after failed refresh |
| Authority / publication | Reviewed private active/disabled artifacts, SQL lifecycle, CSRF-protected reconnect, site/project selection, bounded canary, ready and activation |
| Durable recovery | Native SQL snapshot dump/restore, matching-key encrypted broker copy, cold app construction and fresh-process read-only recovery |
| Other current consumers | The version/projection wrappers also serve other OAuth/machine profiles; no shared implementation changed, and their restore paths are not qualified by this Jira fixture |
| Further boundary | Managed polling, canonical Evidence/pre-Think read/outbox guards, Kafka/S3 and production deployment are outside this new gate |

The prior broker-only offline CLI/HTTP proof remains intact. This new test exercises its existing
fence owner directly before starting the synthetic restored listener. It adds no startup rollback
detector and does not repeat unchanged CLI/listener suites.

## Lifecycle and preservation

Added one explicitly enabled native test plus proof/learning records. No application/runtime code,
public contract, schema/migration, configuration field, real credential/source generation, image,
resource or Think/release setting changes. No existing test, assertion or contract is replaced.
No compatibility path, feature flag, background work, source reconnect or unattended observer is
added. Existing independent recovery witnesses and all historical receipts remain unchanged.

Each run creates two empty owned PostgreSQL databases and nonce roles on the identity-verified
existing local PostgreSQL, plus two fictional encrypted SQLite stores and private mount/artifact/
canary workspaces. The original fixture is copied only to isolate target recovery from its source.
No company database or real broker/key/mount is copied. The fake encryption key stays in the test
process; this is matching-key restoration, not a production key-service backup drill.

Native managed operations use the actual source-runtime role: NOSUPERUSER, NOBYPASSRLS,
NOINHERIT and no ownership of lifecycle/version tables. Existing current access policy is applied
only in owned DBs. Migration owner performs only setup/restore; non-owner backup performs dumps
and exact snapshot comparisons. No live grants or migrations change.

After compact custody, existing exact-OID/zero-client DB retirement and ordinary role drops run.
All owned broker/mount/artifact/canary directories retire after HTTP threads join. Preserve native
logs, SQL dumps, source hashes, ciphertext hashes, cleanup records and failed assertions. No live
owned copy remains; no forced disconnection or PostgreSQL file deletion. Keep this witness while
its selected recovery profile is supported; retire only with an explicit mapped replacement.

## Executed proof and corrected fixture assumptions

The first run completes the managed recovery interaction but fails its final audit assumption:
old grant phase is `replaced` after successor authorization, rather than still `revoked`. Review
actual broker semantics and retain both assertions: immediately after repeated offline fencing,
head is 2 and old grants are revoked; after explicit consent, old generation is replaced and the
new grant is active. No application fence is changed or historical failure removed.

The corrected flow passes. A further scoped run uses the actual source-runtime principal, rather
than the migration owner for managed writes, and also passes. The fresh-process extension first
fails because a full-default test serialization injects publisher credential fields into the
BYOC config. The existing validator correctly rejects the mixed credential modes. Serialize only
explicit fields (`exclude_unset=True`), matching the existing native configuration pattern;
keep that validation unchanged. Preserve this failure separately from product behavior.

Final exact-candidate execution passes **one native case, zero skips**, at 04:55:32 UTC:

1. Original fictional native OAuth/site/project/canary/ready/activation reaches generation-1
   ACTIVE and confirms its mounted credential version. Actual SQL backup/fresh-target restore
   has identical full schema/data/capability/migration snapshots.
2. After quiescing the original synthetic broker, copy its encrypted store independently. Wrong
   key fails readiness; the matching key permits offline fencing. Repeated fencing stays at head2
   with the original grant revoked and no provider rotation.
3. A valid but mismatched project artifact rejects native cold construction. Restoring its exact
   approved bytes permits construction. An unrelated mounted secret rejects before provider
   exchange/rotation or Secret rewrite.
4. Restoring matching old mounted bytes does not bypass the fenced broker on refresh: the native
   manager rejects, retires the old active credential version and requires administrator reconnect.
   Its page exposes Reconnect. Fake totals remain one original exchange and zero rotations.
5. Incorrect CSRF rejects. Correct native reconnect disconnects generation1 and allocates a SETUP
   generation2; broker retirement retries cannot mutate a successor. Fresh native callback/PKCE
   redemption obtains a new access-only grant, not a copied refresh token or predecessor grant.
6. With Secret projection deliberately delayed, native site selection returns actionable
   `Wait for the Secret projection` feedback before provider API reads; no successor activation
   artifact exists. Explicitly project the saved bytes, retry selection and finish reviewed
   project/canary/ready/activation successfully. Exactly one successor credential PATCH is staged.
7. Predecessor transition receipts remain an exact prefix, with its new disconnect receipt added.
   A retained predecessor bridge rejects reuse as no longer current. Cold composition recovers
   generation2 ACTIVE and its own active version1, with no additional exchange/rotation/PATCH.
8. A fresh Python process, without the test's bridge monkeypatch or cached objects, reconstructs
   the corrected managed app. Its SQL sessions are read-only, a socket.connect guard rejects external destinations,
   all Secret writes are rejected, and it reads generation2 ACTIVE/version1 successfully. Only
   content-free status is returned; no token/key is printed. Fake provider totals stay exactly
   two exchanges, zero rotations.
9. Original SQL snapshot and original encrypted source file hash remain exact. Restored broker
   has head2, old grant replaced/new grant active; target recovery adds its intended history.
   Independent final custody confirms the original PostgreSQL ID/full mount identity and DB/role
   catalog match every run's baseline, and every owned broker/mount/artifact fixture is absent.

The final wrapper's 55.564 seconds is tiny synthetic harness time, not production RTO. Final
independent custody at 04:56:18 reports 7,375,872,000 free bytes. Scoped Ruff lint/format and
whitespace checks pass. No unrelated application/provider/frontend/performance suite was run.
No real provider/model call, real consent, source state change or worker interruption.

## Custody, indexing and remaining gates

Private parent `/home/sarthak/fyralis-live-qualification/production-foundation-20261201` retains
`managed-credential-recovery-20261204` and its `-attempt2`, `-nonowner`, `-final`, `-cold-corrected`
siblings. They preserve each native log/result/source pin and fixture custody/cleanup. Final
fresh-process status and exact-candidate/five-run independent custody are in `-cold-corrected`.
Only fictional inputs are used; no secret-bearing snapshot is committed.

At 04:56:30 GitHub exact target cache is **59,230/85,181**, 25,951 missing, zero published vectors;
105,994 global rows are not target coverage. Fresh authority still matches. At 04:56:28 the native
qualifier keeps default:model pending and denies all12 retired snapshot views. At 04:53:10 the
pinned managed worker is Ready, zero pod OOM/restarts observed, 2CPU/2GiB and all56 Think/release
flags false. All24 approved Deployments are Ready at 04:56:55; original stopped database and
local-qualification namespace remain untouched. Final managed check at 04:58:48 again passes
exact image/module pins, parent-cgroup zero OOMs, zero pod restarts, unchanged 2CPU/2GiB and
all56 false Think/release flags.

Requirement → selected managed SQL/encrypted-store/mount/authority/onboarding owners → explicit
fenced recovery, corrected native success and fresh-process proof is complete for this synthetic
Jira BYOC profile. It does not automatically recognize an unfenced stale SQL/broker backup or
immediately revoke an unexpired copied provider bearer. Restore must remain isolated and follow
explicit fencing/review; external provider revocation and production key/enrollment recovery
remain unqualified. This test does not claim stale canonical reads/outbox claims are fenced merely
because credentials reject. Managed polling, other source profiles, a single coordinated
SQL/S3/Kafka/key/credential drill, real account/current-authority recovery, representative load/
history/retention/freshness/RPO/RTO, exact deployed artifact and full GitHub publication/read/
managed-restart remain open. No new architectural decision; decisions.md stays unchanged.
