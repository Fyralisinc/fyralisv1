# Human-operated capability pilot runbook

This host serves an existing, migrated company. Initial source onboarding, canonical People,
resource Objects and autonomous capability discovery use existing Fyralis intake/Learning.
A request needs an evidenced capability before it can be created. This is not automatic paper
OCR, voice transcription, a stock accounting system, physical measurement or an actuator.

## Configuration and authority

Use `scripts/serve_capability_pilot.py`. It mounts multiple named operators under one origin,
using existing opaque sessions and CSRF protection. Use a separate browser hostname/profile
from other local Fyralis previews: localhost cookies are shared across ports. The host binds
loopback only. `--origin https://alpen.fyralis.xyz` selects an explicit HTTPS browser origin and
Secure cookies behind a local reverse proxy; the default remains local HTTP. Account lifecycle,
actual TLS deployment and operational qualification remain separate work; see the
[hosted pilot handoff](../runbooks/alpen-hosted-pilot-20261102.md).
Pass `--hostname localhost` to use that origin while another preview uses `127.0.0.1`.

Create a private JSON configuration using actual existing IDs; keep secrets in separate files:

```json
{
  "database": "existing_company_database",
  "company": "Company name",
  "provider_object_id": "existing_company_object",
  "learning_principal": {
    "tenant_id": "existing_tenant",
    "principal_id": "original_company_learning_principal",
    "policy_version": 1
  },
  "operators": [
    {
      "principal": {
        "tenant_id": "existing_tenant",
        "principal_id": "named_operator_principal",
        "policy_version": 1
      },
      "actor_object_id": "existing_person_object",
      "roles": ["plan"],
      "resource_object_ids": ["existing_loading_bay_object"],
      "secret_file": "/private/path/operator-secret"
    }
  ]
}
```

Configure requester (`request`), planner (`plan`), executor (`execute`) and acceptor (`accept`)
explicitly. A person may hold several explicitly authorized roles. No client can assign them.
Only granted resources are bookable. The trusted Learning principal must be the original
principal under which the company's capabilities and supporting State were published.
Each participant still needs current access to the complete original input, including uncited
records. A named person can answer a question without gaining a planning role.

Before launch: apply the repository migration bundle to the intended database, verify actual
source access and IDs, build `web/`, and set a fresh positive physical-call allowance. The host
checks the migration manifest and canonical Person kinds, and refuses reused allowance folders.

```sh
PYTHONPATH=src:. python3 scripts/serve_capability_pilot.py \
  --config /private/path/pilot.json \
  --static-root web/dist \
  --receipts /private/path/fresh-pilot-receipts \
  --max-calls 12 --model gpt-6.1-sol --reasoning-effort high --port 5176
```

Twelve is an example limit, not an estimate or recommendation for a pilot population. Count
native intake and its bounded correction launches as physical calls as well as Learning.
GET reads and human control commands do not invoke a model. Assess/answer/learn are explicit.
No scheduler, implicit restart allowance or resumption of unfinished native batches is added.

## Operator sequence and correction

1. Open Requests and create exact outcome, quantity/unit, specification, destination, timezone
   deadline and acceptance criteria. Leave an unknown deadline blank for assessment; a human
   must confirm it through an explicit revision and reassessment before commitment.
   Revise uncommitted terms explicitly if they were wrong.
2. Planner assesses. Read the missing conditions and why the named recipient was selected.
   That person signs in and answers. Alternatively attach an attributed paper/voice/human note,
   select its original source in Learn and reassess, and process it through native intake.
3. Planner confirms actual inventory allocation and scheduling, selecting original evidence and
   an explicitly granted resource window. Automatic checks cover declared exclusive windows,
   not stock sufficiency, undeclared resources or cross-company bookings.
4. Executor records work started. Changed assessed State/capability blocks starting: reassess
   and explicitly reconfirm. A model cannot commit, start machinery or accept delivery.
5. Executor reports cumulative actual quantity, exact unit, observed time and source reference.
   A mistaken report is corrected by naming the exact latest report. History remains intact.
6. Acceptor confirms the exact completion report, quantity, promised deadline, destination,
   specification and every criterion. Short/late reports remain recordable but cannot become
   fulfilled. Reject for rework or record failure/cancellation with a reason.
7. Planner selects an original report/acceptance/note and runs Learn and reassess. Native intake
   updates State before Learning updates bounded capability understanding. Accepted delivery
   remains an attributed human acceptance; one episode establishes no general reliability rate.
8. Open original evidence and history. After an uncertain network response, retry the saved
   exact command. A definitive conflict permits an explicitly corrected new command; reload
   current records first. Signing out clears sensitive pending operational payloads.

## Pilot evidence and exit gate

Record actual request population, named authorized people, source corrections, time to decision,
commitment changes, actual delivery and acceptance disputes. Preserve failure/run receipts.
The first real company pilot remains pending until these events happen. Authored qualification
runs and archived Alpen evidence cannot substitute for a real company fulfillment trial.
