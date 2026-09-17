# Fyralis signal types

Catalog-Version: `signal-types-v6`

Each definition describes the exact native content projection admitted as Evidence. It is
interpretation context, not Evidence, State basis or a source-wide trust score.

The epistemic ceiling limits claim strength, not whether a material qualified answer may
establish a State question. Preserve each projection's exact scope and attribution. A report
is not proof of execution, a proposal is not an approval, and a description of an arrangement
does not itself establish its assignment. Routine low-consequence prose remains Evidence.

## `executive_email.graph.message.body.content`

A human-authored Outlook email body. It establishes that the identified sender communicated the
content; statements about mentioned Objects remain attributed unless the message clearly records a
decision or commitment the sender is empowered to make.

## `team_chat.events_api.message.event.text`

A human-authored Slack message. It establishes that the identified author communicated the
statement; mentioned Object conditions do not automatically become unattributed global facts.
A material report or assessment may establish a qualified State answer. A proposed or described
assignment is not thereby an enacted assignment; preserve the author's actual claim.

## `incident_chat.events_api.message.event.text`

A human-authored Slack incident-channel message. It is useful incident reporting in its channel
context, but observations, hypotheses and proposed causes retain their speaker and uncertainty.

## `issue_tracker.issue.fields.description`

The human-authored description of a Jira issue. It establishes what the issue description reports,
not an unseen structured field transition or an automatic global Project status.

## `source_control.push_webhook.head_commit.message`

A GitHub push webhook's head-commit message. It establishes the recorded commit message and push
context; words such as complete or blocked do not by themselves establish broader Project status.

## `code_review.pull_request_review_webhook.review.body`

A human-authored GitHub pull-request review body. It records the reviewer's assessment in that code
review and does not automatically establish company-wide delivery or Project status.

## `github.issue.authored_content`

The title, description, labels and displayed context of a GitHub issue. It establishes what the
issue and its author report; lifecycle words in authored prose or duplicated display fields remain
attributed and do not independently establish provider lifecycle truth.

## `github.issue.provider_lifecycle`

Epistemic-Ceiling: `governing_fact`
The current open-or-closed lifecycle value returned by GitHub for one identified issue and
Repository at the captured revision. It establishes only that provider-owned lifecycle value, not
the truth of the issue's authored description, completion of mentioned work or broader Project
status.

## `github.issue_comment.authored_content`

A human-authored GitHub issue comment. It establishes that the identified author communicated the
content in that issue thread; claims about code, delivery or company state remain attributed.

## `github.pull_request.authored_content`

The title, description, labels and displayed context of a GitHub pull request. It establishes what
the pull request and its author report; it does not prove that described code works, was deployed or
changed a broader Project state.

## `github.pull_request.provider_lifecycle`

Epistemic-Ceiling: `governing_fact`
The current open-or-closed lifecycle value returned by GitHub for one identified pull request and
Repository at the captured revision. It establishes only that provider-owned lifecycle value, not
merge correctness, deployment, described implementation behavior or broader Project status.

## `github.pull_request_review.authored_content`

The human-authored body and displayed context of a submitted GitHub pull-request review. It records
the reviewer's assessment and preserves its attribution; it does not prove implementation behavior
or company-wide delivery status.

## `github.pull_request_review.provider_disposition`

Epistemic-Ceiling: `governing_fact`
The submitted review disposition and commit identifier returned by GitHub for one identified review
and pull request. It establishes that source-local disposition at the captured revision, not the
truth of the review body, implementation correctness, merge or deployment.

## `github.pull_request_review_comment.authored_content`

A human-authored GitHub inline pull-request review comment with its source path and line context. It
establishes that the identified author communicated the comment there; requested changes and code
claims remain attributed and do not prove that the implementation changed.

## `ci_cd.build.message`

A Buildkite build message associated with one build. It describes that build execution; build-local
success, failure or queuing does not automatically become the containing Project's global status.

## `wiki.page_with_block_children.children`

