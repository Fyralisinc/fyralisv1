# Fyralis signal types

Catalog-Version: `signal-types-v18`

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

## `rook_fixture.slack.content`

Epistemic-Ceiling: `attributed_report`

The authored body of a synthetic Slack message or edited revision. Preserve the named author, channel, parent and uncertainty; a reported status is not independently verified execution.

## `rook_fixture.standup.content`

Epistemic-Ceiling: `attributed_report`

The selected speaker-attributed excerpt of a synthetic engineering standup. It is not exhaustive attendance or a verbatim full meeting; preserve individual speakers and reported uncertainty.

## `rook_fixture.jira.content`

Epistemic-Ceiling: `attributed_report`

The authored text of a synthetic Jira creation, change or comment event. Only explicitly included fields and statements are available; do not infer unseen structured transitions or global project status.

## `rook_fixture.notion.content`

Epistemic-Ceiling: `attributed_report`

The complete selected authored page body of a synthetic Notion revision. Preserve document scope and effective dates; proposals and reported arrangements do not by themselves establish execution.


## `slack.conversations.message.text`

The text of one Slack message returned by conversations history/replies or an authorized export,
with its captured conversation and source actor context. It establishes what that message reports.
Proposals and described assignments are not automatically enacted decisions; retain the speaker,
uncertainty and scope. Capture time does not establish when its reported events happened.

## `notion.page.blocks`

Rendered blocks and title of one captured Notion page revision, with source editor context where
available. The document may state a policy, plan or decision; preserve the qualifications and
attribution actually present. A current page snapshot is not a reconstruction of past page contents.

## `fireflies.transcript.sentences`

The title, participant metadata and speaker-attributed sentences of one captured Fireflies meeting
transcript. It establishes what the transcript records participants saying; opinions, plans,
commitments and observations retain their speakers and meeting context. A reported commitment does
not prove execution, and an automated transcript may contain transcription errors.

## `web.public.document`

The rendered content of one explicitly selected public web page or repository document at its
captured revision. It records what the publisher publicly stated in that document. Announcements,
roadmaps and forward-looking claims do not prove later execution, and third-party statements retain
their source and uncertainty.

## `jira.issue.snapshot`

One Jira issue snapshot containing its summary, authored description, status/category, optional
priority, reporter and assignee. Structured fields describe this issue at the captured revision;
they are not a global Project status or proof of execution. Description claims retain their
attribution and uncertainty. Reporter/assignee metadata is not authorship proof for every statement.

## `jira.comment.body`

The rendered body of one Jira issue comment with its issue/Project context and source author when
provided. Preserve the comment's claim strength and scope. A missing author remains unknown;
never substitute the importing account or infer authority from visibility alone.

## `local_repository.record.content`

Epistemic-Ceiling: `attributed_report`

Verbatim content of a local repository document, Git metadata record or execution receipt.
Preserve the recorded author, revision, timestamps, scope and provenance limitations. A document
records its claims; Git metadata records a commit; an execution receipt reports its specific run.
A commit or test claim does not establish production deployment, customer adoption or general
correctness. Preserve distinctions between original output and an agent's report of that output.

## `local_session.transcript.content`

Epistemic-Ceiling: `attributed_report`

An explicitly agent-transcribed record of a real user/assistant conversation. Preserve speaker
attribution, exact recorded wording, context and transcription limitations. It is not an independently
captured external message or proof of an external identity. An assistant's summary of user intent is
not a verbatim user declaration; a plan or approval does not establish execution or completion.

## `human_goal_declaration.event.content`

Epistemic-Ceiling: `attributed_report`

An immutable authenticated human Goal declaration or explicit revision recorded by the built-in
v1 Goal declaration API. It records desired outcome text and selected owner, declaring Person and
Object IDs. Preserve this declared intent and attribution; it is not evidence that the outcome has
occurred, a forecast, a promise of execution or authorization for autonomous action.

## `human_goal_clarification.event.content`

Epistemic-Ceiling: `attributed_report`

An immutable authenticated human factual reply recorded by the built-in v1 Goal clarification API,
tied to an assessment, question and Goal version. It records the responder's exact claim, not
independently verified truth. Preserve its attribution and uncertainty. This factual response cannot
declare, revise, close or reopen Goal intent; those acts require their separate authorized channel.


## `human_goal_outcome.event.content`

Epistemic-Ceiling: `attributed_report`

An immutable authenticated human observation or correction about work and its effects, tied to a
prospective Goal expectation. Preserve the original wording, author, event timing and correction
reference. It is an attributed claim, not verified execution, causal proof, a machine capability
rating or revised Goal intent. A correction supersedes the referenced claim only as supported by
its source authority and evidence; it does not erase historical reports or force an assessment.

## `human_goal_decision.event.content`

Epistemic-Ceiling: `attributed_report`

An immutable event recorded atomically with an authorized Decision commit. It names the
authenticated Person, exact question, chosen declared option and related goals. Preserve the
choice and attribution. The choice does not establish execution, goal achievement, causal impact,
or authority beyond the original governed request.

## `human_feedback.event.content`

