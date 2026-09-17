# Entity-resolution scenario quality v2

This frozen, provider-free corpus starts every run from an empty Object Registry and supplies the
unchanged Fyralis `EvidenceCandidate` contract. Its seven company scenarios spread coherent work
across Slack, Jira, GitHub, documents and restricted sources while keeping activity correlation
separate from identity authority.

The oracle is never included in `events.jsonl`; runtime adapters receive only sources, Evidence and
Principals. A Slack account and a GitHub account belonging to the same human remain separate oracle
identities unless Evidence supplies an authoritative bridge. This makes conservative separation a
correct safety outcome instead of rewarding an unsupported cross-provider merge.

Coverage includes launch coordination, incident response, homonyms, account/repository migration,
plain-name provisional reuse, no-mention and malformed-native inputs, source-ID/type contradiction,
restricted Evidence, replay/order/batch/restart/concurrency invariance, and exact rollback mode.

Version 2 retains the v1 events and adds the accepted expectation that repeated, single-kind
generic project names share a contained provisional identity. Multi-kind mentions remain ambiguous.

Run the scorer control with:

```text
uv run python scripts/run_entity_resolution_scenario_quality.py --control gold --require-pass
```

PostgreSQL runtime qualification is exercised by
`tests/entity_resolution/test_scenario_quality_postgres.py` and uses all three activation modes.