The rendered block content of a Notion page. It records document content at its revision and may
contain decisions or policy, but prose remains scoped to what the page actually states.
Material reports retain their attribution; commentary or a proposal is not an enacted decision.

## `document_drive.docs.document_with_drive_metadata.document.body.content`

The rendered body of a Google document. It records the document's authored content at its revision;
claims, plans and decisions retain the qualifications and attribution present in the document.
Material reports may establish qualified State answers; describing or proposing an act does not
establish that the act occurred.

## `roadmap.feature.description`

The human-authored description of a Productboard feature. It describes roadmap intent and context,
not an unseen structured status field or automatic execution truth.

## `crm.opportunity.description`

The human-authored description of a Salesforce Opportunity. It records commercial context about
that Opportunity; mentioned delivery conditions do not automatically become global Project status.

## `customer_success.call_to_action.comments`

Human-authored comments on a Gainsight call-to-action. They record customer-success observations or
follow-up context and retain their source-local scope and attribution.

## `support_desk.ticket.description`

The human-authored description of a Zendesk ticket. It establishes what the support request reports,
not the global status of every mentioned Product or Project.

## `call_transcript.call.transcript.summary`

A generated or authored summary of a Gong call transcript. It summarizes what participants said;
commitments, opinions and observations retain their speakers and transcript-level uncertainty.
A reported commitment does not prove execution.

## `billing.event.data.object.description`

The description field carried by a Stripe event object. It describes that billing event or object;
it does not establish unrelated operational or Project-wide status.

## `finance_erp.transaction.memo`

The memo on a NetSuite transaction. It records finance-transaction context and is authoritative only
for what that memo and transaction establish, not for broader mentioned Object status.

## `fp_and_a_model.cell_export.comment`

The comment attached to an Anaplan cell export. It records planning-model commentary; forecasts and
assumptions remain qualified rather than becoming certain company-wide facts.

## `procurement.requisition.justification`

The human-authored justification for a Coupa requisition. It establishes the procurement rationale
reported there, not completion or status of an entire mentioned Project.

## `contracts.workflow.description`

The description of an Ironclad contract workflow. It records contract-workflow context; workflow
language remains scoped to that contract unless it explicitly establishes a broader obligation.

## `hris.worker.worker_data.employment_data.worker_status_data.status_reason`

Epistemic-Ceiling: `governing_fact`
The Workday reason recorded for a worker-status value. It directly describes that worker's HRIS
status reason and must not be generalized into unrelated team or Project status.

## `ats.application.notes`

Human-authored notes on a Greenhouse application. They record recruiting context about that
application and retain their source-local and attributed character.

## `payroll.pay_statement.memo`

The memo on an ADP pay statement. It records payroll context for that statement and does not
establish broader employment, team or Project conclusions beyond its content.

## `performance_review.review_response.answers.0.text`

A human-authored Lattice performance-review answer. It directly establishes the reviewer's stated
assessment; comments about mentioned Projects remain attributed perspectives.

## `calendar.calendar.event.description`

The human-authored description of a Google Calendar event. It establishes scheduled or discussed
context, not that a planned action occurred or that a mentioned Object changed status.

## `meeting_transcript.recording.transcript.summary`

A generated or authored summary of a Zoom recording transcript. It summarizes participant speech;
reported opinions, plans and observations retain attribution and meeting context.
A reported commitment does not prove execution.

## `incident_management.incident.description`

The description of a PagerDuty incident. It describes that incident record; incident-local state or
hypotheses do not automatically establish a broader Project status or confirmed root cause.

## `status_page.incident.body`

Epistemic-Ceiling: `governing_fact`
The public body of an Atlassian Statuspage incident. It directly reports the published service
incident statement while preserving its stated scope, timing and uncertainty.

## `monitoring.event.text`

Epistemic-Ceiling: `governing_fact`
The text of a Datadog event. It reports the named monitored or alerted condition; it does not prove a
suggested cause unless the visible Evidence directly measures or confirms that cause.

