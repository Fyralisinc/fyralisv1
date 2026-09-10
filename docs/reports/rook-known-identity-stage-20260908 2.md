# Rook downstream demo stage

Prepared in `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-rook-demo-stage` on
`codex/rook-demo-known-identities`, based on local main `4eded825`.

- Original fixture preserved: 238 records from Slack, standups, Jira and Notion across July–August.
- Supplied identity inputs: 52 Objects, 916 exact spans; native authors mapped separately.
- Evaluation: 66 original questions, checkpoint schedule, expected answers kept outside runtime inputs.
- Verification: three focused tests pass, including all 238 appends and replays against PostgreSQL
  with automatic text resolution patched to raise. Restricted-source reads, revision routing and
  future-availability rejection pass. Original fixture integrity, public contracts and lint pass.
- Zero assimilation, model or embedding calls. Disposable test database removed by test cleanup.

The fixture and append/binding adapter are ready. Follow-up wiring is now complete in
`scripts/run_rook_demo.py`; see rook-downstream-driver-20260908.md. The existing company runner
cannot be used unchanged because it still resolves aliases. See `benchmarks/rook_known_identity_v1/README.md` for the exact handoff and proof limits.

The catalog/span set supplies explicit names and native page identities; it is not exhaustive
coreference gold. Thirty-two messages have no explicit catalog mention and retain their full source
context. Do not count automatic identity quality as tested or attribute every omitted pronoun to
assimilation. Evaluate source-grounded understanding and saved State independently from final answers.

Changes are confined to fixtures, two evaluation scripts, tests and records. No production runtime,
migration, provider, schema or global configuration changes; no identity code imported or old Object
cleanup performed. Updated journey, decision, TODO and plan. Existing engineering learnings needed
no new entry: source/availability separation and immutable replay receipts are established contracts.

Receipts: `artifacts/evaluation/rook-known-identity-stage/{receipt.json,preflight.json,tests.txt}`.
The initial replay-test failure is retained separately. Its expectation was wrong: replay returns the
original append route receipt; outbox and binding counts remain unchanged. No runtime repair needed.
