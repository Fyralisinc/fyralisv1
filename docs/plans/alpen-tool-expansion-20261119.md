# Alpen Work connector expansion

This slice adds 20 installable, exact-scope read operations through the
existing `CompanyWorkInstallation.modules` interface. Runtime policy binds the
account, resource, and access label. The model supplies the issued resource
reference. Jira publication and verification use their existing connector and
approval flow. The planner, worker, tool grants, journal, and database schema
are shared with the existing Work implementation.

The [adapter](../../src/fyralis/connectors/operations/alpen_reads.py) projects
provider results to the fields each operation needs. HTTPS readers use the
existing bounded HTTP client. CloudWatch accepts an account-bound AWS SDK client.
The tool binding checks the current account generation and exact installed
resource. There is no automatic connection to company accounts.

## Qualified operations

Each operation was exercised through native discovery and dispatch with a
provider-shaped response. Each also denied a foreign resource and an old
connection generation before requesting it. The simulator returned a mismatched
record or malformed projection for each operation to exercise result validation.

| Operation | Scope evaluated | Provider contract |
| --- | --- | --- |
| Notion page | Properties and edit time for one page | [Pages](https://developers.notion.com/reference/retrieve-a-page) |
| Fireflies transcript | Summary for one transcript, including a summary still pending | [Transcript query](https://docs.fireflies.ai/graphql-api/query/transcript) |
| Gmail message | Metadata and snippet for one message | [Messages.get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get) |
| Google Calendar event | One event on a configured calendar | [Events.get](https://developers.google.com/workspace/calendar/api/v3/reference/events/get) |
| Google Drive file | Metadata and current revision for one file, including a PDF fixture | [Files](https://developers.google.com/workspace/drive/api/reference/rest/v3/files) |
| Google Docs document | Document revision and body | [Documents.get](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get) |
| Google Sheets range | Values from one configured range | [Values.get](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/get) |
| Google Meet transcript entry | One exact transcript entry | [Transcript entries](https://developers.google.com/workspace/meet/api/reference/rest/v2/conferenceRecords.transcripts.entries) |
| Telegram group | Bot-scoped group metadata | [Bot API getChat](https://core.telegram.org/bots/api#getchat) |
| Mercury transaction | Amount and status of one transaction | [Transaction](https://docs.mercury.com/reference/gettransactionbyid) |
| Brex expense | Amount and payment status of one expense | [Expenses API](https://developer.brex.com/openapi/expenses_api) |
| Ramp transaction | State of one card transaction | [Transactions](https://docs.ramp.com/developer-api/v1/api/transactions) |
| Gusto payroll | Processing status of one payroll, with employee-level data excluded from Work | [Payroll read](https://docs.gusto.com/app-integrations/reference/get-v1-companies-company_id-payrolls-payroll_id) |
| Deel contract | Status and type of one contract | [Contract read](https://developer.deel.com/api/reference/endpoints/contracts/get-contract) |
| AWS CloudWatch alarm | One named alarm on the scoped SDK client | [DescribeAlarms](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_DescribeAlarms.html) |
| Grafana dashboard | Dashboard title and revision | [Dashboards API](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/dashboard/) |
| Miro board | Board description and revision time | [Boards API](https://developers.miro.com/reference/get-specific-board) |
| Figma file | File title and revision | [File endpoints](https://developers.figma.com/docs/rest-api/file-endpoints/) |
| DocuSign envelope | Envelope status within a configured account | [Envelope status](https://developers.docusign.com/docs/esign-rest-api/v2/reference/envelopes/envelopes/get) |
| Discord channel | Metadata for one channel | [Get channel](https://docs.discord.com/developers/resources/channel#get-channel) |

## Partner launch stress test

| Requirement | Affected path | Executed proof |
| --- | --- | --- |
| Dependent work across tools | Host admission, Work prerequisites and typed input transfers | Work blocked a premature Jira write. All 20 new reads ran. Drive's revision was materialized into the export launch, the returned job ID and resource into its polls, and the write's exact comment ID and text into independent verification. |
| Keep working with a delay and recover | Parallel reads, native worker, tool receipts, deferred jobs | Four actual HTTP requests overlapped while the export was pending. A Ramp rate limit was corrected without re-running its successful siblings. Work persisted independent results and waited only when it needed the export. Its native worker resumed after a correlated status check. |
| Change direction safely | Requester steering, worker recomposition and plan revisions | The requester asked for an alarm refresh while Work waited. A fresh CloudWatch result changed the recommendation to hold. The requester then revised the proposed Jira text to include the confirmed Calendar time. Four plan versions and all prior results remained visible in the native work record. |
| Exact approval and verified outcome | Native decision, Jira write and independent readback, cold Work read | An earlier approval basis was refused. Final approval produced one Jira comment on the same Work assignment. The independent check matched the exact saved text. The cold Work read returned completed with 22 selected evidence commands. |

The stress test used controlled decisions through the native runner. It
exercised Work execution after host admission and consumed zero real-model
contacts. The raw direct Work submission also hit its existing HTTP body
limit with this full request. The trusted host assembled and submitted the
request through the service, then the test used the normal authenticated
Work routes for steering, approval and readback.

The [original Work link](http://127.0.0.1:54637/?view=work&work=alpen-partner-launch-stress)
opened the completed assignment in a local read-only preview. The UI showed one
generic “Recorded checks passed” row per result, which obscured the final hold
decision in the browser. The verified Jira text and exact result remain in the
[same assignment record](../../artifacts/alpen-tools-stress-20261119/browser/work-proof.json).
The run used four plan versions, 28 native tool reservations, and 31
controlled decisions under one Work identifier.

The simulator checks qualify the 20 scoped operations above. Production
credentials, permissions, scale across many accounts and folders, and
autonomous planning at this workload remain unqualified. Drive revision
metadata, Meet transcript entries, and Telegram group metadata are the
tested scopes. Full PDF extraction, historical messaging, Signal and Carta
are outside this slice.

The retained preview uses empty migrated test database
`fyralis_onb_conflict_53f06bbf9a68` (OID `671103053`). Its only current use is
the Work preview. Test fixtures cleaned up their isolated databases and no
company database was copied. Free space was 95 GiB at closeout.

[Native test run](../../artifacts/alpen-tools-stress-20261119/final-native.xml) ·
[Recorded Work result](../../artifacts/alpen-tools-stress-20261119/work-proof.json) ·
[Prior usage holds](../../artifacts/alpen-tools-stress-20261119/hold-proof.json).

## Work engine correction after the stress audit

| Requirement | Runtime path | Executed proof |
| --- | --- | --- |
| Deliver only against a current live basis | Installed live read policy, Work result lineage, durable reservations and the effect dispatch guard | The simulator changed the alarm before and after exact approval. Both replays block the old write. A fresh read and a fresh exact approval deliver one corrected comment. An independent read verifies it and a cold host reads completion under the same Work identifier. A separate case with no remaining tool allowance makes zero extra provider calls. |
| Continue independent work while the provider is pending | Step readiness, scoped wait persistence and the native job poll | After a cold host restart, Work retains the exact pending export while running the four independent reads. It blocks the dependent Jira action, polls the export on schedule and completes after the verified approval. The Goal-backed MCP lifecycle exercises the same poll and completion under Goal authority. |
| Preserve safe read recovery instructions | HTTP error classification, typed Work results, reservation and dispatch | The Ramp rate limit is readable after cold replay. Serial and parallel retries before the 17-second bound issue zero requests. After the bound, Ramp finishes with the earlier Notion result still saved. Jira and Slack tests cover their read paths and distinguish write preflight from standalone read retry. |

Configured live observations in this qualification are CloudWatch alarms, Drive
file revisions, Calendar events, Sheets values and DocuSign envelope states.
Rereads spend the saved Work and pursuit tool allowances. The worker gates
delivery after consent, so recorded consent is never itself a current provider
observation. A cross-provider check is point-in-time. Providers with conditional
writes can enforce a stronger destination-side condition. Retry timing here
applies to an installed operation within the assignment and preserves supported
numeric delays within the configured transport bound.

The change adds reviewed live-observation policy on existing tool bindings and
optional wait and retry fields in the existing journal contracts. It replaces
assignment-wide blocking for registered deferred steps and generic HTTP feedback
for the supported read adapters. Prior journal entries, detached pauses,
migrations, effect identities and readback continue through existing paths.
The tests used isolated databases, controlled decisions and simulated providers.
Live-model and production qualification remain open.

[Alpen stress and live drift](../../tests/product/test_alpen_tool_stress.py) ·
[Allowance and approval recovery](../../tests/execution/test_required_decisions.py) ·
[Deferred Goal lifecycle](../../tests/product/test_mcp_work_lifecycle.py) ·
[Retry timing](../../tests/execution/test_work_provider_retry.py).
