# Jagadamba synthetic staging

## Receiving coverage for an invoice

The importer accepts a normalized CSV or values-only XLSX for one invoice. The exporter should supply one `receipt_control` row per billed line from an independent receiving ledger. Use the same invoice and PO line allocation, set `quantity` to the net accepted mass, and set `movement_count` to the number of allocated receipt, return and reversal rows. All controls use the same offset-bearing `posted_at` cutoff. Leave receipt ID and grace deadline blank on controls. An explicit zero balance and zero movements represent a covered line with no receipts. Generating controls from the submitted movements would conceal missing rows.

Send quantities in kilograms or tonnes. A bag count needs a reviewed item-specific conversion. Employees should be able to forward the existing record or a photo. The integration owns units, allocation and completeness checks. Older exports without controls remain readable and show unknown receiving coverage.

The public OASIS example supplies a 100 kg invoice and a 90 kg receipt against one order. The signed import rehearsal adds an explicit invoice-line allocation and synthetic site and posting controls. The cement example distinguishes goods received at the gate from goods accepted after inspection. [OASIS UBL example documents](https://docs.oasis-open.org/ubl/os-UBL-2.0/xml/) · [CivilPilot worked receiving note](https://civilpilot.com/blog/grn-format-construction)

## Daily plant receiving brief

The ERP integration publishes one full snapshot for a plant at the agreed posting cutoff. It includes open invoices and any previously flagged lines that have since received goods. Keep those lines in the export through settlement so the next brief can verify the cleared balance.

| File | Rows |
| --- | --- |
| `invoices` | Posted invoice lines across the full monitored population. |
| `movements` | Allocated receipts, returns and reversals. Use a unique ID per allocated movement. |
| `controls` | The independently sourced roster of billed lines with a net accepted quantity and movement count for each line. |

The three UTF-8 CSVs use the normalized invoice columns above. Only `controls` adds `movement_count`. Keep the same supplier, invoice, plant, line, PO line, and normalized export revision for one invoice's rows across the files. Each control's `posted_at` is the batch cutoff. A header-only movements file is valid when every control confirms zero movements. An entirely empty invoice batch needs separate evidence of zero activity and remains unpublished.

1. With the signed importer session, send `POST /api/invoices/daily` with `plant`, an offset-bearing `as_of`, and the Base64 contents in `invoices`, `movements`, and `controls`. Omit `expected_revision` for the first batch. For the next snapshot or a correction, supply the `revision.logical_revision` returned by the read endpoint.
2. A signed reader requests `GET /api/invoices/daily?plant=PLANT-1&as_of=2026-11-29T18:00:00%2B05:45` for the agreed cutoff. Use the returned `status`. `ready` means verified coverage reaches the expected cutoff. `awaiting_batch` includes the last verified report and its own timestamp when one exists. Use Nepal business dates when setting cutoffs.
3. If a file is absent or its rows disagree with the controls, resend a complete corrected snapshot at the same or a newer cutoff. Exact replay returns the same revision. An older or superseded batch cannot undo a correction. Follow the report's artifact references for the original files. A line that disappears carries its last known figures with `needs_review`; clearing it requires a covered line with a settled balance.
4. In **Invoices → Daily receiving brief**, read the plant at its expected cutoff and open an active exception. The Finance action creates or reopens that invoice from the accepted batch and selects its verified cutoff. Opening the exception leaves Work idle. Select **Prepare invoice reconciliation** to start the assignment. If the assignment waits for evidence, review and link the photo in the WhatsApp queue and reply to the assignment. Work verifies its own report. Only a complete subsequent ERP batch can clear a receiving gap.

The signed rehearsal uses the public OASIS 100 kg invoice and 90 kg receipt with a second synthetic invoice, a late receipt and an interrupted publish. Shaurya's raw ERP column mapping, available independent control source, and delivery schedule need validation against its own exports. [Rerunnable daily import](../../tests/product/test_jagadamba_daily_invoices.py)

### Qualify the synthetic invoice photo

Use a stable source checkout and its Python environment. First run the native intake, Finance review, reconciliation, independent report verification and late-receipt closure:

```sh
PYTHONPATH=src:. python -m tests.support.jagadamba_photo_rehearsal /path/to/photo-native
```

With explicit authority for one real model call, use the proof from that exact run:

```sh
PYTHONPATH=src:. python -m tests.support.jagadamba_photo_rehearsal /path/to/photo-real --proof /path/to/photo-native/proof.json
```

The runner checks the proof and the original image before starting the vision process and checks the proof again before the model turn. It reads one synthetic image through the normal media worker. The rehearsal exercises durable delivery, signed Finance review and the same Work verification. It uses locally simulated WhatsApp delivery and requires no handset or outbound message.

### Retest a change to saved-method reuse

Run the signed Ask journey in deterministic mode on the packaged release. Once it passes, the same runner accepts `--model-mode real-reuse --proof /path/to/deterministic/g2.json`. This run reconstructs the published method using the scripted A/B responses and admits real Ask, selection and Work calls only after accepting the fresh invoice C. The reuse run has a twelve-call ceiling. It supplies separate evidence for the changed reuse path while the full live run supplies A/B evidence.

## Dealer collections queue

In **Receivables**, select **Collections queue** and apply the view. The queue ranks dealers by posted overdue balance within each currency. It shows the oldest due date, overdue invoice count, balance date, and exact ERP rows. Use the dealer filter and Aging view to inspect individual invoices.

Use the existing dated receivables export and independent Finance totals. A partial payment changes priority after the remaining amount appears in an accepted export. A covered invoice at zero can resolve its existing finding. An omitted invoice can leave its finding open with the earlier source. Older balances are labeled in the queue, and an earlier same-cutoff export cannot replace its accepted correction. The signed rehearsal uses synthetic dealer balances. [Signed collections test](../../tests/product/test_jagadamba_analytics_preview.py)

## Payment promises and follow-ups

In **Receivables**, open the overdue invoice and select **Record payment promise**. Type, paste, or dictate the dealer's update. Confirm or correct the amount and Kathmandu due date. When model interpretation is unavailable, enter the amount and date directly. The signed operator owns the in-product follow-up. A short follow-up note schedules the next check for tomorrow by default, with a date override for disputes or requested delays.

Finance supplies a rolling history of posted cash allocations and independent daily totals at its normal export cadence. Use the same dealer, currency and invoice IDs as the balance rows. Keep each allocation ID stable, including when correcting an export.

| Row | Finance export fields |
| --- | --- |
| `allocation` | Kathmandu posting `date`, dealer, currency, invoice, unique allocation ID and exact posted cash amount. Include the offset-bearing `posted_at` when available so same-day payments can be ordered relative to the promise. |
| `payment_control` | Kathmandu `date`, dealer, currency and independently sourced total of posted invoice allocations for that day. Use zero for a covered day with no postings. Leave invoice and allocation fields blank. |

Keep the controlled days and the corresponding postings covering open promises in each replacement export. Apply reversals and reallocations in the corrected authoritative allocation history and update the matching controls. The workflow credits only postings for the selected invoice. An omitted day or a date-only same-day posting can leave a promise waiting for ERP evidence. A balance adjustment by itself cannot close a promise. A corrected export can reopen a follow-up after a payment was previously verified.

ERPNext's public example shows a posted customer payment with an unallocated balance that Finance later applies to an invoice. Its example informs the distinction between cash posting and invoice allocation in the synthetic rehearsal. [ERPNext payment reconciliation example](https://docs.frappe.io/erpnext/payment-reconciliation)

Run the signed synthetic journey from this checkout. The second command uses the passing source-bound proof and admits one real model interpretation for the synthetic note.

```sh
PYTHONPATH=src:. python -m tests.support.jagadamba_collections_rehearsal --output /path/to/collections-native
PYTHONPATH=src:. python -m tests.support.jagadamba_collections_rehearsal --output /path/to/collections-live --proof /path/to/collections-native/proof.json
```

Real Finance field mapping and export cadence require a sample from the target ERP. Follow-ups appear in the signed workspace and staff log contact there.

### Replay a noisy collections week

The signed rehearsal starts with three synthetic dealer accounts. Staff use mixed Nepali and English, revise a promised amount and date, and disambiguate two invoice numbers with the same suffix. Two forwards carry a blurred cheque slip and its clearer resend. The native WhatsApp intake keeps the original and the model reading, and the simulated operator logs one short note in Ask after review. Finance exports cover a wrong control total, an omitted invoice, a different invoice's deposit, a partial allocation, a returned payment and a replacement after the Saturday gap. Only the matching ERP allocations can verify what came in.

```sh
PYTHONPATH=src:. python -m tests.support.jagadamba_collections_week --output /path/to/noisy-week-native
PYTHONPATH=src:. python -m tests.support.jagadamba_collections_week --output /path/to/noisy-week-live --proof /path/to/noisy-week-native/proof.json
```

The proof binds six text turns, two original JPEGs, and three tracked case observations before live dispatch. The live runner uses GPT-6 Sol for staff messages, vision and Assimilation. WhatsApp delivery is simulated, and review remains a separate step from the signed collection case.

For the linked-Evidence rehearsal, an existing `artifact.preview` grant on `erp-receivables` authorizes the signed operator. Once a promise is confirmed, Fyralis records that invoice's accepted ERP source and private case in the Evidence ledger. A new accepted export refreshes the tracked invoice's ERP source. Opening the current case refreshes its Finance result and preserves exact received allocations and staff attribution. The signed collection follow-up accepts an authorized WhatsApp reading ID as a receipt link. The ERP determines payment status. The publisher binds each dated case observation to the exact ERP invoice through the native identity registry. During the rehearsal, each selected observation enters the regular Assimilation queue. The worker claims it normally, and signed Ask opens the resulting State entry. Hosted worker scheduling is outside this rehearsal.

### Rehearse an attributed WhatsApp text report

The reviewed operator roster can opt in with `whatsapp_text_report_profile`. The profile pins the reporting company, the signed sender's digest, the audience compartment and each permitted invoice's native source reference and document key. Add the sender to the intake readers. The text reporting role does not require media reviewer access. Use a published invoice original already visible to the reporting compartment.

In the signed simulated host, confirm one admitted text with `POST /api/jagadamba/whatsapp/intake/{event_id}/report` and its reviewed `invoice_key`. Reopen the returned Evidence in the source reader. The author can submit a correction in Ask against that Evidence and the same invoice. The original and correction remain attributed reports. Finance postings establish payment.

Run the [signed provider-free regression](../../tests/product/test_whatsapp_invoice_report.py) to exercise the simulated gateway, confirmation, source access withdrawal and restoration, and the Ask correction. The test uses a reporting-group invoice document in a disposable database. Site configuration and external message delivery need separate qualification.

## Start a built-in staff workflow in Ask

The reviewed Jagadamba team host can bind each of these fixed workflows to accepted source exports and enrolled simulated WhatsApp users.

| Ask command | Configuration key |
| --- | --- |
| `Start collections` | `collections` |
| `Start orders` | `orders` |
| `Start lost sales` | `lost_sales` |
| `Start dispatch` | `dispatch` |
| `Start management` | `management` |
| `Start daily reconciliation` | `daily` |

Add `staff_workflow_presets` to the operator's reviewed Work configuration. Each preset names its source files and staff roles. Map each required source to its `resource_id` and stable `artifact_id`, and each role to an enrolled staff principal. Match the input columns and units in the fixed definitions. Enroll the chosen recipients in `simulated_staff_recipients` and admit the source workspaces, report workspace, records tools, and staff tools in the Work and authoring policies. Import each normalized source through the signed importer before starting the workflow. [Preset definitions](../../src/fyralis/app/jagadamba_staff_presets.py)

Type the command in Ask or describe the workflow you want to start. Check the selected workflow name, sources and follow-up plan, then select **Activate these rules**. The existing Work service opens matching cases, sends the addressed simulated WhatsApp questions, and verifies the source report. Read the replies and evidence in **Staff cases**. Finance can post a revised export under the same artifact ID to reconcile a payment or reversal. A signed report or other staff statement can guide follow-up, and accepted records determine settlement.

## Use the Shaurya workspace with signed web staff

The [passwordless local demo](shaurya-workspace-demo.md) opens with synthetic records. In a reviewed team configuration, set `shaurya_workspace` to `true` on the tenant roster. Set `reporting_timezone` to the approved IANA timezone. The Shaurya default is `Asia/Kathmandu`. Set `web_staff_questions` on each enrolled sender and recipient, and set `web_staff_recipients` on the sender's Work profile to the exact staff principal IDs. Use `staff-web:<principal>` for their approved contact resources. Each employee signs in as themselves to answer through **Needs my attention**. Existing subscriptions created with simulated participants keep their original channel.

For a separate importer, set `workflow_setup_imports` on the importer's roster entry to the assigned preset names. Their Work profile uses `workflow_import_only: true`, exact approved source workspaces, and the `artifact.upload` and `artifact.preview` tools. Mount the same source roots as Finance. The importer opens the named workflow's setup, checks the expected columns, and uploads a corrected file. Finance refreshes the review, checks the recipient and business rule, and confirms activation. Previewing, uploading, and reading the inbox do not confirm a review.

For optional ERP analytics, configure the operator's existing analytics workspace, then key `workflow_analytics_scopes` by the exact activated subscription ID. Receivables and sales use approved `dealer_ids`. Internal inventory transfers use approved `routes` with `from_warehouse` and `to_warehouse`. Review the source scope and reporting cutoff with Finance. Keep the signed package and host's existing proof and spending controls in force. Setting `shaurya_workspace` to `false` restores the legacy navigation. Pause a routine separately to stop new admissions. [Release criteria](../plans/shaurya-workspace.md)

## Teach a follow-up workflow in Ask

Open the relevant **Analytics** workspace after its first accepted ERP export and select **Ask about this view**. Describe the finding to track, the check that closes it, and how long to wait after a follow-up. For example, teach Ask to track an overdue invoice from its payment promise, check again two days after each contact, and close only after Finance posts the promised cash to that invoice. Review the proposed method, then say **Publish follow-up workflow** in the same conversation.

An operator can use a new Ask conversation from the same workspace for an update such as “Record a follow-up update. For invoice I1, the dealer promised eighty rupees tomorrow.” Confirm the preview with **Confirm follow-up update**. Begin a contact note with **Log a follow-up** and confirm it the same way. **Show follow-up cases** lists due items and the latest ERP result. The published method and its cases belong to the signed operator. Changes to a method apply to new cases. A case retains the method under which it was opened.

The same steps can teach a method to track an overdue warehouse transfer until ERP resolves the finding. For overdue transfers, verified resolution can represent an accepted receipt or a recorded cancellation. A transfer that disappears from an incomplete export stays open. Payment promises use the posted cash rules in the preceding section.

```sh
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --output /path/to/taught-native
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --output /path/to/taught-live --proof /path/to/taught-native/proof.json
```

The runner admits at most six real-model interpretations from the signed synthetic journey. Publishing, confirmation, ERP verification, and reopening are deterministic native operations. Both methods start absent and use the same installation in one run.

### Try dealer sales recovery

The dealer rehearsal teaches the same instruction first with the installed receivables data, then with a synthetic sales decline and recovery signal. Only the test supplies the sales preset and the independently labelled evidence. The signed app uses its existing review, publication, follow-up, source custody, and correction paths.

```sh
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey dealer-sales --output /path/to/sales-native
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey dealer-sales --output /path/to/sales-live --proof /path/to/sales-native/proof.json
```

Staff can use one note for the dealer's reported reason and the next action. For example, “D1 moved orders because a competitor offered 45-day credit. I'll call them Friday with standard terms.” Ask shows the proposed follow-up date for confirmation and files the original text. Production needs a posted dealer sales feed, a comparable-period decline rule, and an approved recovery target with explicit evidence for the same dealer. Compare complete periods, account for returns and corrections, and leave the case open when sales coverage is missing.

### Teach and validate sales comparison rules

Grant the **Dealer sales** workspace on a separate ERP export root. The normalized CSV or XLSX contains dated postings and one independent control per dealer and completed Kathmandu calendar month. Use stable dealer and posting IDs. Keep the same month last year and the intervening covered months for active cases in each replacement export.

| Row kind | Required columns |
| --- | --- |
| `sale` or `return` | `dealer_id`, posting `date`, positive `tonnes`, and `posting_id`. Leave `posting_count` empty. |
| `control` | `dealer_id`, first `date` of the month, net `tonnes`, and the independent `posting_count`. Leave `posting_id` empty. Zero tonnes with zero postings is an explicitly covered month. |

The import requires the row count and independent total net tonnes across the periods in the file. Accepted revisions keep the physical source rows for each comparison. A correction replaces the authoritative history, and the same complete month last year remains the comparison. Missing coverage leaves the case waiting for evidence.

From **Dealer sales → Ask about this view**, teach the threshold and contact cadence. For example, “Teach a follow-up workflow called Dealer sales recovery. Open when net sales are more than 25% below the same completed month last year. Recover at 90% of baseline or above. Follow up two days after each contact.” Ask shows the draft and posted ERP examples. Give the expected outcomes in order after **Validate follow-up rule**, using **open**, **hold**, or **recover**. The examples must cover all three outcomes. Publish the validated rule in the same conversation. Each active case retains the published rule it started under.

Staff can then type or dictate one update with the dealer, reason, and next action. Confirm the preview to record the date. Approved thresholds and ERP postings drive the checks. The workflow owner's one-time validation supplies the expected outcomes.

```sh
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey sales-rules --output /path/to/sales-rules-native
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey sales-rules --output /path/to/sales-rules-live --proof /path/to/sales-rules-native/proof.json
```

### Teach procurement price variance

Use the existing procurement purchase and freight export with the independent row count and gross purchase control total. Keep covered periods for the same supplier, plant, material and grade in the rolling history. The rule compares weighted landed NPR per tonne for the latest completed Kathmandu month with the same month last year. It uses total approved landed cost and tonnes for both months. A missing grade, unverified exchange rate or unmatched freight can leave a case waiting for evidence.

In **Procurement → Ask about this view**, teach the opening and recovery percentages using the **Comparable landed purchase prices** preset. For example, open above 110% of baseline and recover at or below 105%. Validate the displayed ERP examples and publish the rule. Buyers use one note with the supplier, the reported reason and the next action, then confirm the follow-up date. The same evaluator applies both increasing and decreasing comparisons.

```sh
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey procurement-rules --output /path/to/procurement-rules-native
PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal --journey procurement-rules --output /path/to/procurement-rules-live --proof /path/to/procurement-rules-native/proof.json
```

## Probe management commitments from a note or voice message

Use an isolated local database and the pinned offline speech reader. Put the following synthetic note in `meeting-note.txt` and its recording in `meeting.wav` in the same input directory.

> Management meeting on Wednesday, December 2, 2026. Maya committed to uploading the signed supplier register by Friday, December 4. Check the register and the dated upload receipt to verify it. Liam suggested reviewing the price list next week but did not take ownership.

The rehearsal submits a simulated WhatsApp text and audio delivery through native gateway intake. An authorized reviewer can retrieve the stored voice transcript. The executive uses signed Ask to preview commitments from a pasted note and pasted transcript, and asks about a later completion claim with the register and upload receipt missing. The probe checks for zero Work assignments and zero Analytics follow-up events. Use fresh output directories. The second command requires the passing native proof for the same source, fixture, speech text and configured model.

```sh
PYTHONPATH=src:. python -m tests.support.management_commitment_rehearsal --input /path/to/synthetic-meeting --output /path/to/commitment-native
PYTHONPATH=src:. python -m tests.support.management_commitment_rehearsal --input /path/to/synthetic-meeting --output /path/to/commitment-live --proof /path/to/commitment-native/proof.json
```

## Track commitments from a forwarded meeting

On an installed Jagadamba Work host, add `commitment_name` to each participating operator in the reviewed roster. Set `commitment_lead: true` for operators who can confirm batches and verify completion. Each lead needs a reviewed Work configuration and must be in the WhatsApp intake reviewer roster. Use distinct names where possible. A task assigned to a lead needs another lead for verification. Participants see their tasks in **Work → Meeting commitments**.

Forward a text note or voice message to the usual approved intake number. In Work, the lead selects it and chooses **Draft in Ask**, reviews the action, owner, date and proof, and confirms the batch. Ask treats the forwarded words as a source. Unknown owners or dates remain for the lead to fill in. Redrafting the same message or an exact copy of the recording in this WhatsApp intake reopens the saved draft and its tasks. An older unconfirmed copy follows the original confirmation. The assignee sees due and overdue status in Work and can choose **Report done**. A separate lead checks the agreed proof and records the evidence reference. The report remains pending proof until the lead confirms it.

Run the signed lifecycle with the synthetic `meeting-note.txt` and `meeting.wav` from the preceding section. The second command admits two real Ask contacts only after the same native journey passes with no model contacts.

```sh
PYTHONPATH=src:. python -m tests.support.commitment_tracking_rehearsal --input /path/to/synthetic-meeting --output /path/to/tracking-native
PYTHONPATH=src:. python -m tests.support.commitment_tracking_rehearsal --input /path/to/synthetic-meeting --output /path/to/tracking-live --proof /path/to/tracking-native/proof.json
```

### Replay one public meeting

The historical replay uses a short paraphrase of two rows in the 25 November 2020 Harrogate and District NHS Foundation Trust board action log. Track the finance director's commitment to present the proposed external-audit appointment process at the 14 December Council of Governors meeting. The separate agenda paper and Council minutes establish what was presented. [Board action log](https://www.hdft.nhs.uk/wp-content/uploads/2021/01/Board-of-Directors-Public-25-Nov-2020.pdf#page=19) · [Council paper](https://www.hdft.nhs.uk/wp-content/uploads/2020/12/December-2020-1.pdf#page=93) · [Council minutes](https://www.hdft.nhs.uk/wp-content/uploads/2021/03/CoG-meeting-3-March-2021-PUBLIC-PAPERS-FINAL-V.pdf#page=11)

Use `--public-meeting` with the same commitment runner and a fresh input directory. Put the paraphrase in `meeting-note.txt` and the original public files in `board-action-log.pdf`, `governors-meeting-paper.pdf` and `governors-minutes.pdf`. The matching native proof admits one GPT-6 Sol contact on the note. A local clock replays the due date and later receipt of proof. The signed rehearsal uses simulated WhatsApp text delivery and two local accounts.

### Simulate a noisy shift handover

Use the built `plugins/web/client/dist`, a local Playwright installation and Chrome. The input contains `handover.ogg` and two synthetic receiving ledger snapshots named `receiving-first.json` and `receiving-posted.json`. The first snapshot has the posted weighbridge ticket with an unsigned goods receipt. The second adds the signed receipt. The lead reviews that evidence separately from the assignee's report.

```sh
PYTHONPATH=src:. python -m tests.support.commitment_handover_rehearsal --input /path/to/handover --output /path/to/handover-native
PYTHONPATH=src:. python -m tests.support.commitment_handover_rehearsal --input /path/to/handover --output /path/to/handover-live --proof /path/to/handover-native/proof.json
```

Set `FYRALIS_PLAYWRIGHT` to the Playwright module directory and `FYRALIS_CHROMIUM_CHANNEL` to `chrome`. The gate binds the browser build, exact transcript and receipt snapshots. The rehearsal checks delivery replay, a separately forwarded copy under a new WhatsApp message ID and a mismatched confirmation on an older duplicate draft. The same recording uses one draft, one Ask contact and the original task.

## Teach the financial workflows and management brief

Finance imports the usual period extracts under the matching Analytics workspace with independent row counts and source controls. Each feed needs reviewed field and key mappings before use with company data.

| Workspace | Export and verification |
| --- | --- |
| Sales profitability | Posted sales and returns, discounts, freight, credits, variable costs and an approved contribution target per tonne. |
| Working capital | Closed monthly inventory values, dated outbound movements and approved plant and SKU ceilings. |
| Cash forecast | Opening cash, dated expected receipts and obligations, and an approved reserve by account and currency. Case recovery checks the newer controlled forecast. Actual receipt verification belongs to Receivables. |
| Freight audit | Posted carrier charges, matched credits and approved route costs for the completed month. |
| Expense and payment audit | Posted invoices and payments, approval evidence, credits and reversals, with controls by currency and record kind. Cases close when matching accounting evidence settles the exception. |

From a workspace, ask Fyralis to track the finding, specifying when it should open, when it should recover and how often to follow up. Validate numeric rules with the expected outcomes on the reviewed sample and confirm the exact draft. Staff can log one short update against the finding and confirm it in Ask. The next accepted export checks recovery. Missing evidence holds the case, and a superseding correction can reopen it.

In **Analytics → Management brief**, describe what the brief should include and how to prioritize findings. Review and publish the draft. Managers see their authorized findings, supporting source rows and data freshness. **Investigate in Ask** opens the selected finding with its exact revision and rechecks access before continuing.

Run the signed lifecycle on isolated synthetic data. Each live run requires its matching native proof and admits only the fixed teaching and staff turns for that scenario. The staff notes include corrected dates, claims of payment or delivery without a posting, and missing evidence. In expense auditing and management, Ask asks for a missing date before the operator corrects and confirms the draft. The rehearsal advances the clock to make the case due, checks the corrected source, and confirms that an ERP correction reopens the same case.

```sh
(
set -e
for journey in profitability working_capital cash_forecast freight_audit expense_audit management-brief; do
  PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal \
    --journey "$journey" --output "/path/to/run/$journey-native"
  PYTHONPATH=src:. python -m tests.support.taught_followups_rehearsal \
    --journey "$journey" --output "/path/to/run/$journey-live" \
    --proof "/path/to/run/$journey-native/proof.json"
done
)
```

## Accelerated staging soak

Use an isolated host with PostgreSQL 16, pgvector, a locked Python environment, and the sealed Jagadamba release. The runner creates and owns a fresh database. It binds the installed app to loopback HTTPS and trusts only its generated certificate. It uses five distinct executive identities and a separate importer. All records, workspace originals, and signed sessions are synthetic.

Run from the verification checkout with the Python executable staged for the archive. Choose a new output directory on durable storage.

```sh
PYTHONPATH="$release/src:$release:$fork" \
  "$python" "$fork/scripts/qualify_jagadamba_soak.py" "$release" "$output"
```

The default advances the application clock through 72 simulated hours in six-hour steps, with one round at the start and one at each step. The runner imports and verifies fresh ERP revisions each round. Five concurrent signed executives exercise Overview, queries, Ask and the cited originals over HTTPS. It takes checkpoints at simulated hours 24 and 48. At hours 0 and 72 it restores a PostgreSQL dump and the ERP workspace into a fresh database. The replacement serves the saved Ask answer and the checkpoint’s invoice and preserves a source withdrawal until access is restored explicitly.

Add `--preflight` for a single analytics round with the initial replacement drill. Add `--smoke` for the invoice-only check supported by the earlier release. The optional `--real-time` mode measures continuous service over 72 actual hours, with probes every minute, revisioned ERP refreshes every five minutes, and backups every ten minutes. A free-space guard limits checkpoint rotation to directories owned by the run.

Read the terminal `status.json` for elapsed time, measured p95 latency and recovery times. `simulation_passed` records the simulated duration separately from actual elapsed time. Continuous service qualification has its own `duration_and_samples_passed` status. The fsynced `events.jsonl` links each entry to the previous entry’s SHA-256 and records the actual and simulated clocks. `verify_journal()` in the soak support module verifies the chain. The runner records which build, fixtures and host served the traffic and retires its synthetic databases.

The traffic run measures the installed signed product over loopback TLS. It has no continuous WhatsApp pairing or service transport, media or session recovery, provider timeout, release rollback, public HTTPS, or production infrastructure checks. Keep their separate evidence tied to the staging candidate. If the previous version requires a different migration inventory, rehearse its rollback in a separate environment with its own pre-upgrade backup.
