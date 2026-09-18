# GitHub bounded live PR custody qualification — 2026-09-18

## Result

GH-K22 passes its narrow live component gate for the previously authorized private
`Fyralisinc/fyralisv1` Repository. The wrapper acquired and sealed open PR #2 through GitHub App
installation `162190117` and Repository ID `1353755231`. It observed 50 changed files, provider
update time `2026-09-17T09:46:45Z`, base commit
`74d2d40db00f629326640aaadce367b2cf0038fa` and same-Repository head commit
`b0e6dda1b0af554fa57dbae76af2f21406047c77`.

The final protected local artifact is
`/home/sarthak/fyralis-github-live/pull-overlay-pr2-20260918-v2`. Strict replay reproduced its typed
custody receipt, and independent SHA-256 checks matched both authority and custody artifacts to the
content-free qualification receipt. The earlier
`/home/sarthak/fyralis-github-live/pull-overlay-pr2-20260918` directory is a superseded preliminary
artifact and remains preserved rather than rewritten or deleted.

## Proven behavior

- An explicit live-read acknowledgement and private App key are required before token minting.
- Token authority remains selected to the exact authorized Repository.
- Closed PRs, fork heads, identical base/head commits and empty changes fail before a success
  receipt.
- Raw pull and changed-file responses are sealed in private custody; the published receipt contains
  only authority, provenance, counts, digests and rate-limit observations.
- Custody replay is deterministic under the exact acquisition authority.
- The success receipt explicitly records `database_write=false`, `github_write=false`,
  `model_egress=false`, `think_activation=false` and `production_qualified=false`.

## Validation

Sanitized tests cover the successful exact open same-Repository path, private artifact permissions,
closed-PR rejection, fork-head rejection, missing acknowledgement and unsafe key permissions. The
383-test GitHub/code-index/provider/architecture selection passed (with its expected skips), as did
repository-wide Ruff semantic checks, focused strict mypy, the contract snapshot inside that
selection and changed-file formatting. The repository-wide formatting check remains explicitly
non-green on the inherited 75-file baseline; neither new code file is among those failures.
`make lint` could not run because `uv` is absent, so its available constituent checks were run
directly from `.venv`.

## Claim boundary and next gate

This proves only bounded provider acquisition and deterministic custody for the observed PR. It
does not create base/head checkouts, import canonical Evidence, compose or register an overlay,
execute a model, adjudicate quality, write to GitHub, qualify production transport or activate
Think. The next local boundary must prepare clean exact checkouts and a canonical default
composition at the captured base before GH-K21 can consume this custody. Any paired live Think run
still requires explicit content-egress and physical-call authorization.
