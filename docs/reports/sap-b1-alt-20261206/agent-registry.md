# Agent registry

Master actual current session `01a244a2-8e9d-7962-970d-3d1e5d1c15cd` turn metadata verifies
`gpt-6.1-sol` / `high`, including the current request. Every spawned specialist/tester must use
explicit `gpt-6.1-sol` / `medium`, `fork_turns=none`, and verify actual turn metadata before code.
Four concurrent slots require progressive implementation and tester assignment.

| Identity | Actual model / effort | Responsibility | Historical worktree (retired) | Status / verification |
| --- | --- | --- | --- | --- |
| `/root` | gpt-6.1-sol / high | Architecture, integration and final acceptance | Main checkout | ACCEPTED initial core; final actual session verified |
| `/root/alt_contracts` | gpt-6.1-sol / medium | Specialist 1, A0 | `.sap-b1-alt-worktrees/contracts` | ACCEPTED A0 contribution; session `01a249cc-8bb4-79d3-bf8b-3ebab43acf29` verified |
| `/root/alt_database` | gpt-6.1-sol / medium | Specialist 2, DB | `.sap-b1-alt-worktrees/database` | OFFLINE reader integrated; session `01a249d1-99bc-7df0-ad61-9535ccde20d7` verified |
| `/root/alt_di` | gpt-6.1-sol / medium | Specialist 3, DI helper | `.sap-b1-alt-worktrees/di` | OFFLINE helper contribution accepted; session `01a249e5-f019-7063-8769-f120a85f1d92` verified |
| `/root/alt_native` | gpt-6.1-sol / medium | Specialist 4, native integration | `.sap-b1-alt-worktrees/native` | A0/A1/A2/A3 contributions accepted; session `01a249d1-0090-7d33-a146-970935bd07dc` verified |
| `/root/alt_mapping` | gpt-6.1-sol / medium | Specialist 5, mapping | `.sap-b1-alt-worktrees/mapping` | Read-only design completed; later profile/mapping implementation unexecuted; session `01a249f7-91f4-73c3-9167-1af48e4bc89d` verified |
| `/root/alt_runtime` | gpt-6.1-sol / medium | Specialist 6, runtime/package | `.sap-b1-alt-worktrees/runtime` | Read-only design completed; later runtime/packaging implementation unexecuted; session `01a24a03-df4a-7b91-ad00-440a72779609` verified |
| `/root/alt_qa_lead` | gpt-6.1-sol / medium | Independent QA strategy and acceptance | `.sap-b1-alt-worktrees/qa` | Final independent initial-core ACCEPTED; session `01a249cc-4b88-7781-b0b6-a69a9f81c581` verified |
| `/root/alt_qa_lead/tester1` | gpt-6.1-sol / medium | Tester 1, DB and engine | `.sap-b1-alt-worktrees/qa-db-reader`; historical qa-db branch preserved | A0 + 32 independent reader cases passed; session `01a249da-85f8-7c50-bd3d-e08f404b8a2a` verified |
| `/root/alt_qa_lead/tester2` | gpt-6.1-sol / medium | Tester 2, DI and security | `.sap-b1-alt-worktrees/qa-di` | Independent 43-case history + corrected startup/portability subsets reviewed; actual session `01a24a27-269b-7b83-aa95-ebd0611129f8` verified |
| `/root/alt_qa_lead/tester3` | gpt-6.1-sol / medium | Tester 3, native/mapping/release | `.sap-b1-alt-worktrees/qa-native` | Native36 + supplemental4 + retained SL4 passed; actual session `01a24a32-ef34-7131-963a-7ef04e9e13c5` independently verified |

No substitute model/effort or fake agent is permitted. Implementation agents do not accept their own
qualification on QA's behalf. Main records/exports are master-owned; shared native files have one
writer. No push, PR, destructive reset or historical SQL edit is authorized.

Final audit re-read all recorded turn contexts for every one of the ten non-root agents: exact
`gpt-6.1-sol` / `medium`; latest master context remains exact `gpt-6.1-sol` / `high`.
Private receipt `final-model-verification.json` records individual context counts and session IDs.
All 11 clean worktrees (including historical Tester1 worktree) were retired after source/report
integration; all donor branches/heads and immutable proofs are preserved. Mapping/runtime agents
contributed read-only findings; no unexecuted implementation or qualification is attributed to them.

## Resumed remaining engineering — 2026-12-06

New isolated worktrees are under `.sap-b1-ext-worktrees/`; historical initial-core entries above remain historical. Root independently re-read actual session turn contexts for contracts, database, DI, mapping and native: all exact `gpt-6.1-sol` / `medium`; root remains exact `gpt-6.1-sol` / `high`.

| Agent | New tree | Current responsibility/status |
| --- | --- | --- |
| root | main | Architecture/review/shared records/public facades; active |
| alt_contracts | contracts | V2 declarations/budgets reviewed and integrated; focused59 pass |
| alt_database | database | Optional HANA V1 factory reviewed/integrated; mocked14 pass; V2 pending |
| alt_di | di | Shared production COM rowset reviewed/integrated, seven console cases pass; activation/session/IPC active |
| alt_mapping | mapping | Shared real-schema manifest, strict four-resource mapping/semantic/loss work active |
| alt_native | native | V2 codec/authority/native dispatch active, one writer for shared consumers |
| alt_runtime | not yet resumed | Explicit method/readiness/installed packaging next |
| alt_qa_lead and three testers | qa reserved | Independent acceptance planned; not yet executed for resumed scope |

The SAP HANA client license/import gate is retained separately: no actual SAP client import or redistribution occurred. New proof outputs live outside Git in `.sap-b1-ext-runtime-20261206`.
