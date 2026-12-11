# Shaurya's first live Collections pilot

Start with one partially paid invoice, one Finance operator, its Sales owner and a CEO reviewer. Staff use the web app. Finance provides the independent balance and decides whether the result agrees with its books. IT runs the commands below and works with the release owner to admit staff to the private site.

## What to put in the private pilot ticket

| Owner | Input |
| --- | --- |
| Finance | Approved aged-invoice and posted bank-allocation exports covering the same dealer and reporting cutoff. Identify one overdue invoice with positive net NPR posted and a positive balance still due. Include the balance Finance independently calculated at that cutoff and whether the aged amount already reflects those allocations. |
| Finance | The reporting timezone, expected export delivery time, person to contact when either source is late, and the person who can correct and republish it. Confirm whether a balance **over NPR 100,000** on an invoice **at least 15 days late** should open a follow-up. |
| Pilot sponsor | The actual Finance, Sales and CEO identities, the dealer or organizational scope, who can import each export and which originals the CEO may open. A separate importer can hold the upload permission. |
| Shaurya IT | The approved private HTTPS origin, tenant and release identifiers, database and artifact storage references, credential-manager references, backup owner, alert destination and a contact for access withdrawal. |

Keep customer files, independent balances and credentials in Shaurya's approved location. The ticket can point to them. An anonymized pair with stable, matching account, invoice and posting IDs is sufficient for the first mapping review.

## Reconcile the export pair

The built-in Collections rule matches `account` and `bill`. Its aged input uses `overdue_rupees` and `days_late`. The allocation input uses `posting`, `allocated_rupees` and `currency`. It subtracts matched NPR allocations from the aged amount. If the ERP aging report already includes a payment, feeding the same payment a second time understates the outstanding balance. Obtain compatible gross amounts and allocations from Finance before activating this rule. Review any mapping from ERP column names, units and invoice identifiers and retain the original files. [Reviewed calculation](../../src/fyralis/app/jagadamba_staff_presets.py)

Finance supplies a private control file. For example, this **fictional** control represents a partially paid invoice at the Kathmandu business cutoff. All three timestamps identify the same instant. The two CSVs do not carry authoritative cutoff timestamps themselves.

```json
{
  "aged_cutoff": "2026-12-03T17:00:00+05:45",
  "allocations_cutoff": "2026-12-03T17:00:00+05:45",
  "balance_cutoff": "2026-12-03T17:00:00+05:45",
  "aged_amount_basis": "gross",
  "account": "Example dealer",
  "bill": "INV-101",
  "expected_balance": "200000"
}
```

From the operator-tools checkout with the locked Python dependencies installed, compare the exact bytes intended for upload with Finance's independent balance. Use approved local file paths and a new private receipt path for this cutoff. The command checks one invoice. Finance remains responsible for the scope and completeness of the extracts.

```sh
uv run --offline --frozen python -m scripts.check_shaurya_collections_exports \
  --aged "$AGED_CSV" --allocations "$ALLOCATIONS_CSV" --control "$FINANCE_CONTROL" \
  > "$FINANCE_RECEIPT"
```

An exit code of zero gives IT a receipt binding both files to the stated cutoff. A failed check calls for a corrected export, mapping or control, followed by a fresh comparison. Avoid changing the expected balance merely to make the check pass.


## Prepare Collections originals from SAP B1

For a direct SAP pilot, approve a source installation scoped to `Invoices` and
`IncomingPayments`. Keep both live resource aliases on the same installation
and declare one stable extract window and Finance cutoff for the pair. Service
Layer reads the payment's invoice applications. The SQL Server, HANA and DI API
readers use the opt-in `sap-b1-real-schema-collections-v1` profile with
`sap-b1-collections-core-v1` projection and `sap-b1-collections-select-v1`
query or enumeration version.

Use `SapB1SyncRunnerV1.run_cycle()` to complete the authorized captures. Bind one
`SapB1CoverageControlV1` to each retained live cycle, including its exact start
cursor, expected member digests, cutoff and stable extract reference. Invoke
`SapB1SyncRunnerV1.project_collections(controls, finance)` with an independent
`SapB1CollectionsControl` identifying the company, customer code, internal
invoice entry and expected NPR balance. This step reads the verified retained
copies. A verified projection returns the aged invoice and allocation CSVs for
the existing reviewed import. An unverified result supplies a reason and no CSVs.

Use the same amount basis as the Finance control. The age uses the Kathmandu
calendar date at the cutoff. Supply retained extracts taken for the stated
cutoff, including the payment state at that time. SAP posting dates have day
precision, so a current extract cannot reconstruct an arbitrary historical or
intraday cutoff from posting dates alone. Off-invoice reconciliations, credits
or other adjustments that make the applied payments disagree with paid-to-date
require Finance review. The current first-pilot workspace still expects an
overdue invoice with a positive partial allocation and a positive open balance.


### Read the related SAP workflows

