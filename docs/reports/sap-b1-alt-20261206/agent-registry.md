# Agent registry

Master actual current session `01a244a2-8e9d-7962-970d-3d1e5d1c15cd` turn metadata verifies
`gpt-6.1-sol` / `high`, including the current request. Every spawned specialist/tester must use
explicit `gpt-6.1-sol` / `medium`, `fork_turns=none`, and verify actual turn metadata before code.
Four concurrent slots require progressive implementation and tester assignment.

| Identity | Actual model / effort | Responsibility | Worktree | Status / verification |
| --- | --- | --- | --- | --- |
| `/root` | gpt-6.1-sol / high | Architecture, integration and final acceptance | Main checkout | IN PROGRESS; actual current session verified |
| `/root/alt_contracts` | gpt-6.1-sol / medium | Specialist 1, A0 | `.sap-b1-alt-worktrees/contracts` outside repo | IN PROGRESS; session `01a249cc-8bb4-79d3-bf8b-3ebab43acf29` verified |
| Not spawned | Required gpt-6.1-sol / medium | Specialist 2, DB | To assign | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Specialist 3, DI helper | To assign | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Specialist 4, native integration | To assign | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Specialist 5, mapping | To assign | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Specialist 6, runtime/package | To assign | NOT STARTED |
| `/root/alt_qa_lead` | gpt-6.1-sol / medium | Independent QA strategy and acceptance | `.sap-b1-alt-worktrees/qa` outside repo | IN PROGRESS; session `01a249cc-4b88-7781-b0b6-a69a9f81c581`, turn `01a249cc-4b91-7841-ad59-0a7e838a1659` verified; strategy agreed |
| Not spawned | Required gpt-6.1-sol / medium | Tester 1, DB and engine | QA-owned isolated path | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Tester 2, DI and security | QA-owned isolated path | NOT STARTED |
| Not spawned | Required gpt-6.1-sol / medium | Tester 3, native/mapping/release | QA-owned isolated path | NOT STARTED |

No substitute model/effort or fake agent is permitted. Implementation agents do not accept their own
qualification on QA's behalf. Main records/exports are master-owned; shared native files have one
writer. No push, PR, destructive reset or historical SQL edit is authorized.
