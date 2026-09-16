# GH-J4 disabled Go exact-definition service core

Date: 2026-09-16

## Outcome

The provider-free GH-J4 boundary passes locally. Fyralis now has an uncomposed service core for the
single Go exact-definition matrix qualified by GH-J3D. It does not launch `gopls`, read GitHub,
persist graph data, expose source bodies, call a model or affect Think.

## Implemented boundary

- Strict query and point-location contracts use normalized Repository-relative paths, positive
  one-based lines and zero-based UTF-16 code-unit columns. GH-J5 corrected the earlier UTF-8 label
  after the real pinned server confirmed the LSP default; no deployed consumer existed.
- The only positive authority is `language_server_exact_definition`; no reference, call,
  implementation or impact authority is inferred.
- The session identity binds the exact `gopls v0.16.2` binary/configuration and public
  `alpenlabs/gnark` commit to the complete tenant/source/installation-generation graph identity.
- Current source authority is checked before admission, after the bounded-concurrency wait, after a
  timeout restart and before disclosure.
- At most two calls enter the injected session concurrently. One timeout causes one restart and one
  retry. Changed cache identity, unqualified generation, access narrowing, missing result and
  ambiguous result remain explicit outcomes; only exactly one location is returned.

## Lifecycle accounting

- Added: one disabled code-index service module, fourteen provider-free contract/security tests,
  this report, plan section 41, DEC-293 and one reusable learning.
- Modified: the current GitHub plan and decision/TODO/learning/journey records.
- Superseded: fresh-process lookup is no longer the proposed local service shape; no active runtime
  path or stored contract is superseded.
- Retired or deleted: nothing.
- Preserved: all Graph/Evidence/Object/State/Think schemas and behavior, every connector, the
  qualified Level-1 graph, Python SCIP behavior, embeddings and historical qualification evidence.
- Deferred: the actual sandboxed `gopls` process/workspace adapter, cleanup lifecycle, private or
  deployed use, durable semantic edges, Rust navigation, references, calls, implementations,
  impact, model retrieval and Think.

## Proof scope

Focused tests cover positive output without source text, inactive/narrowed/wrong-tenant and wrong-
generation authority, revocation and generation change during work, exact cache identity, timeout
restart, changed cache after restart, ambiguous results, path traversal, wrong/unqualified
generations and a two-in-flight ceiling. This is component proof with an injected session, not a
live language-server or production qualification.
