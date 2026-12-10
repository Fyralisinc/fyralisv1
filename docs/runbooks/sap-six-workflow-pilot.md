# Synthetic SAP company: six workflow channel pilot

Generate the company snapshot and twelve reviewed CSV inputs with
`tests.support.sap_six_workflow_scenario.write_scenario(Path(...))`. The generator
reuses the independent six-case business corpus instead of duplicating its labels.
It produces Items, BusinessPartners, Orders and Invoices plus an export manifest.

| Routine | Initial scenario and later evidence |
| --- | --- |
| Collections | Cobalt owes NPR 235,000, 21 days late. A NPR 40,000 allocation reduces it to 195,000; a 15,000 reversal raises it to 210,000. Wrong bill/customer allocations do not settle it. |
| Orders | Sora requests 88 bags, credit allows 61, 58 arrive and 41 are accepted. Accepted deliveries reduce the 47-bag gap to 36 then 27; arrival alone does not prove acceptance. |
| Lost sales | Oriel's six-period average is 84 tonnes; review sales are 51. The 75% recovery floor is 63. Later 24 then 40 tonnes recover sales to 64, with contribution 1,712. |
| Dispatch | 173 bags leave; 173 arrive but only 165 are signed. Further signatures reduce the 8-bag gap to 5 then 0. |
| Electricity | Output 240→280 tonnes, power 4,800→6,160 kWh and tariff 8→9 produce 20→22 kWh/t. Spend rises 17,040, with 6,160 attributable to tariff at current use; unverified explanations remain attributed. |
| Daily stock | 420 opening + 80 production − 135 dispatch + 12 transfer gives 377 tonnes versus 363 counted. Posted transfers −10 and −4 reconcile the 14-tonne gap. |

The relative periods/cutoffs are fixture business windows, not a live SAP clock.
Bank postings, signed acceptances, transport receipts, movement/counts, meter bills,
production and operational credit/availability records are supplementary reviewed
inputs. They are not newly supported SAP API resources. Source ingestion and reviewed
CSV import have independent native custody; this lab does not implement an automatic
canonical-SAP-to-preset export or an ERP write-back path.

## Native and live model runs

Use an isolated PostgreSQL administration DSN and the candidate checkout as runtime.
Use the candidate plugin roots as well as the core source. Keep outputs private.

```
export PYTHONPATH=src:.:plugins/web/python/src:plugins/whatsapp/python/src:plugins/sap_b1/python/src
python scripts/run_sap_six_workflow_pilot.py native --output /private/new-native
python scripts/run_sap_six_workflow_pilot.py live --output /private/new-live \
  --proof /private/new-native/proof.json
```

Native mode verifies the exact fourteen witnesses: scenario controls, actual native
paginated SAP custody/normalization/grounding, six real HTTP web journeys and six
provider-free WhatsApp command journeys with real HTTP staff replies. The latter
use explicitly recorded transport fixtures, never physical-send claims. The entire
retained web witnesses preserve permissions, review, revised-evidence, report and
cold-recovery assertions.

Live mode requires those exact successful source-pinned native receipts and a logged-in
Codex CLI. It creates a fresh six-contact allowance for `gpt-6.1-sol`, medium effort,
120 seconds per contact, 45-minute run window. Only the six exact natural-language
intent requests are admitted, in order, with no model tools or additional retry.
The native reviewed preset executes deterministic calculations and staff follow-up;
this is live interpretation, not real SAP qualification or model-authored arithmetic.
Old run directories/ceilings are never reopened. A failure retains receipts and fails
the run. Database fixtures retire only their own exact OIDs with no active clients.

The qualified transport keeps macOS `/usr/bin/sandbox-exec`. The 10 December interactive
lab adds Linux `bwrap` network isolation, an exact metered-gateway relay and inherited
seccomp restrictions. Run its native kernel/relay checks before live inference;
no unconfined fallback is supported. See the
[interactive lab](interactive-sap-company-pilot.md) for the separate bounded session.

## Physical WhatsApp is a separate gate

Use the existing Baileys edge and configured shared Product Ask/WorkspaceActions owner.
Verify keyed account identity before acquiring its session lease. All CEO pilot sends
must target that authenticated account's own chat. Keep the phone and custody/config
files private. Staff questions stay on web; do not contact staff numbers.

Retain actual provider send IDs, raw/core custody, exact review publications and
confirmed delivery cutoff before CEO confirmation. Never substitute the recorded
edge fixture for a physical receipt. A provider `401 logged_out` invalidates the saved
session; fresh linking requires the phone. Do not bypass the gateway's revocation,
new-generation operator pairing, review or ambiguous-send recovery guards.
