# Architecture decisions

2026-12-06: master-approved A0 core shape, before implementation.

1. Keep existing Service Layer V1 config, authority digest, codec and snapshots unchanged. Add closed
   discriminated method bindings and versioned DB/DI typed extraction bytes. Explicit new ingress/
   producer/decoder registration reuses native raw V3/custody/canonical owners.
2. Alternate installation authority hashes exclude only `resource`, matching existing multi-resource
   installation ownership. Exact resource is still bound in extraction bytes, native grants/leases
   and handoff. Shared query/projection/control/visibility versions remain part of the authority hash.
3. Initial approved OFFLINE projection: Items `ItemCode`, nullable `ItemName`, `Valid`, nullable
   `UpdateDate`, nullable `UpdateTime`, nullable exact-decimal `AvgPrice`. Required native tags and
   strict bounded serialization preserve selected values. This is a declared fabricated contract,
   not qualified actual SQL/SDK mapping or permission to truncate richer Service Layer records.
4. Reuse one durable native SAP provider slot per cursor. DB/DI operation budgets differ from the
   old three-contact Service Layer budget. DB proposal: connect/identity/schema/query/cleanup each
   at most once, 2s/contact, 12s total. DI proposal: connect/identity/enumerate/cleanup once and at most
   eight object reads, 2s/contact, 28s total including bounded termination. Serialization/iteration/
   COM-release operations must be separately bounded/traced, never hidden as free SDK work.
5. Raw V3 owns tenant/source/generation; the extraction envelope binds exact config/company/resource/
   extract/query/mapping and native typed keys. Every native pre-I/O/handoff fence remains required.
6. No migration requirement demonstrated. Existing provider-slot constraint is protocol-independent;
   its old three-contact statement is adapter policy. Any actual SQL constraint failure is a review
   event requiring explicit approval of a forward migration, never editing historical SQL.

Remaining per-reader interfaces, optional drivers, helper build/runtime packaging and new native
dispatch changes require master review before dependent work. No broad plugin framework, persistent
coverage projection, scheduler or outbound-agent topology is selected.
