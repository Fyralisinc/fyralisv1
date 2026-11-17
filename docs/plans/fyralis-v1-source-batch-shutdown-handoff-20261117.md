# Human-paused source qualification — 2026-11-17

**Historical shutdown checkpoint; resumed by the user's November17 “continue”.** Current v30
state and executed proof supersede this checkpoint in the
[qualification report](../reports/fireflies-grafana-figma-local-qualification-20261117.md).
The original pause receipt remains preserved; all nine roles are now running with Think disabled.

The user explicitly paused work to shut down the laptop. **Do not resume workers, tests,
provider calls or implementation until the user resumes.** Think and route release remain false.
Employee access control and domain/Cloudflare remain deferred.

## Shutdown checkpoint

All nine `local-qualification` collaboration Deployments are scaled to zero; no pods remain.
Producers stopped before consumers. The managed collaboration port-forward service is stopped.
Native lifecycle states, credentials, Kafka offsets, checkpoints, PVC and raw storage were retained.
This is operational quiescence, not a source lifecycle reset or a new authorization requirement.
Working-tree changes and private failed/qualified receipts are preserved; no commit/merge occurred.

Private root: `/home/sarthak/fyralis-live-qualification/collaboration-20261115/`.
`HUMAN-PAUSE-CURRENT.json` points to
`human-pause-sources-v28-20261116T182706875655Z/receipt.json`.
The UTC filename falls on November 16; the user's local date is November 17.
Its verified PostgreSQL custom archive is 5,854,588 bytes, SHA256
`12d3c72c75baa2e4f0c2da09e0dfac490c568c08175e8f6d5586788c6c795a84`.
This is a consistent database archive, not a coordinated Kafka/S3 disaster-recovery proof.
Shared local infrastructure was left intact for normal operating-system shutdown.

## Applied versus pending

- Deployed image: `fyralis-collaboration-qualification:v28`, Docker digest
  `sha256:ae61fb087bdb324ac73fa08ae09aebe88acab3b000aa7893e062ca25daddd830`.
  The immutable v27 overlay contains 57 qualified files; complete image parity covers 1,238 files.
  `v28-image-source-snapshot.json` is authoritative. No credentials or unrelated WIP were copied.
- Database: 244 migrations, digest
  `34b9514545726ddb81c4dfd12901d5c2548c111211e664af9d24f5a195881efd`.
  Forward 046–048 and existing-role policy
  `dcc7e1c734e9e60b647158e4d610af32977813ef591fab85e826266c38f8bb66`
  are applied; all 241 historical checksums and raw generation counts were preserved.
- Current ConfigMap candidate is `onboarding-sources-v28.json`; it preserves existing sources
  and adds Fireflies/Grafana/Figma. Initial Fireflies bound is 30 days, canary ceiling 3.
- Current profile is `deploy/local/collaboration/`; all nine desired replicas are 1 in the
  manifests, but the explicit human pause overrides that desired state operationally.
  Do not apply the manifests merely to inspect them while paused.
- Evidence uses the dedicated `evidence-raw-reader` credential. Actual application GET succeeds;
  List, prefix Put and admin access deny. Its expiry is December 16 at 18:09:52 UTC.
  Root/writer credentials were not given to Evidence. The local IAM key is not target-cloud proof.

| Source | Durable state at shutdown | Current evidence / outstanding work |
| --- | --- | --- |
| Fireflies | g1 HEALTHY, principal-accessible scope, ceiling 3, one real canary sample | Actual managed handlers completed saved-key projection, verify, selection, private body canary, approval and activation. Producer reached HEALTHY. A corrected-role read found 7 documents/34 sections; full custody/current-read/route observer and restart qualification remain pending. |
| Grafana | g1 AUTHORITY_VERIFIED, no scope selected | New saved token verified in Kubernetes. Cold composition lost ephemeral discovery state before selection. Minimal fix exists but its new native correction gate is not green; not deployed. User added `FYRALIS-GRAFANA-LIVE-20261116-G1` on Atlas – Release Readiness. Do not ask for it again without checking saved data/window. |
| Figma | g1 AUTHORITY_VERIFIED, no scope selected | Saved PAT verified in Kubernetes. Cold-selection source-only fix is native-qualified and frozen, but not deployed. Exact approved file is `xvykbh24CpJqzCdXD6H7hG`. Human attested personal token/file_content:read/21 days; conservative configured expiry stays December 7. |

