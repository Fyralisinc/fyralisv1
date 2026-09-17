# GitHub GH-J14 local pull-code runtime report

GH-J14-local assembles the GH-J11 custody replay, GH-J9 composition receipt, GH-J13 admission and
GH-J12 exact-generation retrieval behind one disabled application service. Disabled composition
opens no artifact, current-authority reader or code reader.

Enabled local startup validates only static local prerequisites: absolute distinct roots, private
ownership/modes, canonical composition bytes, sealed custody replay and an existing exact admission
decision. It does not contact GitHub or read code. Content-free health distinguishes disabled,
admitted, revoked and unavailable states without exposing paths, IDs, digests, commits, content,
access compartments or credentials. Queries retain every existing admission, authority, principal
and exact-generation check.

Lifecycle accounting:

- Added: one disabled local runtime configuration, content-free health contract, composition
  function, application service, six provider-free tests and this report.
- Modified: GitHub plan, decision, TODO and journey records.
- Superseded: manual assembly of GH-J13 as the proposed local application entry point. GH-J11–J13
  remain lower-level implementation and test boundaries.
- Retired or deleted: nothing; no schema, migration, deployed role or historical evidence changed.
- Preserved: all acquisition, custody, Evidence, graph, access, model, Think and release behavior.
- Deferred: production custody/authorization, authenticated/deployed routing, release qualification,
  model/Think use and broader work-to-code semantics remain TODO-20260916-087.

This service is absent from the deployed composition root and is not a production health or
authorization claim.

The 274-test relevant GitHub connector/application and code-index suite has 246 passes and 28
explicit PostgreSQL skips because no test database is configured; the skipped cases are not claimed
green. Changed-file Ruff lint/format, strict mypy over 218 source files, architecture, public-
contract and release-input checks pass. The known repository-wide formatting baseline remains
explicitly non-green.