Approve resources in scoped installations using the existing resource grants.
For database or DI API extraction, use profile `sap-b1-real-schema-workflows-v1`,
projection `sap-b1-workflows-core-v1`, and query or enumeration version
`sap-b1-workflows-select-v1`. This projection contains document headers and a
bounded page of their child rows. The DI API helper reads SAP Recordsets for
this profile. Historical Collections and core profiles retain their original
projections and wire formats.

| Workflow | Reads |
| --- | --- |
| Dispatch | `DeliveryNotes`, plus base-document references and gross profit on supported order and invoice lines |
| Collections exceptions | `CreditNotes` and `InternalReconciliations` with their application rows |
| Production and stock | `ProductionOrders`, `InventoryGenEntries`, `StockTransfers`, `Warehouses`, and the warehouse balances under `Items` |
| Stock checks | `InventoryCountings` and `InventoryPostings` |
| Purchasing and stores | `PurchaseOrders`, `PurchaseDeliveryNotes`, `PurchaseInvoices`, and `InventoryGenExits` |

SAP's standard Service Layer exposes a keyed lookup for internal
reconciliations. Use direct database or DI API collection reads for that
resource. Warehouse balances use `Items.ItemWarehouseInfoCollection` in
Service Layer and the `OITW` rows under their item in the native profile.
These reads provide individual SAP records as evidence. Collections still
requires a matching Finance control and stops when credits or other
adjustments make the balance disagree. Qualify dialects, the Windows SDK,
cross-transport cutover, and the emulator's reporting-schema differences
before using the expanded profile at Shaurya.

## Install and qualify the private host