An authenticated human update, correction or suggestion submitted through Fyralis. It establishes
that the identified author reported or proposed the text. A suggestion is not an approved decision
or revised Goal; quoted reading context is not independently verified evidence. Event dates inside
the report retain their stated scope; the submission timestamp dates authorship only.

## `human_capability_clarification.event.content`

Epistemic-Ceiling: `attributed_report`

An immutable authenticated reply from the named recipient of a capability inquiry. Preserve the
person's exact report, date, quantity, conditions and uncertainty. It may establish a qualified
operating description or a remaining evidence need. It does not verify performance, reserve
capacity, authorize execution, or change Goal intent. Reassess against the original requested
outcome and retain unresolved conditions; an answer is not automatic inquiry resolution.

## `human_demonstration.event.content`

Epistemic-Ceiling: `attributed_report`

An explicitly shared scoped walkthrough, attributed to an authenticated Person, with the raw
source custody, observed steps and artifact versions, narrated rationale and correction lineage.
One demonstration remains one case. Preserve whether a statement describes observed practice,
personal preference, workaround, inference or authorized policy; narration alone does not establish
that policy was authorized. A captured action is not independent confirmation of its effect.
Corrections revise applicability without erasing the earlier trace or becoming universal rules.

## `human_capability_operation.event.content`

Epistemic-Ceiling: `attributed_report`

An authenticated human work-request declaration, scoped commitment, progress/correction report,
or delivery acceptance/rejection tied to exact request terms. Preserve the actor, quantity/unit,
observed versus reported time, reservation references and original evidence. The requester’s
intent applies to this work order, not standing company Goal intent. A planner commitment is
not execution; reported completion is not verification; authorized acceptance is the named
person’s acceptance under the recorded criteria, not independent measurement or causal benefit.
Explicit corrected reports supersede their named report without erasing history. Model
assessments and generated capability descriptions are not original human operational evidence.

## `gmail.message.document`

Epistemic-Ceiling: `attributed_report`

A section of one authorized Gmail message occurrence: captured headers, authored body and marked
quoted material. Preserve the named sender, recipient, date and quotation boundaries. A customer
request is not acceptance; draft or quoted text does not establish that a message was sent or work
completed. Mailbox access is checked independently of this content description.

## `fireflies.analysis.content`

Epistemic-Ceiling: `attributed_report`

Provider-generated meeting analysis tied to an identified transcript revision. It is derived
summary or interpretation, not a participant's verbatim statement, independent corroboration or
proof that a proposed action occurred. Verify important claims against the original transcript.

## `google_calendar.event.snapshot`

Epistemic-Ceiling: `attributed_report`

A captured calendar-event copy with organizer, participant, schedule and authored description.
Preserve the captured response and cancellation state. An invitation, accepted RSVP or scheduled
slot does not establish attendance, a completed meeting, approval or delivered work.

## `google_drive.file.content`

Epistemic-Ceiling: `attributed_report`

Authorized content extracted from a captured Drive file revision, including native documents,
spreadsheets or supported binary formats. Keep the file, section/page and extraction scope. Text
may describe plans, policy, reports or third-party material; preserve its attribution and uncertainty.
Document presence or a stated plan does not establish actual execution.

## `slack.message.authored_content`

Epistemic-Ceiling: `attributed_report`

The authored text of one current native Slack message with its captured author and conversation
context. Preserve reported uncertainty and quotations. A proposed action, mentioned owner or
reported outcome is not independent proof of assignment, acceptance or execution.

## `human_inquiry_answer.event.content`

Epistemic-Ceiling: `attributed_report`

An authenticated person's exact answer or correction to an issued company inquiry. Preserve the
speaker, question, event scope and uncertainty. It is an attributed source claim, not independent
verification, a causal rule, an instruction to execute work or revised company intent.

## `media.derived_source.reading`

Epistemic-Ceiling: `attributed_report`

A fallible machine reading of a captured recording, image or PDF, with original revision,
coverage and source position. It is not verbatim human-authored text or an independent witness.
Transcription confidence does not certify names, numbers, negation, speaker identity or event
scope. Uploader, channel and work context do not locate an incident. Printed bills do not prove
receipt, payment or approval. Inspect the original or seek targeted clarification when a
consequential claim depends on ambiguous speech or pixels; never silently repair it from context.

## `staff_workflow_record.document.reconciliation`

Epistemic-Ceiling: `attributed_report`

A workflow reconciliation against accepted company records. Preserve its exact originals,
matched rows and coverage. A missing input leaves the corresponding value unknown.

## `staff_role_directory.document.responsibilities`

Epistemic-Ceiling: `attributed_report`

A reviewed directory of employee responsibilities. It identifies who maintains a record.
It does not certify a shipment, payment or other event.

## `workspace.artifact.custody`

Epistemic-Ceiling: `attributed_report`

An exact workspace artifact occurrence with a resource, logical revision, and byte digest.
It establishes what the workspace captured. Use separately admitted records to verify the
file's contents or a business event.

## `workspace.directory.entry`

Epistemic-Ceiling: `attributed_report`

A reviewed association between a workspace name and its resource. It establishes the
recorded workspace identity. It does not describe the contents of the workspace.
