# Interactive synthetic SAP company

This is a local lab using invented company data, the real web UI, the live qualified
model transport and the native WhatsApp plugin. SAP transport and identity/State
seeding use explicit fixtures. Workflows consume twelve reviewed CSV exports and
supplementary bank, carrier, acceptance, utility and physical-count inputs. This
does not implement automatic canonical-SAP-to-preset export or ERP write-back.

Open the CEO UI at `http://127.0.0.1:8780/`. The existing browser session establishes
the operator identity and CSRF/session-context protection. Profiles use distinct
loopback origins and native per-port cookie names. The page serves the existing
production frontend; no new UI approval mechanism is introduced.

Try “What is Cobalt's outstanding balance?” The initial source records 235,000 NPR
outstanding; bank settlement needs the separate Finance evidence. Open source
citations and the workflow views to inspect the basis, current case and saved Work.

| Procedure | Example CEO request | Synthetic staff web ports |
| --- | --- | --- |
| Collections | Follow up overdue invoices and payment promises. | Sales 8787 |
| Unfulfilled orders | Track dealer requests we have not supplied in full. | Sales 8787, Finance 8784 |
| Lost sales | Follow up outlets whose sales have fallen. | Sales 8787, Commercial 8781 |
| Dispatch | Check truckloads missing full receiver acceptance. | Dispatch 8782, Receiving 8786 |
| Management investigation | Investigate electricity cost and power per tonne. | Finance 8784, Production 8785, Engineering 8783 |
| Daily stock reconciliation | Reconcile the yard ledger and physical finished-stock count. | Stores 8788 |

Review a proposed workflow before confirming it. Repeated confirmation addresses
the same native subscription. Existing open cases reuse their current Work rather
than creating duplicate staff effects. Questions appear in the addressed employee's
signed **web** inbox. Use that employee's port to reply; another employee cannot
answer for them. CEO and staff are invented local roles, not real employee accounts.

Historical fixture promises use a 7 December frozen clock. With the actual clock,
submit a signed correction and review future dates inside the subscription window.
Do not schedule historical fixture dates or change the application's date guard.
Keep a payment promise distinct from verified bank receipts and reconciliation.

WhatsApp uses the same CEO Ask application and WorkspaceActions. Link only the
requested CEO's own account through the controlled native pairing flow, then send
the same questions/requests to that account's self-chat. Plain text is supported;
`@ask-fyralis` remains accepted. Follow the actual delivered review instructions.
Physical response receipt and delivery cutoff precede confirmation. Staff remain
on web; no external employee numbers are contacted. A401 logout requires a fresh
phone-approved successor; queued or fixture replies do not prove physical delivery.

The lab launcher is `scripts/serve_sap_company_pilot.py --settings /private/settings.json`.
Its settings contain the owned database/expected OID, production frontend root,
port, private WhatsApp environment path, approved sandbox proof, synthetic source
compartments, finite worker lifetime and durable model-call ceiling. These files,
phone, keys, QR material and model receipts stay outside Git. Migrations 032 and 033
must be applied through the normal migration bundle before starting the updated server.

The current worker/model window is at most 3600 seconds. Resume the same private
ledger after an interruption; preserve all previous charges and unknown holds.
Do not reset/increase the ceiling to continue testing. A restart recovers native
source markers, reviews, questions and Work. Keep the owned database while the user
is actively testing; retire only completed disposable test databases with exact
OID/client checks. This launcher is explicitly qualification-only and is not a
production deployment profile.


Starting an identical reviewed workflow from the other channel acknowledges the
existing installation. The confirmation response's subscription ID can differ from
its new review token. A paused monitor remains paused; use its explicit monitor
control rather than starting a second copy. In this lab, six paused copies and five
cancelled Work retain the initial duplicate-activation fault. The six originals are
active and complete; attempting to resume an identical duplicate is rejected.
Phone confirmations apply to the latest actually delivered review, so request and
confirm each workflow separately. Reusing an already completed case does not rerun
its staff effects. Its business exception stays open until source evidence resolves it.