Neither Grafana nor Figma requires the token to be pasted again. v29 has **not** been built or
deployed. Do not use current workspace source files as evidence of deployed behavior.

## Preserved failures and executable correction points

1. Evidence profile removed `envFrom` to remove writer credentials but omitted
   `FYRALIS_EVIDENCE_CONSUMER_GROUP`. The fallback group encountered unrelated historical Slack
   authority. Restore the exact original Secret reference; never advance offsets or relax Slack
   authority. This correction is applied and Evidence became ready. Five profile checks now gate
   transport identity; freeze `managed-profile-evidence-group-correction-20261116T181551359335Z/`.
2. First live Fireflies body returned `sentences: null`. Source parsing now treats present null
   like an empty array, while rejecting missing fields and malformed scalars. Actual private
   canary skipped that body and parsed the next 31-sentence transcript. All included in v28.
3. Live handler checkpoint receipts
   `sources-v28-managed-onboarding-20261116T182009453360Z.json` (Grafana) and
   `sources-v28-managed-onboarding-20261116T182009086243Z.json` (Figma) reproduce cold-selection
   failure after durable verification. Preserve them; do not bypass by retaining one warm object.
   Figma fix freeze: `figma-cold-verified-selection-freeze-20261116T182347414201Z.json`.
   Grafana partial fix/test freeze: `grafana-cold-selection-paused-20261116T182620533903Z/`.
   Grafana's warm check passes, but its new native gate stops on an HTTP feedback assertion;
   inspect that contract and finish successful correction before packaging.
4. The metadata observer used the identity role for document-owner tables and failed 42501.
   Existing document-projection grants suffice; no new grants are needed. Diagnostic receipt
   `next-sources-observer-privilege-diagnostic-v28-20261116T182543021043Z.json` proves that exact
   query under the correct nonowner role. Corrected helper
   `read_next_sources_prethink_metadata_v28.py` SHA256
   `b71385100ac9df947582ece115d69ac70e7fb52a3b6703d90d47bf38e6f3d80f`
   has not received a full rerun. Its own pause handoff is preserved.

## Resume order after explicit user instruction

1. Read this handoff, AGENTS/learnings and the source-batch plan. Inspect actual local containers,
   cluster, persisted state and the pause receipt before any restart. Preserve all failed artifacts.
2. Finish only Grafana's cold-selection correction gate. Verify Figma's frozen hash. Build a small
   qualified v29 overlay over v28; no new schema/policy change is currently required.
3. Re-establish local infrastructure as needed without resetting storage. Verify existing metadata
   credentials rather than rerunning bootstrap/rotation scripts. Restore consumers first, then
   onboarding; retain poll/webhook at zero until safe to resume. Restore the port-forward service.
4. Resume Grafana/Figma from AUTHORITY_VERIFIED: select reviewed scope, private canary, fresh
   approval and activation. Use actual managed handlers, retained keys and correct generation.
   Keep the external operator browser session distinct from maintenance-handler evidence.
5. Start producers last. Run the corrected three-source observer and correlate real raw custody,
   normalization, canonical/current reads and durable pre-Think delivery. Check the Grafana marker.
   Fireflies document-route publication and Evidence READY_FOR_THINK are different boundaries.
6. Reuse shared fault gates. Test the necessary actual pod restart/checkpoint recovery and stable
   canonical identities; no cursor/offset reset. Record unavailable fresh provider work/public
   webhooks/company-plan/admin/target-cloud qualifications honestly.
7. Update the readiness matrix and learning records with executed proof. All-source/cloud/PR/merge
   closure is still open; do not claim this paused batch completes the original 17-source objective.
