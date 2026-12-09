# Channel plugin physical move and consumer proof

Moved the clean engineering worktree's `web` to `plugins/web/client` and
`services/whatsapp-gateway` to `plugins/whatsapp/edge` with `git mv`. All353 tracked
files matched their recorded SHA-256 immediately after the move. At final review,
350 remain byte-identical; the only3 changed moved files are the edge README and
contracts/outcomes tests. Reversing their exact directory/fixture-depth substitutions
recovers every original byte. Both moved lockfiles retain their original clean
baseline bytes. The original checkout's independently dirty web lockfile has the
same before/after digest and was never modified.

The full moved-file hashes, active consumer inventory, current consumer hashes,
commands and failures are in [p6-channel-move-proof.json](p6-channel-move-proof.json).
Owned dependency symlinks exist only in the new worktree; original dependencies
were reused without installation or lockfile changes. The pinned Baileys build
reported the existing repair verified, with no patch application.

Active consumers updated include Make gates; Python launchers and static-root
fences; company release/build/verification inventories; qualification source
closures and frozen node_modules references; deployment examples; current runbook
commands; full existing path-sensitive Python witnesses; shared TypeScript fixture
URLs; cloud source-manifest path keys; font-license attributes; and both current
workflow files. Reversing only the two directory substitutions reproduces both
workflow files exactly: jobs, actions, flags, permissions and execution policy are
unchanged. No workflow or deployment was executed.

The company release inventory now includes all3 Python plugin source packages and
pyprojects, both shared build hooks and the existing15 SAP helper source/resource
inputs at their original `services/sap-b1-di-helper` location. The moved frontend
source filter uses the new4-part prefix and4-part relative slice, retaining the
original prototype/test exclusion. Source manifests include actual plugin imports
without copying node_modules, client tests or build outputs into deployable source.
The release still admits exactly1 root wheel. Its nested3 plugin wheels must match
released module bytes, root candidate pin/version, distribution metadata,
dependencies, Python requirement and entrypoints. Original native helper bytes are
also matched. New cores cannot acquire legacy treatment by removing every plugin source and
nested wheel: the actual gateway compatibility marker requires the complete
bundle. Its strip-all negative/corrected-success case and9 original legacy/release
witnesses pass17 focused cases after review. Nested distributions remain inert; carrying SAP package bytes in a
restricted pruned profile does not qualify that profile's SAP source entrypoint.

Executed checks:

- Edge TypeScript build and13 decoder/delivery/outcome tests pass from the new path,
  retaining the original4 edge witnesses and shared fixture assertions.
- Web TypeScript/Vite build passes. Existing Rollup annotation/chunk-size warnings
  remain. Direct scoped GoalConversationRecovery has6 passing cases.
- The existing native backend contract witness passes through all6 domains and an
  unskipped moved JavaScript reader, using its generated native envelopes.
- Web boundary plus nested-bundle denial/correction checks pass28 cases. A later
  focused run verifies final stable native-ID/body-digest metadata and bundle guards.
- Qualification dependency witnesses pass4 cases in an isolated process, with an
  explicitly inert executable fingerprint and no CLI/model execution.
- Scoped release/web-boundary lint and `git diff --check` pass. New web boundaries
  pass strict typing; full Goal module retains exactly32 inherited errors and no
  new messages. Native dispatcher and browser-wrapper ASTs match the originals.

The npm test wrapper ignores trailing filters. The first scoped attempt was
stopped; the existing backend-wire witness initially timed out60s for that same
reason. With explicit review, only its command changed to direct Vitest execution;
all6-domain fixtures/assertions and its60s timeout remain. Default missing `codex`
fingerprinting and unrelated pytest-module collection also caused recorded
qualification-harness failures; the scoped inert/isolated retry passes without
changing their infrastructure or broadening arbitrary import closure.

The active old-path scan has zero matches outside the master-owned consolidation
manifest; its5 path mappings still require the master's full-body review and pin
update. Historical plans/reports/audits and semantic channel/source identities
(`web`, `spool/web`, WhatsApp schema names) remain preserved. Actual built-root-wheel
and installed-package acceptance is separate from the synthetic nested-wheel
mutation gates. No provider, live model, handset, SDK, production session or
performance qualification occurred. Changes remain uncommitted for the owning
agent's reviewed closeout; no push or PR was made.