1. Select the exact reviewed Jagadamba release built with Work support. Keep its release manifest with the compiled web assets, migrations and wheel. The rehearsed application baseline is `d204c92`. The dedicated pilot check passed there. For full release, the repository owner needs to reconcile the stale verification records and get `Current system` passing on the actual launch revision. [Pilot CI](https://github.com/Fyralisinc/fyralisv1/actions/runs/47306500824) · [Full CI](https://github.com/Fyralisinc/fyralisv1/actions/runs/47306500857)
2. Configure the approved HTTPS origin with individual sign-in. Enable `shaurya_workspace` for the tenant, `shaurya_morning_brief` for the CEO and `shaurya_follow_up_issuer` for Finance. Configure the internal web staff channel and the actual Sales recipient. Match the authorized importer and Finance workspaces to the same reviewed source locations. Assign source-read access to the CEO only for approved originals. [Signed roster settings](jagadamba-synthetic-staging.md#use-the-shaurya-workspace-with-signed-web-staff)
3. Use the reviewed team Work launcher for Collections. It verifies the release, exact roster and Work configurations, a matching native Work proof and an explicitly authorized finite allowance. The general read-only preview supports sign-in but cannot accept this handoff. The local auto-sign-in demo is for fictional accounts. [Team launcher](../../scripts/serve_company_work_team.py) · [Proof contract](../../scripts/work_system_gate.py)
4. Before adding customer data, check the actual private address from a staff device. An anonymous browser should prompt for sign-in. Sign in individually, confirm the identity after reload, revoke a test source grant and verify that the original and dependent balance disappear. Restore the database **and** artifact files to a separate target. Check the same handoff and permissions after restore, and record how to return to the prior release with compatible data.

For an installation with reviewed Work authority, start the service from the qualified release directory. Use the exact `plugins/web/client/dist` built for that release. Set PostgreSQL socket and role through protected service configuration. The `--database` argument takes the database name. Put the HTTPS gateway in front of the launcher's loopback listener. Configure the allowance and run identifier from that site's authorization and matching proof.

```sh
python -m scripts.serve_company_work_team \
  --database "$DATABASE_NAME" --tenant "$TENANT_ID" --company "$COMPANY_LABEL" \
  --origin "$APP_ORIGIN" --operators-config "$OPERATOR_ROSTER" \
  --static-root "$RELEASE_ROOT/plugins/web/client/dist" --release-manifest "$RELEASE_ROOT/release.json" \
  --model "$APPROVED_MODEL" --authorize-work --max-calls "$APPROVED_MAX_CALLS" \
  --proof "$WORK_PROOF" --proof-run-id "$WORK_PROOF_RUN_ID" --receipts "$WORK_RECEIPTS"
```

For an approved polling window, the launcher also accepts `--worker-seconds` from 1 to 3600. Decide who supervises the worker between cutoffs. The finite worker window and a successful interactive sign-in each prove a different part of site operation.

For the automatic Collections loop, add `--collections-learning-operator` with the reviewed Finance principal ID, `--collections-human-proof` with the release's matching Human Inquiry receipt, and a finite `--worker-seconds` window. Finance's Work profile owns the Collections preset and declares the approved CEO in both `workflow_workspace_readers` and `workflow_evidence_readers`. The CEO signs in separately and keeps independent grants to the reviewed originals. The launcher starts Collections Work, Assimilation, Learning and signed reply processing under the reviewed Finance owner. Model contacts remain subject to the installed proof and original allowance. [Finite worker](../../scripts/company_work_preview.py)

The installed read-only launcher was rehearsed with individual logins, role-specific access to an original and restart. The three-person handoff was exercised separately on the signed Work product with synthetic records. The installed Work launcher still needs a successful first start and handoff with the intended site's reviewed configuration. Missing or failed Work proof stops it before provider contact.

## Alert on a missed or incomplete import

IT schedules this command after the agreed export deadline and routes a nonzero exit to the named import owner through its monitoring system. Supply `EXPECTED_CUTOFF` from the business calendar independently of the most recent receipt. Restrict write access to the receipt directory to the people or process that run the approved Finance comparison. The signed setup read requires an identity already approved to inspect both sources. Keep its credential in a private file.

```sh
uv run --offline --frozen python -m scripts.check_shaurya_collections_import \
  --origin "$APP_ORIGIN" --credential-file "$MONITOR_BEARER_FILE" \
  --tenant "$TENANT_ID" --release-id "$RELEASE_ID" \
  --expected-cutoff "$EXPECTED_CUTOFF" --finance-receipt "$FINANCE_RECEIPT"
```

Use `--ca-file "$APP_CA_FILE"` if the private site uses an organizational certificate authority. Identical files can pass on a later day when Finance explicitly rechecks them against that day's independent control. An old receipt fails even if the bytes still match. To qualify the alert, leave one changed export unpublished at the test cutoff. Check that the actual on-duty recipient receives the alert. Publish the corrected export, then verify the check recovers. The probe's exit status proves detection locally. The scheduler and notification destination need that separate site check.

## First two reporting cutoffs

At the first cutoff, the importer publishes the checked files and Finance reviews their exact revisions, the rule and its recipients. Finance confirms activation in the app, opens the reconciled invoice, assigns a follow-up to Sales with a due date and shares status with the CEO. Sales signs in independently and accepts.

Give the CEO one meeting question without navigation directions. **Who owns this invoice, when did they accept, how much remains overdue, and which posting supports that figure?** Record the answer, source revision and any coaching. Finance checks the answer against its independent control.

At the next agreed cutoff, exercise a partial or corrected posting from an approved export. Confirm the outstanding balance, the cited row, and the accepted handoff. If a cited original changed, Finance reviews it and renews the status share. If an expected export is missing, IT receives the alert and Finance marks the period unverified. A successful worker poll alone cannot establish that a new ERP export arrived.

Open routine use to the three pilot participants once Finance has reconciled both cutoffs, the CEO can answer the meeting question, and IT has verified sign-in, alert delivery, recovery and access withdrawal. If figures disagree, pause new Collections admissions, preserve the originals and compare the mapping and cutoffs with Finance. Reconcile outstanding assignments separately. The workflow's pause control and staff access withdrawal have distinct effects. [Monitor and source contracts](../plans/shaurya-workspace.md)

## Follow a held dealer order

Use the approved Collections, Dealer orders and Dispatch source bindings. Readers need their own source grants. Link a confirmed order line to the exact original invoice and retain both that invoice and any new invoice in the reviewed Finance export until the order journey closes. A missing or stale input can remove the dependent result from the brief.

| Accepted export | Fields for the linked order |
| --- | --- |
| Dealer demand | The existing `dealer`, `request` and `line`, with `credit_hold_bill`, `credit_state`, `credit_reason`, `credit_owner` and a timezone-aware `credit_decided_at`. Use `held`, `released`, `evidence_requested` or `cancelled`. Finance can record a retained hold as `held` with its new decision time and reason. Optional fields are `credit_due_date`, `fulfilment_owner` and `delivery_due_date`. |
| Invoice aging | The existing exact `account` and `bill`. Add `disputed_rupees` when Finance can confirm the open disputed part. For the new invoice, add the originating order `request` and `order_line`. The first pilot covers one resulting invoice per order line. |
| Bank allocations | Use the approved NPR allocations with the same reporting cutoff. `posted_at` and `reporting_cutoff` need timezones. A positive net posted to the held invoice after Finance's last decision marks it ready for another review. |
| Dispatch | Add `dealer`, `request` and `order_line` to the shipment gate record. Use the same signed receiving reference and quantity in Dealer orders and Dispatch. |

Finance signs its decision in the approved order source. The morning brief shows it alongside the Collections balance and links to the exact records. A signed staff report stays in its existing follow-up or inquiry. Finance verifies the posted balance independently and releases the order under its existing credit policy.

When Finance approves a credit adjustment, publish the reviewed revised invoice amount and disputed component. Apply the approved payments once, using the same gross basis checked during setup.

Run the [signed simulation](../../tests/product/test_shaurya_linked_dealer_order.py) before inviting participants. For the actual pilot, record the exact invoice, order, staff and expected balances in the private ticket. Compare the elapsed time to settle disputes, receive allocated cash and clear valid holds against similar cases in Shaurya's usual process.