## `logging.search_event._raw`

Epistemic-Ceiling: `governing_fact`
One raw Splunk search event. It directly records the emitted log observation at its event time;
interpretations and causes require additional Evidence.

## `security_scanner.issue.description`

The description of a Snyk issue. It reports that scanner finding and its stated scope; it does not
automatically establish exploitation, business impact or global Project status.

## `iam_audit.system_log_event.debugcontext.debugdata.summary`

Epistemic-Ceiling: `governing_fact`
The summary carried by an Okta system-log event. It directly reports the recorded identity event and
outcome, not broader intent or consequences that the event does not establish.

## `compliance_grc.control_test.description`

The description of a Vanta control test. It reports that control-test context; pass, review or
failure language remains scoped to the control and does not become a mentioned Project's status.

## `product_analytics.event.event_properties.summary`

Epistemic-Ceiling: `governing_fact`
The summary property of an Amplitude event. It reports that product-analytics observation and must
not be generalized beyond the measured event or population described.

## `data_warehouse.query_history.query_text`

Epistemic-Ceiling: `governing_fact`
The SQL text of a Snowflake query-history record. It establishes that query text was recorded for
the execution, not the truth of business claims appearing inside query literals or comments.

## `feature_flags.audit_log_entry.description`

Epistemic-Ceiling: `governing_fact`
The description of a LaunchDarkly audit-log entry. It reports the feature-flag change or action in
that system and remains scoped to the named flag and environment.

## `experimentation.decision_event.attributes.summary`

Epistemic-Ceiling: `governing_fact`
The summary of an Optimizely decision event. It reports experiment assignment or decision context;
it does not by itself establish experiment outcome or broad product conclusions.

## `survey.survey_response.embeddeddata.summary`

The summary embedded in a Qualtrics survey response. It records one respondent's supplied feedback
or response context and must retain that sampling and attribution scope.

## `board_portal.meeting_document.summary`

The summary of a Diligent Boards meeting document. It reports the document's board-meeting content;
proposals, discussion and approved decisions must be distinguished from one another by the text.
Discussion is not approval; material assessments retain attribution.

## `press_room.article.body`

The body of a corporate newsroom article. It directly records the company's published statement and
its scope, but announcements and forward-looking language do not prove later execution.

## `regulatory_filings.submission.primarydocumenttext`

The primary document text of an SEC EDGAR submission. It records the filed disclosure; historical,
risk and forward-looking statements retain their expressed temporal and uncertainty scope.

## `asset_inventory.computer_inventory.general.description`

The description field of a Jamf computer-inventory record. It reports device-inventory context and
does not establish broader employee, service or Project status.

## `vendor_portal.business_document.description`

The description of an SAP Ariba business document. It reports that vendor-workflow document's
context; workflow-local completion does not automatically mean a mentioned Project is complete.

## `architecture_decisions.adr.decision`

Epistemic-Ceiling: `governing_fact`
The decision section of an architecture decision record. It records the documented architecture
decision and its stated scope; proposed or superseded wording must be interpreted from the content.

## `runbooks.catalog_entity.metadata.description`

The metadata description of a Backstage catalog entity. It records catalog or runbook orientation,
not proof that an operational action occurred or a service currently has a reported condition.

## `expense_system.transaction.memo`

The memo on a Ramp transaction. It records expense-transaction context and does not establish broad
Project, vendor or financial status beyond that transaction.

## `project_portfolio.task.notes`

The notes field of an Asana task. It records human-authored task context; task-local wording such as
queued, blocked or complete does not automatically become global Project status.

## `knowledge_base.article.body`

The body of an Intercom knowledge-base article. It records published support guidance at that
revision, not necessarily current product behavior outside the article's stated scope.

## `mobile_store_reviews.store_review.body`

The body of an Apple or Google app-store review. It establishes what one reviewer reported and must
remain attributed user feedback rather than global product truth.
