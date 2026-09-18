# CocoIndex company-trial profile selection

Date: 2026-09-18

## Outcome

CX-4 moves the existing disabled, explicit GitHub company-trial composition from the owned
Python/Rust/Go chunk profile to the exact CocoIndex profile qualified in CX-0 through CX-3. This is
the first application selection of the new profile. It does not change a deployed service, contact
GitHub, invoke a model, enable Think or claim production readiness.

`load_qualification_bundle` now derives every default-branch generation with the exact CocoIndex
file-selection, grammar-capability and chunk-policy digests. The same identity flows unchanged into
single-Repository composition, multi-Repository composition and PR base/head overlay composition.
All existing repository, installation, commit, access and Evidence authority checks remain in place.

## Capability reporting

Repository composition receipts now include:

- `code_extraction_profile`, which is `cocoindex_core_v1` for the newly selected path; and
- `code_syntax_diagnostics_available`, which is `false` because CocoIndex's selected splitter does
  not expose syntax-error diagnostics.

The existing `code_tree_sitter_complete` field is retained for historical compatibility and still
tracks failed versus published files. It must not be interpreted as a syntax-clean claim when the
diagnostics field is false. Historical V1 receipts omit the new fields and strictly parse with the
owned-profile/diagnostics-available defaults.

Composition now also verifies that the build receipt's extraction profile matches the exact
generation identity before emitting a combined receipt. This prevents a mocked, stale or substituted
owned-profile result from being represented as the selected CocoIndex generation, and applies to
both single- and multi-Repository paths.

## Compatibility and lifecycle

The profile switch changes generation IDs because extraction policy is part of generation identity.
Old local company-trial composition receipts and PR overlays remain historical evidence, but they
cannot be resumed as the new graph. Operators must use a fresh migrated disposable database and
output directory, build each exact default generation, and then rebuild any still-authorized PR
overlay against that base. There is no production data migration because this path remains an
explicit local/company-trial command and was never deployed.

The owned profile and direct Python/Rust/Go grammar dependencies remain in the codebase during this
boundary. CX-5 owns cleanup only after the switched application and overlay suites pass. Retained
Python/Rust/Go symbol enrichment remains part of the CocoIndex profile and is not a cleanup target.

## Validation boundary

Provider-free tests exercise strict profile selection, single- and multi-Repository composition,
exact generation/profile correlation, broad-language graph building, PR-overlay construction,
access-controlled retrieval, Think preflight and zero-egress scripted Think. No provider, customer
data or model was accessed. Production packaging, resource sizing, recovery and activation remain
open.
