# Current implementation context

Updated 2026-09-16 after the authorized main-branch cleanup. Baseline: `632e581c`.
All items in the [56-item checklist](../plans/cleanup-checklist-20260916.md) are addressed.
The isolated current gate passes all 1,890 tests; source is net 7,168 lines smaller including new
files and frontend formatting. Changes are local and uncommitted. This is provider-free proof.

## Architecture and selected flow

Source adapters normalize immutable Evidence. Identity establishes governed Objects. Assimilation
uses authorized Retrieval/Search to revise independent Object State questions. Scientific Learning
uses observed State history and original Evidence; answered questions pass final citation/access
checks. State is derived orientation, never independent source authority.

`app/compose.py` owns runtime wiring. `providers` owns transport and budgeting; `semantic_loop` owns
review/admission/writing. Evaluation and CompanyYear tooling are outside the installed package.
The legacy incremental Learning engine and its provider call are retired. No historical adapter
imports, alternate migration-order support, or private legacy transition forwarding is maintained.

Current source snapshots use reviewed/provider grounding and readiness gates. Shared automatic
identity/State conversation is implemented but real-account adoption still requires its own proof.
The background worker remains independent at five completed batches. The supported command explicitly selects standalone frontier/seed Learning; continuous native
Learning remains experimental pending its separate activation proof. `scripts/run_current.py`
inspects the resolved selection and executes shared assimilation or independent Learning.

## Current boundaries

- User requires every original cleanup item and fewer total Python lines including new tooling.
- Historical receipt/SQL bytes remain evidence. Existing databases are untouched by this cleanup.
- Current invocation accounting measures transport bytes and reported tokens; allowances apply
  before each physical call. An in-flight call may exceed the remainder.
- Optional vector discovery is an exact streamed scan capped at 4,096 authorized historical
  candidates; oversized requests fail before embeddings. No approximate index is claimed.
- Composition validates provider-aware semantic/workflow leases; expired-owner fences remain.
- Scoped failed Learning inspection/resume preserves prior failures and refuses indeterminate work.
- The complete current gate passes from an isolated checkout without ignored artifacts or old Git history.
- State review regrouping remains explicitly deferred. Prompt/semantic-policy experiments must be
  separated from mechanical cleanup and qualified against preserved controls.
- Current tests require PostgreSQL; retained evaluation fixtures are a separate optional gate.

## Navigation

Read the relevant plan before edits, then consult only the dated records needed for that change:
[decisions](decisions.md), [deferrals](todo.md), [engineering lessons](learnings.md), and
[implementation history](journey.md). Completed work: [cleanup lifecycle](../plans/fyralis-v1-core-cleanup-20260916.md).
The full history remains searchable and unchanged outside appended/current-position updates.
