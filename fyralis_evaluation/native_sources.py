"""Provider-shaped synthetic deliveries and their trusted evaluation adapters.

The payloads in this module intentionally model the useful subset of a provider's
native API, webhook, or export object.  They are not vendor SDK replacements.  The
delivery envelope carries connector-owned cursor and access metadata; all semantic
content, native identity, author, and source timestamps are read back from the raw
payload by a versioned source profile before Evidence can be admitted.
"""

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, cast

from pydantic import Field, JsonValue, model_validator

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    native_signal_type_key,
    signal_type_description,
)
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId
from fyralis.objects import DirectoryIdentity, IdentityValidationError, Mention

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class NativeSchemaFidelity(StrEnum):
    """How strongly a synthetic profile is tied to a public provider contract."""

    OFFICIAL_API = "official_api"
    REPRESENTATIVE_EXPORT = "representative_export"


class NativeContentEncoding(StrEnum):
    """How a profile reconstructs the canonical Evidence body from native fields."""

    SCALAR = "scalar"
    NOTION_BLOCKS = "notion_blocks"
    GOOGLE_DOCS_ELEMENTS = "google_docs_elements"


class NativeSourceProfile(Contract):
    source_key: NonEmpty
    provider_name: NonEmpty
    object_type: NonEmpty
    schema_version: NonEmpty
    fidelity: NativeSchemaFidelity
    reference_url: NonEmpty
    native_id_path: NonEmpty
    content_path: NonEmpty
    author_path: NonEmpty
    created_at_path: NonEmpty
    updated_at_path: NonEmpty
    required_paths: tuple[NonEmpty, ...]
    locator_template: NonEmpty
    content_encoding: NativeContentEncoding = NativeContentEncoding.SCALAR


class NativeSignalIntent(Contract):
    company_id: NonEmpty
    signal_id: NonEmpty
    source_key: NonEmpty
    source_instance_id: SourceInstanceId
    source_item_key: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    evidence_kind: EvidenceKind
    occurred_at: datetime
    arrived_at: datetime
    required_compartments: tuple[NonEmpty, ...] = ()
    author_id: NonEmpty
    content: NonEmpty
    entity_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    duplicate_of: str | None = None
    supersedes_signal_id: str | None = None
    attributes: tuple[tuple[NonEmpty, str], ...] = ()


class NativeSourceRecord(Contract):
    """One raw provider record plus the trusted connector delivery envelope."""

    company_id: NonEmpty
    delivery_id: NonEmpty
    source_key: NonEmpty
    source_instance_id: SourceInstanceId
    source_item_key: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    evidence_kind: EvidenceKind
    arrived_at: datetime
    required_compartments: tuple[NonEmpty, ...] = ()
    duplicate_of_delivery_id: str | None = None
    supersedes_delivery_id: str | None = None
    normalization_attributes: tuple[tuple[NonEmpty, str], ...] = ()
    profile_version: NonEmpty
    object_type: NonEmpty
    payload: dict[str, JsonValue]
    payload_digest: Digest

    @model_validator(mode="after")
    def valid_payload(self) -> "NativeSourceRecord":
        expected = native_payload_digest(self.payload)
        if self.payload_digest != expected:
            raise ValueError("native payload digest does not match its provider record")
        return self

    def provider_view(self) -> dict[str, JsonValue]:
        """The exact raw object that a simulated connector receives."""

        return self.payload


def _profile(
    source_key: str,
    provider_name: str,
    object_type: str,
    native_id_path: str,
    content_path: str,
    author_path: str,
    created_at_path: str,
    updated_at_path: str,
    required_paths: tuple[str, ...],
    locator_template: str,
    reference_url: str,
    fidelity: NativeSchemaFidelity = NativeSchemaFidelity.OFFICIAL_API,
    content_encoding: NativeContentEncoding = NativeContentEncoding.SCALAR,
    schema_version: str = "2026-08-eval-v1",
) -> NativeSourceProfile:
    return NativeSourceProfile(
        source_key=source_key,
        provider_name=provider_name,
        object_type=object_type,
        schema_version=schema_version,
        fidelity=fidelity,
        reference_url=reference_url,
        native_id_path=native_id_path,
        content_path=content_path,
        author_path=author_path,
        created_at_path=created_at_path,
        updated_at_path=updated_at_path,
        required_paths=required_paths,
        locator_template=locator_template,
        content_encoding=content_encoding,
    )


_REP = NativeSchemaFidelity.REPRESENTATIVE_EXPORT

_PROFILES = (
    _profile(
        "executive_email",
        "Microsoft 365 Outlook",
        "graph.message",
        "id",
        "body.content",
        "from.emailAddress.address",
        "sentDateTime",
        "lastModifiedDateTime",
        ("conversationId", "internetMessageId", "subject", "toRecipients", "body.content"),
        "https://outlook.office.com/mail/id/{native_id}",
        "https://learn.microsoft.com/en-us/graph/api/resources/message",
    ),
    _profile(
        "team_chat",
        "Slack",
        "events_api.message",
        "event.client_msg_id",
        "event.text",
        "event.user",
        "event.event_ts",
        "event.event_ts",
        ("team_id", "event.channel", "event.ts", "event.blocks", "event.text"),
        "https://app.slack.com/client/{company_id}/{native_id}",
        "https://api.slack.com/events/message",
    ),
    _profile(
        "incident_chat",
        "Slack incident channels",
        "events_api.message",
        "event.client_msg_id",
        "event.text",
        "event.user",
        "event.event_ts",
        "event.event_ts",
        ("team_id", "event.channel", "event.thread_ts", "event.channel_type", "event.text"),
        "https://app.slack.com/client/{company_id}/{native_id}",
        "https://api.slack.com/events/message",
    ),
    _profile(
        "issue_tracker",
        "Jira",
        "issue",
        "key",
        "fields.description",
        "fields.reporter.accountId",
        "fields.created",
        "fields.updated",
        (
            "id",
            "key",
            "fields.summary",
            "fields.status.name",
            "fields.project.key",
            "changelog.histories",
        ),
        "https://jira.example/browse/{native_id}",
        "https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/",
    ),
    _profile(
        "source_control",
        "GitHub",
        "push_webhook",
        "head_commit.id",
        "head_commit.message",
        "pusher.name",
        "head_commit.timestamp",
        "head_commit.timestamp",
        ("ref", "before", "after", "repository.full_name", "commits"),
        "https://github.example/commit/{native_id}",
        "https://docs.github.com/en/webhooks/webhook-events-and-payloads#push",
    ),
    _profile(
        "code_review",
        "GitHub pull requests",
        "pull_request_review_webhook",
        "review.id",
        "review.body",
        "review.user.login",
        "review.submitted_at",
        "pull_request.updated_at",
        ("action", "number", "pull_request.head.sha", "pull_request.base.ref", "review.state"),
        "https://github.example/pull/{native_id}",
        "https://docs.github.com/en/webhooks/webhook-events-and-payloads#pull_request_review",
    ),
    _profile(
        "ci_cd",
        "Buildkite",
        "build",
        "id",
        "message",
        "creator.id",
        "created_at",
        "finished_at",
        ("number", "state", "branch", "commit", "pipeline.slug", "jobs"),
        "https://buildkite.example/builds/{native_id}",
        "https://buildkite.com/docs/apis/rest-api/builds",
    ),
    _profile(
        "wiki",
        "Notion",
        "page_with_block_children",
        "id",
        "children",
        "last_edited_by.id",
        "created_time",
        "last_edited_time",
        (
            "object",
            "parent.database_id",
            "properties.title.title",
            "properties.status.select.name",
            "children",
            "url",
        ),
        "https://notion.so/{native_id}",
        "https://developers.notion.com/reference/get-block-children",
        _REP,
        NativeContentEncoding.NOTION_BLOCKS,
        "2026-08-eval-v2",
    ),
    _profile(
        "document_drive",
        "Google Docs + Drive",
        "docs.document_with_drive_metadata",
        "document.documentId",
        "document.body.content",
        "driveFile.owners.0.permissionId",
        "driveFile.createdTime",
        "driveFile.modifiedTime",
        (
            "document.title",
            "document.revisionId",
            "document.body.content",
            "driveFile.mimeType",
            "driveFile.parents",
            "driveFile.permissions",
            "driveFile.webViewLink",
        ),
        "https://docs.google.com/document/d/{native_id}/edit",
        "https://developers.google.com/docs/api/reference/rest/v1/documents",
        _REP,
        NativeContentEncoding.GOOGLE_DOCS_ELEMENTS,
        "2026-08-eval-v2",
    ),
    _profile(
        "roadmap",
        "Productboard",
        "feature",
        "id",
        "description",
        "owner.email",
        "createdAt",
        "updatedAt",
        ("name", "status.name", "timeframe.startDate", "links", "relationships"),
        "https://productboard.example/features/{native_id}",
        "https://developer.productboard.com/reference/getfeature",
        _REP,
    ),
    _profile(
        "crm",
        "Salesforce",
        "Opportunity",
        "Id",
        "Description",
        "OwnerId",
        "CreatedDate",
        "LastModifiedDate",
        (
            "attributes.type",
            "AccountId",
            "Name",
            "StageName",
            "Amount",
            "CloseDate",
            "ForecastCategoryName",
        ),
        "https://salesforce.example/Opportunity/{native_id}",
        "https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_opportunity.htm",
    ),
    _profile(
        "customer_success",
        "Gainsight",
        "call_to_action",
        "id",
        "comments",
        "ownerId",
        "createdAt",
        "updatedAt",
        ("companyId", "name", "type", "status", "priority", "dueDate"),
        "https://gainsight.example/cta/{native_id}",
        "https://support.gainsight.com/gainsight_nxt/API_and_Developer_Docs",
        _REP,
    ),
    _profile(
        "support_desk",
        "Zendesk",
        "ticket",
        "id",
        "description",
        "submitter_id",
        "created_at",
        "updated_at",
        (
            "subject",
            "priority",
            "status",
            "requester_id",
            "assignee_id",
            "organization_id",
            "comments",
        ),
        "https://zendesk.example/agent/tickets/{native_id}",
        "https://developer.zendesk.com/api-reference/ticketing/tickets/tickets/",
    ),
    _profile(
        "call_transcript",
        "Gong",
        "call",
        "id",
        "transcript.summary",
        "primaryUserId",
        "started",
        "updated",
        ("title", "duration", "participants", "media", "transcript.sentences"),
        "https://gong.example/call/{native_id}",
        "https://gong.app.gong.io/settings/api/documentation",
        _REP,
    ),
    _profile(
        "billing",
        "Stripe",
        "event",
        "id",
        "data.object.description",
        "request.id",
        "created",
        "created",
        (
            "object",
            "type",
            "livemode",
            "data.object.customer",
            "data.object.status",
            "data.object.amount_due",
            "data.object.lines",
        ),
        "https://dashboard.stripe.com/events/{native_id}",
        "https://docs.stripe.com/api/events/object",
    ),
    _profile(
        "finance_erp",
        "NetSuite",
        "transaction",
        "internalId",
        "memo",
        "lastModifiedBy",
        "createdDate",
        "lastModifiedDate",
        (
            "recordType",
            "tranId",
            "entity.id",
            "subsidiary.id",
            "postingPeriod",
            "total",
            "itemList",
        ),
        "https://netsuite.example/transaction/{native_id}",
        "https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_1540391670.html",
        _REP,
    ),
    _profile(
        "fp_and_a_model",
        "Anaplan",
        "cell_export",
        "cellId",
        "comment",
        "changedBy",
        "createdAt",
        "lastModified",
        (
            "workspaceId",
            "modelId",
            "moduleId",
            "lineItemId",
            "version",
            "timePeriod",
            "dimensions",
            "value",
        ),
        "https://anaplan.example/cell/{native_id}",
        "https://help.anaplan.com/integration-api-v2-0-259c3b19-9b31-47b9-b651-3cc8638de4e5",
        _REP,
    ),
    _profile(
        "procurement",
        "Coupa",
        "requisition",
        "id",
        "justification",
        "requested_by.login",
        "created_at",
        "updated_at",
        (
            "status",
            "department.name",
            "supplier.name",
            "total",
            "currency.code",
            "requisition_lines",
            "approvals",
        ),
        "https://coupa.example/requisition/{native_id}",
        "https://compass.coupa.com/en-us/products/product-documentation/integration-technical-documentation/the-coupa-core-api",
        _REP,
    ),
    _profile(
        "contracts",
        "Ironclad",
        "workflow",
        "id",
        "description",
        "owner.email",
        "created_at",
        "updated_at",
        (
            "type",
            "status",
            "title",
            "counterparty.name",
            "effective_date",
            "expiration_date",
            "versions",
        ),
        "https://ironclad.example/workflows/{native_id}",
        "https://developer.ironcladapp.com/reference",
        _REP,
    ),
    _profile(
        "hris",
        "Workday",
        "worker",
        "Worker_Reference.ID",
        "Worker_Data.Employment_Data.Worker_Status_Data.Status_Reason",
        "Worker_Data.Employment_Data.Worker_ID",
        "Worker_Data.Employment_Data.Original_Hire_Date",
        "Worker_Data.effective_date",
        (
            "Worker_Data.Personal_Data.Name_Data",
            "Worker_Data.Position_Data",
            "Worker_Data.Organization_Data",
        ),
        "https://workday.example/worker/{native_id}",
        "https://community.workday.com/sites/default/files/file-hosting/productionapi/Human_Resources/v44.0/Human_Resources.html",
        _REP,
    ),
    _profile(
        "ats",
        "Greenhouse",
        "application",
        "id",
        "notes",
        "credited_to.id",
        "created_at",
        "updated_at",
        ("candidate_id", "jobs", "status", "current_stage.id", "answers"),
        "https://greenhouse.example/applications/{native_id}",
        "https://developers.greenhouse.io/harvest.html#get-list-applications",
    ),
    _profile(
        "payroll",
        "ADP",
        "pay_statement",
        "associateOID",
        "memo",
        "payrollFileNumber",
        "payPeriod.startDate",
        "payDate",
        ("payPeriod.endDate", "grossPay.amountValue", "netPay.amountValue", "taxes", "deductions"),
        "https://adp.example/pay-statements/{native_id}",
        "https://developers.adp.com/articles/api/payroll",
        _REP,
    ),
    _profile(
        "performance_review",
        "Lattice",
        "review_response",
        "id",
        "answers.0.text",
        "reviewer_id",
        "created_at",
        "submitted_at",
        ("cycle_id", "reviewee_id", "status", "ratings", "answers"),
        "https://lattice.example/reviews/{native_id}",
        "https://developers.lattice.com/",
        _REP,
    ),
    _profile(
        "calendar",
        "Google Calendar",
        "calendar.event",
        "id",
        "description",
        "organizer.email",
        "created",
        "updated",
        (
            "kind",
            "status",
            "summary",
            "start.dateTime",
            "end.dateTime",
            "attendees",
            "conferenceData",
        ),
        "https://calendar.google.com/event?eid={native_id}",
        "https://developers.google.com/workspace/calendar/api/v3/reference/events",
    ),
    _profile(
        "meeting_transcript",
        "Zoom",
        "recording",
        "uuid",
        "transcript.summary",
        "host_id",
        "start_time",
        "last_modified_time",
        ("id", "topic", "duration", "participants", "recording_files", "transcript.segments"),
        "https://zoom.example/recording/{native_id}",
        "https://developers.zoom.us/docs/api/rest/reference/zoom-api/methods/#operation/recordingGet",
        _REP,
    ),
    _profile(
        "incident_management",
        "PagerDuty",
        "incident",
        "id",
        "description",
        "assignments.0.assignee.id",
        "created_at",
        "last_status_change_at",
        (
            "incident_number",
            "status",
            "title",
            "urgency",
            "service.id",
            "acknowledgements",
            "escalation_policy.id",
        ),
        "https://pagerduty.example/incidents/{native_id}",
        "https://developer.pagerduty.com/api-reference/9d0b4b12e36f9-list-incidents",
    ),
    _profile(
        "status_page",
        "Atlassian Statuspage",
        "incident",
        "id",
        "body",
        "incident_updates.0.author_id",
        "created_at",
        "updated_at",
        ("name", "status", "impact", "components", "incident_updates", "shortlink"),
        "https://status.example/incidents/{native_id}",
        "https://developer.statuspage.io/",
    ),
    _profile(
        "monitoring",
        "Datadog",
        "event",
        "id",
        "text",
        "user",
        "date_happened",
        "date_happened",
        ("monitor_id", "type", "title", "alert_type", "priority", "tags", "aggregation_key"),
        "https://app.datadoghq.com/event/event?id={native_id}",
        "https://docs.datadoghq.com/api/latest/events/",
    ),
    _profile(
        "logging",
        "Splunk",
        "search_event",
        "event_id",
        "_raw",
        "user",
        "_time",
        "_time",
        ("host", "source", "sourcetype", "index", "event", "fields"),
        "https://splunk.example/search?event={native_id}",
        "https://docs.splunk.com/Documentation/Splunk/latest/RESTREF/RESTsearch",
        _REP,
    ),
    _profile(
        "security_scanner",
        "Snyk",
        "issue",
        "id",
        "description",
        "project.owner",
        "introducedDate",
        "updatedAt",
        (
            "issueType",
            "severity",
            "title",
            "packageName",
            "version",
            "exploitMaturity",
            "isPatchable",
            "status",
        ),
        "https://app.snyk.io/issue/{native_id}",
        "https://docs.snyk.io/snyk-api/reference/issues",
    ),
    _profile(
        "iam_audit",
        "Okta",
        "system_log_event",
        "uuid",
        "debugContext.debugData.summary",
        "actor.id",
        "published",
        "published",
        ("eventType", "severity", "client", "outcome.result", "target", "transaction.id"),
        "https://okta.example/system-log/{native_id}",
        "https://developer.okta.com/docs/reference/api/system-log/",
    ),
    _profile(
        "compliance_grc",
        "Vanta",
        "control_test",
        "id",
        "description",
        "owner.id",
        "created_at",
        "last_updated",
        ("name", "status", "integration.name", "resource.id", "category", "remediation"),
        "https://vanta.example/tests/{native_id}",
        "https://developer.vanta.com/reference/introduction",
        _REP,
    ),
    _profile(
        "product_analytics",
        "Amplitude",
        "event",
        "insert_id",
        "event_properties.summary",
        "user_id",
        "time",
        "time",
        (
            "event_type",
            "device_id",
            "event_properties",
            "user_properties",
            "session_id",
            "platform",
        ),
        "https://analytics.amplitude.com/event/{native_id}",
        "https://amplitude.com/docs/apis/analytics/http-v2",
    ),
    _profile(
        "data_warehouse",
        "Snowflake",
        "query_history",
        "query_id",
        "query_text",
        "user_name",
        "start_time",
        "end_time",
        (
            "database_name",
            "schema_name",
            "warehouse_name",
            "role_name",
            "execution_status",
            "rows_produced",
            "bytes_scanned",
            "query_tag",
        ),
        "https://app.snowflake.com/query/{native_id}",
        "https://docs.snowflake.com/en/sql-reference/functions/query_history",
    ),
    _profile(
        "feature_flags",
        "LaunchDarkly",
        "audit_log_entry",
        "_id",
        "description",
        "member._id",
        "date",
        "date",
        ("kind", "name", "target", "resources", "accesses", "action"),
        "https://app.launchdarkly.com/audit/{native_id}",
        "https://launchdarkly.com/docs/api/audit-log",
    ),
    _profile(
        "experimentation",
        "Optimizely",
        "decision_event",
        "event_id",
        "attributes.summary",
        "user_id",
        "timestamp",
        "timestamp",
        ("experiment_id", "variation_id", "attributes", "decisions", "metrics"),
        "https://optimizely.example/events/{native_id}",
        "https://docs.developers.optimizely.com/web-experimentation/reference/event-api",
        _REP,
    ),
    _profile(
        "survey",
        "Qualtrics",
        "survey_response",
        "responseId",
        "embeddedData.summary",
        "embeddedData.owner",
        "startDate",
        "endDate",
        (
            "values",
            "labels",
            "status",
            "duration",
            "finished",
            "distributionChannel",
            "userLanguage",
        ),
        "https://qualtrics.example/responses/{native_id}",
        "https://api.qualtrics.com/",
        _REP,
    ),
    _profile(
        "board_portal",
        "Diligent Boards",
        "meeting_document",
        "id",
        "summary",
        "owner.id",
        "published_at",
        "updated_at",
        ("meeting_id", "document_type", "title", "version", "access", "agenda_items"),
        "https://boards.example/documents/{native_id}",
        "https://www.diligent.com/resources",
        _REP,
    ),
    _profile(
        "press_room",
        "Corporate newsroom",
        "article",
        "id",
        "body",
        "authors.0.id",
        "published_at",
        "updated_at",
        ("slug", "headline", "dek", "authors", "tags", "status", "canonical_url"),
        "https://news.example/articles/{native_id}",
        "https://schema.org/NewsArticle",
        _REP,
    ),
    _profile(
        "regulatory_filings",
        "SEC EDGAR",
        "submission",
        "accessionNumber",
        "primaryDocumentText",
        "entity.cik",
        "acceptanceDateTime",
        "acceptanceDateTime",
        ("filingDate", "reportDate", "form", "primaryDocument", "items", "entity.name"),
        "https://www.sec.gov/Archives/edgar/data/{native_id}",
        "https://www.sec.gov/edgar/sec-api-documentation",
    ),
    _profile(
        "asset_inventory",
        "Jamf",
        "computer_inventory",
        "id",
        "general.description",
        "userAndLocation.username",
        "general.reportDate",
        "general.lastContactTime",
        (
            "general.name",
            "general.serialNumber",
            "general.udid",
            "hardware",
            "operatingSystem",
            "security",
        ),
        "https://jamf.example/computers/{native_id}",
        "https://developer.jamf.com/jamf-pro/reference/get_v1-computers-inventory-detail",
    ),
    _profile(
        "vendor_portal",
        "SAP Ariba",
        "business_document",
        "documentNumber",
        "description",
        "buyer.id",
        "created",
        "updated",
        ("documentType", "status", "supplier.id", "amount", "currency", "lineItems"),
        "https://ariba.example/documents/{native_id}",
        "https://help.sap.com/docs/business-network-for-trading-partners",
        _REP,
    ),
    _profile(
        "architecture_decisions",
        "Architecture decision repository",
        "adr",
        "id",
        "decision",
        "authors.0",
        "created",
        "updated",
        ("path", "title", "status", "context", "consequences", "links", "commit_sha"),
        "https://github.example/adrs/{native_id}",
        "https://adr.github.io/",
        _REP,
    ),
    _profile(
        "runbooks",
        "Backstage",
        "catalog_entity",
        "metadata.uid",
        "metadata.description",
        "spec.owner",
        "metadata.createdAt",
        "metadata.updatedAt",
        (
            "apiVersion",
            "kind",
            "metadata.name",
            "metadata.namespace",
            "metadata.annotations",
            "spec.system",
            "spec.lifecycle",
            "spec.steps",
            "relations",
        ),
        "https://backstage.example/catalog/default/component/{native_id}",
        "https://backstage.io/docs/features/software-catalog/descriptor-format",
    ),
    _profile(
        "expense_system",
        "Ramp",
        "transaction",
        "id",
        "memo",
        "cardholder.id",
        "spent_at",
        "updated_at",
        (
            "merchant.name",
            "amount",
            "currency",
            "state",
            "category",
            "receipts",
            "accounting_category",
        ),
        "https://ramp.example/transactions/{native_id}",
        "https://docs.ramp.com/developer-api/v1/reference/rest/transactions",
    ),
    _profile(
        "project_portfolio",
        "Asana",
        "task",
        "gid",
        "notes",
        "assignee.gid",
        "created_at",
        "modified_at",
        (
            "resource_type",
            "name",
            "completed",
            "projects",
            "memberships",
            "custom_fields",
            "due_on",
            "dependencies",
        ),
        "https://app.asana.com/0/0/{native_id}",
        "https://developers.asana.com/reference/tasks",
    ),
    _profile(
        "knowledge_base",
        "Intercom",
        "article",
        "id",
        "body",
        "author_id",
        "created_at",
        "updated_at",
        ("type", "title", "description", "state", "parent_id", "tags"),
        "https://intercom.example/articles/{native_id}",
        "https://developers.intercom.com/docs/references/rest-api/api.intercom.io/Articles/article/",
    ),
    _profile(
        "mobile_store_reviews",
        "Apple and Google app stores",
        "store_review",
        "id",
        "body",
        "reviewer_nickname",
        "created_at",
        "updated_at",
        ("app_id", "rating", "title", "app_version", "territory", "developer_response"),
        "https://appstore.example/reviews/{native_id}",
        "https://developer.apple.com/documentation/appstoreconnectapi/customer-reviews",
        _REP,
    ),
)

_PROFILE_BY_KEY = {item.source_key: item for item in _PROFILES}
if len(_PROFILE_BY_KEY) != len(_PROFILES):
    raise RuntimeError("native source profile keys must be unique")


def native_source_profiles() -> tuple[NativeSourceProfile, ...]:
    return _PROFILES


def native_source_profile(source_key: str) -> NativeSourceProfile:
    try:
        return _PROFILE_BY_KEY[source_key]
    except KeyError as error:
        raise ValueError(f"unknown native source profile: {source_key}") from error


def native_payload_digest(payload: dict[str, JsonValue]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def emit_native_record(
    intent: NativeSignalIntent,
    prior_records: dict[str, NativeSourceRecord],
) -> NativeSourceRecord:
    profile = native_source_profile(intent.source_key)
    if intent.duplicate_of is not None:
        original = prior_records.get(intent.duplicate_of)
        if original is None:
            raise ValueError("native duplicate references an unavailable delivery")
        if original.source_key != intent.source_key:
            raise ValueError("native duplicate crosses source profiles")
        payload = original.payload
    else:
        payload = _native_payload(intent)
    _validate_required_paths(profile, payload)
    return NativeSourceRecord(
        company_id=intent.company_id,
        delivery_id=intent.signal_id,
        source_key=intent.source_key,
        source_instance_id=intent.source_instance_id,
        source_item_key=intent.source_item_key,
        revision_key=intent.revision_key,
        predecessor_revision_key=intent.predecessor_revision_key,
        evidence_kind=intent.evidence_kind,
        arrived_at=intent.arrived_at,
        required_compartments=intent.required_compartments,
        duplicate_of_delivery_id=intent.duplicate_of,
        supersedes_delivery_id=intent.supersedes_signal_id,
        normalization_attributes=intent.attributes,
        profile_version=profile.schema_version,
        object_type=profile.object_type,
        payload=payload,
        payload_digest=native_payload_digest(payload),
    )


def normalize_native_record(record: NativeSourceRecord, tenant_id: TenantId) -> EvidenceCandidate:
    """Normalize a raw provider record using only its registered source profile."""

    profile = native_source_profile(record.source_key)
    if (
        record.profile_version != profile.schema_version
        or record.object_type != profile.object_type
    ):
        raise ValueError("native record does not match its registered profile version")
    _validate_required_paths(profile, record.payload)
    native_id = _text_at(record.payload, profile.native_id_path)
    content = _content_at(record.payload, profile)
    author = _text_at(record.payload, profile.author_path)
    created_at = _timestamp_at(record.payload, profile.created_at_path)
    updated_at = _timestamp_at(record.payload, profile.updated_at_path)
    signal_type = native_signal_type_key(
        profile.source_key,
        profile.object_type,
        profile.content_path,
    )
    signal_type_description(signal_type)
    native_attributes = (
        ("native_object_type", profile.object_type),
        ("native_payload_digest", record.payload_digest),
        ("native_profile_version", profile.schema_version),
        ("native_schema_fidelity", profile.fidelity.value),
        ("native_signal_type", signal_type),
    )
    attributes = tuple(sorted(record.normalization_attributes + native_attributes))
    return EvidenceCandidate(
        tenant_id=tenant_id,
        source_instance_id=record.source_instance_id,
        source_item_key=record.source_item_key,
        revision_key=record.revision_key,
        predecessor_revision_key=record.predecessor_revision_key,
        revision_order=int(record.revision_key.removeprefix("r")),
        kind=record.evidence_kind,
        content=content,
        source_created_at=created_at,
        source_updated_at=updated_at,
        author_locator=author,
        source_locator=profile.locator_template.format(
            company_id=record.company_id,
            native_id=native_id,
        ),
        access=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset(record.required_compartments),
        ),
        attributes=attributes,
    )


def _validate_required_paths(
    profile: NativeSourceProfile,
    payload: dict[str, JsonValue],
) -> None:
    paths = (
        profile.native_id_path,
        profile.content_path,
        profile.author_path,
        profile.created_at_path,
        profile.updated_at_path,
        *profile.required_paths,
    )
    missing = tuple(path for path in paths if _at(payload, path) is None)
    if missing:
        raise ValueError(
            f"native {profile.source_key} payload is missing required paths: {', '.join(missing)}"
        )


def _at(payload: dict[str, JsonValue], path: str) -> JsonValue | None:
    value: JsonValue = payload
    for part in path.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part.isdigit():
            index = int(part)
            value = value[index] if index < len(value) else None
        else:
            return None
        if value is None:
            return None
    return value


def _text_at(payload: dict[str, JsonValue], path: str) -> str:
    value = _at(payload, path)
    if not isinstance(value, (str, int, float)):
        raise ValueError(f"native payload path is not scalar text: {path}")
    text = str(value)
    if not text:
        raise ValueError(f"native payload path is blank: {path}")
    return text


def _content_at(payload: dict[str, JsonValue], profile: NativeSourceProfile) -> str:
    if profile.content_encoding == NativeContentEncoding.SCALAR:
        return _text_at(payload, profile.content_path)
    value = _at(payload, profile.content_path)
    if not isinstance(value, list) or not value:
        raise ValueError(
            f"native structured content path is not a non-empty list: {profile.content_path}"
        )
    if profile.content_encoding == NativeContentEncoding.NOTION_BLOCKS:
        lines: list[str] = []
        for block in value:
            if not isinstance(block, dict):
                raise ValueError("native Notion content contains a non-block value")
            block_type = block.get("type")
            body = block.get(block_type) if isinstance(block_type, str) else None
            rich_text = body.get("rich_text") if isinstance(body, dict) else None
            if not isinstance(rich_text, list):
                raise ValueError("native Notion block is missing rich_text")
            fragments: list[str] = []
            for fragment in rich_text:
                plain_text = fragment.get("plain_text") if isinstance(fragment, dict) else None
                if not isinstance(plain_text, str):
                    raise ValueError("native Notion rich_text is missing plain_text")
                fragments.append(plain_text)
            lines.append("".join(fragments))
        content = "\n".join(lines)
    elif profile.content_encoding == NativeContentEncoding.GOOGLE_DOCS_ELEMENTS:
        fragments = []
        for structural_element in value:
            paragraph = (
                structural_element.get("paragraph")
                if isinstance(structural_element, dict)
                else None
            )
            elements = paragraph.get("elements") if isinstance(paragraph, dict) else None
            if not isinstance(elements, list):
                continue
            for element in elements:
                text_run = element.get("textRun") if isinstance(element, dict) else None
                fragment = text_run.get("content") if isinstance(text_run, dict) else None
                if not isinstance(fragment, str):
                    raise ValueError("native Google Docs text run is missing content")
                fragments.append(fragment)
        content = "".join(fragments)
    else:  # pragma: no cover - the enum makes this unreachable
        raise ValueError(f"unsupported native content encoding: {profile.content_encoding}")
    if not content:
        raise ValueError(f"native structured content path is blank: {profile.content_path}")
    return content


def _timestamp_at(payload: dict[str, JsonValue], path: str) -> datetime:
    value = _at(payload, path)
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value >= 100_000_000_000 else value
        return datetime.fromtimestamp(seconds, tz=UTC)
    if not isinstance(value, str):
        raise ValueError(f"native timestamp path is not a timestamp: {path}")
    if value.replace(".", "", 1).isdigit():
        return datetime.fromtimestamp(float(value), tz=UTC)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"native timestamp is timezone-naive: {path}")
    return parsed


def _json(value: object) -> dict[str, JsonValue]:
    return cast(dict[str, JsonValue], value)


def _native_payload(intent: NativeSignalIntent) -> dict[str, JsonValue]:
    key = intent.source_key
    native_id = intent.source_item_key
    revision = int(intent.revision_key.removeprefix("r"))
    created = _iso(intent.occurred_at)
    updated = _iso(intent.occurred_at + timedelta(seconds=revision - 1))
    author = intent.author_id
    subject = _entity(intent, 1, "project-unresolved")
    customer = _entity(intent, 2, "customer-unresolved")
    vendor = _entity(intent, 3, "vendor-unresolved")
    content = intent.content
    token = hashlib.sha256(f"{intent.company_id}:{native_id}".encode()).hexdigest()
    epoch = int(intent.occurred_at.timestamp())

    if key == "executive_email":
        return _json(
            {
                "id": native_id,
                "conversationId": f"conv-{token[:16]}",
                "internetMessageId": f"<{token[:24]}@fyralis.test>",
                "subject": f"Operational update for {subject}",
                "from": {"emailAddress": {"name": author, "address": f"{author}@fyralis.test"}},
                "toRecipients": [{"emailAddress": {"address": "leadership@fyralis.test"}}],
                "ccRecipients": [{"emailAddress": {"address": "operations@fyralis.test"}}],
                "sentDateTime": created,
                "receivedDateTime": created,
                "lastModifiedDateTime": updated,
                "hasAttachments": False,
                "body": {"contentType": "text", "content": content},
                "categories": ["Executive"],
                "changeKey": f"CQAA-{revision}",
            }
        )
    if key in {"team_chat", "incident_chat"}:
        ts = f"{epoch}.000000"
        event = {
            "type": "message",
            "client_msg_id": native_id,
            "channel": f"C{token[:10].upper()}",
            "user": author,
            "text": content,
            "ts": ts,
            "event_ts": ts,
            "thread_ts": ts if key == "incident_chat" else f"{epoch - 60}.000001",
            "channel_type": "group" if key == "incident_chat" else "channel",
            "blocks": [
                {
                    "type": "section",
                    "block_id": token[:8],
                    "text": {"type": "mrkdwn", "text": content},
                }
            ],
            "reactions": [],
        }
        return _json(
            {
                "token": "verification-redacted",
                "team_id": f"T{token[10:20].upper()}",
                "api_app_id": f"A{token[20:30].upper()}",
                "event": event,
                "type": "event_callback",
                "event_id": f"Ev{token[:20]}",
                "event_time": epoch,
                "authorizations": [{"team_id": f"T{token[10:20].upper()}", "is_bot": False}],
            }
        )
    if key == "issue_tracker":
        return _json(
            {
                "id": str(int(token[:10], 16)),
                "key": native_id.upper().replace("_", "-")[-32:],
                "self": f"https://jira.example/rest/api/3/issue/{native_id}",
                "fields": {
                    "summary": f"Operational work for {subject}",
                    "description": content,
                    "issuetype": {"name": "Task"},
                    "status": {"name": "In Progress" if revision == 1 else "Done"},
                    "priority": {"name": "Medium"},
                    "assignee": {"accountId": author},
                    "reporter": {"accountId": author},
                    "project": {"key": "OPS"},
                    "labels": ["synthetic", "long-horizon"],
                    "created": created,
                    "updated": updated,
                },
                "changelog": {
                    "histories": [
                        {
                            "id": str(revision),
                            "author": {"accountId": author},
                            "created": updated,
                            "items": [
                                {
                                    "field": "status",
                                    "toString": "Done" if revision > 1 else "In Progress",
                                }
                            ],
                        }
                    ]
                },
            }
        )
    if key == "source_control":
        sha = token[:40]
        return _json(
            {
                "ref": "refs/heads/main",
                "before": token[8:48],
                "after": sha,
                "repository": {
                    "id": int(token[:8], 16),
                    "full_name": f"{intent.company_id}/{subject}",
                },
                "pusher": {"name": author, "email": f"{author}@fyralis.test"},
                "head_commit": {
                    "id": sha,
                    "message": content,
                    "timestamp": created,
                    "author": {"name": author, "email": f"{author}@fyralis.test"},
                },
                "commits": [
                    {
                        "id": sha,
                        "message": content,
                        "timestamp": created,
                        "added": [],
                        "removed": [],
                        "modified": ["src/service.py"],
                    }
                ],
            }
        )
    if key == "code_review":
        return _json(
            {
                "action": "submitted",
                "number": int(token[:6], 16),
                "pull_request": {
                    "id": int(token[:12], 16),
                    "number": int(token[:6], 16),
                    "state": "open",
                    "title": f"Change for {subject}",
                    "body": content,
                    "head": {"sha": token[:40], "ref": "feature/long-horizon"},
                    "base": {"sha": token[8:48], "ref": "main"},
                    "user": {"login": author},
                    "requested_reviewers": [{"login": "reviewer"}],
                    "merged": False,
                    "updated_at": updated,
                },
                "review": {
                    "id": native_id,
                    "state": "approved" if revision > 1 else "commented",
                    "body": content,
                    "user": {"login": author},
                    "submitted_at": created,
                },
                "repository": {"full_name": f"{intent.company_id}/{subject}"},
                "sender": {"login": author},
            }
        )
    if key == "ci_cd":
        return _json(
            {
                "id": native_id,
                "number": int(token[:6], 16),
                "state": "passed",
                "branch": "main",
                "commit": token[:40],
                "message": content,
                "created_at": created,
                "started_at": created,
                "finished_at": updated,
                "pipeline": {"id": token[8:24], "slug": str(subject)},
                "creator": {"id": author, "name": author},
                "jobs": [{"id": token[16:32], "type": "script", "name": "test", "state": "passed"}],
            }
        )
    if key == "wiki":
        title = _attribute(intent, "document_title", f"Plan for {subject}")
        return _json(
            {
                "object": "page",
                "id": native_id,
                "created_time": created,
                "last_edited_time": updated,
                "created_by": {"id": author},
                "last_edited_by": {"id": author},
                "archived": False,
                "parent": {"type": "database_id", "database_id": token[:32]},
                "properties": {
                    "title": {
                        "type": "title",
                        "title": [_notion_rich_text(title)],
                    },
                    "status": {"type": "select", "select": {"name": "Published"}},
                },
                "children": _notion_blocks(content, token, created, updated, author),
                "url": f"https://notion.so/{native_id}",
            }
        )
    if key == "document_drive":
        title = _attribute(intent, "document_title", f"Operational record {subject}")
        return _json(
            {
                "document": {
                    "documentId": native_id,
                    "title": title,
                    "revisionId": f"{token[:16]}-{revision}",
                    "suggestionsViewMode": "SUGGESTIONS_INLINE",
                    "body": {"content": _google_docs_content(content)},
                    "documentStyle": {
                        "background": {"color": {"color": {"rgbColor": {}}}},
                        "marginTop": {"magnitude": 72, "unit": "PT"},
                        "marginBottom": {"magnitude": 72, "unit": "PT"},
                        "marginLeft": {"magnitude": 72, "unit": "PT"},
                        "marginRight": {"magnitude": 72, "unit": "PT"},
                    },
                },
                "driveFile": {
                    "id": native_id,
                    "name": title,
                    "mimeType": "application/vnd.google-apps.document",
                    "createdTime": created,
                    "modifiedTime": updated,
                    "owners": [{"displayName": author, "permissionId": author}],
                    "permissions": [{"id": token[:12], "type": "group", "role": "reader"}],
                    "parents": [token[12:36]],
                    "webViewLink": f"https://docs.google.com/document/d/{native_id}/edit",
                },
            }
        )
    if key == "roadmap":
        return _json(
            {
                "id": native_id,
                "name": f"Roadmap feature {subject}",
                "description": content,
                "status": {"id": "in-progress", "name": "In progress"},
                "owner": {"email": author},
                "timeframe": {"startDate": created[:10], "endDate": updated[:10]},
                "links": [{"url": f"https://productboard.example/features/{native_id}"}],
                "relationships": [{"type": "customer", "target": customer}],
                "createdAt": created,
                "updatedAt": updated,
            }
        )
    if key == "crm":
        return _json(
            {
                "attributes": {
                    "type": "Opportunity",
                    "url": f"/services/data/v61.0/sobjects/Opportunity/{native_id}",
                },
                "Id": native_id,
                "AccountId": customer,
                "Name": f"{customer} expansion",
                "Description": content,
                "StageName": "Negotiation/Review" if revision == 1 else "Closed Won",
                "Amount": 100000 + int(token[:5], 16) % 900000,
                "Probability": 70 if revision == 1 else 100,
                "CloseDate": updated[:10],
                "ForecastCategoryName": "Commit",
                "OwnerId": author,
                "CreatedDate": created,
                "LastModifiedDate": updated,
                "NextStep": "Confirm commercial terms",
                "IsClosed": revision > 1,
            }
        )
    if key == "customer_success":
        return _json(
            {
                "id": native_id,
                "name": f"Success action for {customer}",
                "companyId": customer,
                "type": "Risk",
                "status": "Open",
                "priority": "High",
                "ownerId": author,
                "dueDate": updated[:10],
                "reason": "Operational follow-up",
                "comments": content,
                "createdAt": created,
                "updatedAt": updated,
            }
        )
    if key == "support_desk":
        return _json(
            {
                "id": native_id,
                "type": "problem",
                "subject": f"Support case for {customer}",
                "raw_subject": f"Support case for {customer}",
                "description": content,
                "priority": "normal",
                "status": "solved" if revision > 1 else "open",
                "requester_id": customer,
                "submitter_id": author,
                "assignee_id": author,
                "organization_id": customer,
                "tags": ["long_horizon", "operations"],
                "comments": [
                    {"id": token[:16], "author_id": author, "body": content, "created_at": created}
                ],
                "created_at": created,
                "updated_at": updated,
            }
        )
    if key == "call_transcript":
        return _json(
            {
                "id": native_id,
                "title": f"Customer call with {customer}",
                "scheduled": created,
                "started": created,
                "updated": updated,
                "duration": 1800,
                "primaryUserId": author,
                "participants": [
                    {"id": author, "email": f"{author}@fyralis.test"},
                    {"id": customer},
                ],
                "media": {"audioUrl": f"https://media.example/{token}.mp3"},
                "transcript": {
                    "summary": content,
                    "sentences": [{"speakerId": author, "start": 0, "text": content}],
                },
            }
        )
    if key == "billing":
        return _json(
            {
                "id": native_id,
                "object": "event",
                "api_version": "2024-06-20",
                "created": epoch,
                "livemode": False,
                "pending_webhooks": 0,
                "request": {"id": author, "idempotency_key": token[:32]},
                "type": "invoice.updated",
                "data": {
                    "object": {
                        "id": f"in_{token[:24]}",
                        "object": "invoice",
                        "customer": customer,
                        "status": "paid" if revision > 1 else "open",
                        "amount_due": 250000,
                        "currency": "usd",
                        "description": content,
                        "lines": {
                            "object": "list",
                            "data": [{"id": f"il_{token[8:24]}", "amount": 250000}],
                        },
                    }
                },
            }
        )
    if key == "finance_erp":
        return _json(
            {
                "internalId": native_id,
                "recordType": "invoice",
                "tranId": f"INV-{token[:8].upper()}",
                "entity": {"id": customer, "name": customer},
                "subsidiary": {"id": "US", "name": "Fyralis US"},
                "postingPeriod": created[:7],
                "currency": "USD",
                "total": 250000,
                "status": "Open",
                "memo": content,
                "lastModifiedBy": author,
                "createdDate": created,
                "lastModifiedDate": updated,
                "itemList": [{"line": 1, "item": {"id": subject}, "amount": 250000}],
            }
        )
    if key == "fp_and_a_model":
        return _json(
            {
                "cellId": native_id,
                "workspaceId": token[:16],
                "modelId": token[16:32],
                "moduleId": token[32:48],
                "lineItemId": subject,
                "version": "Forecast",
                "timePeriod": created[:7],
                "dimensions": {"customer": customer, "department": "Operations"},
                "value": str(100000 + int(token[:5], 16) % 900000),
                "comment": content,
                "changedBy": author,
                "createdAt": created,
                "lastModified": updated,
            }
        )
    if key == "procurement":
        return _json(
            {
                "id": native_id,
                "status": "approved" if revision > 1 else "pending_approval",
                "requested_by": {"login": author, "id": author},
                "department": {"name": "Operations"},
                "supplier": {"name": vendor, "id": vendor},
                "total": 75000,
                "currency": {"code": "USD"},
                "justification": content,
                "requisition_lines": [
                    {"id": token[:12], "description": str(subject), "quantity": 1, "price": 75000}
                ],
                "approvals": [{"approver": {"login": "finance"}, "status": "approved"}],
                "created_at": created,
                "updated_at": updated,
            }
        )
    if key == "contracts":
        return _json(
            {
                "id": native_id,
                "type": "Contract",
                "status": "In Review" if revision == 1 else "Completed",
                "title": f"Agreement with {vendor}",
                "description": content,
                "owner": {"id": author, "email": author},
                "counterparty": {"id": vendor, "name": vendor},
                "effective_date": created[:10],
                "expiration_date": "2030-12-31",
                "fields": {"governing_law": "Delaware"},
                "versions": [{"version": revision, "created_at": updated}],
                "created_at": created,
                "updated_at": updated,
            }
        )
    if key == "hris":
        return _json(
            {
                "Worker_Reference": {"ID": native_id, "Descriptor": author},
                "Worker_Data": {
                    "Personal_Data": {
                        "Name_Data": {
                            "Legal_Name_Data": {"Name_Detail_Data": {"Formatted_Name": author}}
                        }
                    },
                    "Employment_Data": {
                        "Worker_ID": author,
                        "Original_Hire_Date": created,
                        "Worker_Status_Data": {"Active": True, "Status_Reason": content},
                    },
                    "Position_Data": {"Position_ID": subject, "Business_Title": "Operator"},
                    "Organization_Data": [{"Organization_Reference": {"ID": "Operations"}}],
                    "effective_date": updated,
                },
            }
        )
    if key == "ats":
        return _json(
            {
                "id": native_id,
                "candidate_id": author,
                "prospect": False,
                "applied_at": created,
                "rejected_at": None,
                "last_activity_at": updated,
                "location": {"name": "Remote"},
                "jobs": [{"id": subject, "name": f"Role for {subject}"}],
                "status": "active",
                "current_stage": {"id": "onsite", "name": "Onsite Interview"},
                "credited_to": {"id": author, "name": author},
                "notes": content,
                "answers": [{"question": "Context", "answer": content}],
                "created_at": created,
                "updated_at": updated,
            }
        )
    if key == "payroll":
        return _json(
            {
                "associateOID": native_id,
                "payrollFileNumber": author,
                "payDate": updated,
                "payPeriod": {"startDate": created, "endDate": updated},
                "grossPay": {"amountValue": 10000, "currencyCode": "USD"},
                "netPay": {"amountValue": 6800, "currencyCode": "USD"},
                "taxes": [{"code": "FED", "amount": 2200}],
                "deductions": [{"code": "BENEFITS", "amount": 1000}],
                "memo": content,
            }
        )
    if key == "performance_review":
        return _json(
            {
                "id": native_id,
                "cycle_id": token[:16],
                "reviewee_id": subject,
                "reviewer_id": author,
                "status": "submitted",
                "ratings": [{"competency": "execution", "rating": 4}],
                "answers": [{"question_id": "impact", "text": content}],
                "created_at": created,
                "submitted_at": updated,
            }
        )
    if key == "calendar":
        return _json(
            {
                "kind": "calendar#event",
                "etag": token[:16],
                "id": native_id,
                "status": "confirmed",
                "summary": f"Operating review for {subject}",
                "description": content,
                "created": created,
                "updated": updated,
                "start": {"dateTime": created, "timeZone": "UTC"},
                "end": {"dateTime": updated, "timeZone": "UTC"},
                "attendees": [{"email": f"{author}@fyralis.test", "responseStatus": "accepted"}],
                "organizer": {"id": author, "email": author},
                "recurrence": [],
                "conferenceData": {"conferenceId": token[:10]},
            }
        )
    if key == "meeting_transcript":
        return _json(
            {
                "uuid": native_id,
                "id": int(token[:10], 16),
                "topic": f"Meeting about {subject}",
                "host_id": author,
                "start_time": created,
                "last_modified_time": updated,
                "duration": 60,
                "participants": [{"id": author, "name": author}],
                "recording_files": [
                    {
                        "id": token[:16],
                        "file_type": "TRANSCRIPT",
                        "download_url": f"https://zoom.example/{token}.vtt",
                    }
                ],
                "transcript": {
                    "summary": content,
                    "segments": [{"speaker": author, "start": 0, "end": 30, "text": content}],
                },
            }
        )
    if key == "incident_management":
        return _json(
            {
                "id": native_id,
                "incident_number": int(token[:6], 16),
                "status": "resolved" if revision > 1 else "triggered",
                "title": f"Incident affecting {subject}",
                "description": content,
                "urgency": "high",
                "service": {"id": subject, "summary": str(subject), "type": "service_reference"},
                "assignments": [
                    {"at": created, "assignee": {"id": author, "type": "user_reference"}}
                ],
                "acknowledgements": [{"at": updated, "acknowledger": {"id": author}}],
                "escalation_policy": {"id": token[:16]},
                "created_at": created,
                "last_status_change_at": updated,
            }
        )
    if key == "status_page":
        return _json(
            {
                "id": native_id,
                "name": f"Service incident {subject}",
                "status": "resolved",
                "impact": "minor",
                "body": content,
                "components": [{"id": subject, "status": "operational"}],
                "incident_updates": [
                    {
                        "id": token[:16],
                        "status": "resolved",
                        "body": content,
                        "author_id": author,
                        "display_at": created,
                    }
                ],
                "created_at": created,
                "updated_at": updated,
                "resolved_at": updated,
                "shortlink": f"https://stspg.io/{token[:8]}",
            }
        )
    if key == "monitoring":
        return _json(
            {
                "id": native_id,
                "monitor_id": int(token[:8], 16),
                "type": "error",
                "title": f"Monitor alert for {subject}",
                "text": content,
                "date_happened": epoch,
                "alert_type": "warning",
                "priority": "normal",
                "tags": [f"service:{subject}", "env:production"],
                "aggregation_key": str(subject),
                "user": author,
            }
        )
    if key == "logging":
        return _json(
            {
                "event_id": native_id,
                "_time": created,
                "host": f"{subject}.prod",
                "source": "/var/log/service.log",
                "sourcetype": "json",
                "index": "main",
                "user": author,
                "event": {"level": "INFO", "service": subject, "customer": customer},
                "fields": {"trace_id": token[:32]},
                "_raw": content,
            }
        )
    if key == "security_scanner":
        return _json(
            {
                "id": native_id,
                "issueType": "vuln",
                "severity": "high",
                "title": f"Finding in {subject}",
                "description": content,
                "packageName": "example-package",
                "version": "1.0.0",
                "exploitMaturity": "proof-of-concept",
                "isPatchable": True,
                "status": "open",
                "introducedDate": created,
                "updatedAt": updated,
                "fixedIn": ["1.0.1"],
                "project": {"id": subject, "owner": author},
                "org": {"id": intent.company_id},
            }
        )
    if key == "iam_audit":
        return _json(
            {
                "uuid": native_id,
                "published": created,
                "eventType": "user.session.start",
                "version": "0",
                "severity": "INFO",
                "legacyEventType": "core.user_auth.login_success",
                "actor": {"id": author, "type": "User", "alternateId": f"{author}@fyralis.test"},
                "client": {"userAgent": {"rawUserAgent": "synthetic"}, "ipAddress": "192.0.2.1"},
                "outcome": {"result": "SUCCESS"},
                "target": [{"id": subject, "type": "AppInstance"}],
                "transaction": {"id": token[:32], "type": "WEB"},
                "debugContext": {"debugData": {"summary": content}},
            }
        )
    if key == "compliance_grc":
        return _json(
            {
                "id": native_id,
                "name": f"Control test for {subject}",
                "description": content,
                "status": "NEEDS_ATTENTION" if revision == 1 else "PASSING",
                "integration": {"id": token[:12], "name": "Cloud"},
                "resource": {"id": subject, "type": "service"},
                "category": "Access",
                "remediation": {"summary": "Review evidence"},
                "owner": {"id": author},
                "created_at": created,
                "last_updated": updated,
            }
        )
    if key == "product_analytics":
        return _json(
            {
                "event_type": "operational_update",
                "user_id": author,
                "device_id": token[:16],
                "time": epoch * 1000,
                "event_properties": {
                    "summary": content,
                    "project_id": subject,
                    "customer_id": customer,
                },
                "user_properties": {"company_id": intent.company_id},
                "session_id": epoch,
                "platform": "Web",
                "insert_id": native_id,
            }
        )
    if key == "data_warehouse":
        return _json(
            {
                "query_id": native_id,
                "query_text": content,
                "database_name": "ANALYTICS",
                "schema_name": "PUBLIC",
                "warehouse_name": "COMPUTE_WH",
                "role_name": "ANALYST",
                "user_name": author,
                "start_time": created,
                "end_time": updated,
                "execution_status": "SUCCESS",
                "rows_produced": 42,
                "bytes_scanned": 4096,
                "query_tag": f"project:{subject}",
            }
        )
    if key == "feature_flags":
        return _json(
            {
                "_id": native_id,
                "date": epoch * 1000,
                "kind": "flag",
                "name": f"Flag changed for {subject}",
                "description": content,
                "member": {"_id": author, "email": f"{author}@fyralis.test"},
                "target": {"name": str(subject)},
                "resources": [f"proj/default:env/production:flag/{subject}"],
                "accesses": [{"action": "updateOn", "resource": str(subject)}],
                "action": "update",
            }
        )
    if key == "experimentation":
        return _json(
            {
                "event_id": native_id,
                "experiment_id": subject,
                "variation_id": f"variation-{revision}",
                "user_id": author,
                "timestamp": created,
                "attributes": {"summary": content, "customer": customer},
                "decisions": [{"campaign_id": subject, "variation_id": f"variation-{revision}"}],
                "metrics": [{"event_key": "conversion", "value": 1}],
            }
        )
    if key == "survey":
        return _json(
            {
                "responseId": native_id,
                "values": {"QID1": 8, "QID2_TEXT": content},
                "labels": {"QID1": "Promoter score"},
                "startDate": created,
                "endDate": updated,
                "status": "IP Address",
                "duration": 120,
                "finished": True,
                "distributionChannel": "email",
                "userLanguage": "EN",
                "embeddedData": {"summary": content, "owner": author, "customer_id": customer},
            }
        )
    if key == "board_portal":
        return _json(
            {
                "id": native_id,
                "meeting_id": token[:16],
                "document_type": "board_book",
                "title": f"Board material for {subject}",
                "summary": content,
                "version": revision,
                "owner": {"id": author},
                "access": "board_only",
                "published_at": created,
                "updated_at": updated,
                "agenda_items": [{"id": token[16:32], "title": str(subject), "order": 1}],
            }
        )
    if key == "press_room":
        return _json(
            {
                "id": native_id,
                "slug": f"update-{token[:8]}",
                "headline": f"Company update on {subject}",
                "dek": "Operational announcement",
                "body": content,
                "published_at": created,
                "updated_at": updated,
                "authors": [{"id": author, "name": author}],
                "tags": ["company", "update"],
                "status": "published",
                "canonical_url": f"https://news.example/update-{token[:8]}",
            }
        )
    if key == "regulatory_filings":
        return _json(
            {
                "accessionNumber": native_id,
                "filingDate": created[:10],
                "reportDate": created[:10],
                "acceptanceDateTime": created,
                "form": "8-K",
                "primaryDocument": f"{native_id}.htm",
                "primaryDocumentText": content,
                "items": ["8.01"],
                "entity": {"cik": author, "name": intent.company_id},
            }
        )
    if key == "asset_inventory":
        return _json(
            {
                "id": native_id,
                "general": {
                    "name": f"device-{token[:8]}",
                    "serialNumber": token[:12].upper(),
                    "udid": token[:40],
                    "description": content,
                    "reportDate": created,
                    "lastContactTime": updated,
                },
                "hardware": {
                    "make": "Apple",
                    "model": "MacBook Pro",
                    "processorType": "Apple Silicon",
                },
                "operatingSystem": {"name": "macOS", "version": "15.0"},
                "userAndLocation": {"username": author, "department": "Engineering"},
                "security": {"sipStatus": "ENABLED", "fileVault2Status": "ENCRYPTED"},
            }
        )
    if key == "vendor_portal":
        return _json(
            {
                "documentNumber": native_id,
                "documentType": "PurchaseOrder",
                "status": "Confirmed" if revision > 1 else "Sent",
                "supplier": {"id": vendor, "name": vendor},
                "buyer": {"id": author, "organization": intent.company_id},
                "description": content,
                "amount": 75000,
                "currency": "USD",
                "lineItems": [
                    {"lineNumber": 1, "description": str(subject), "quantity": 1, "amount": 75000}
                ],
                "created": created,
                "updated": updated,
            }
        )
    if key == "architecture_decisions":
        return _json(
            {
                "id": native_id,
                "path": f"docs/adr/{native_id}.md",
                "title": f"Decision for {subject}",
                "status": "accepted",
                "context": f"Operational context for {subject}",
                "decision": content,
                "consequences": ["Adopted", "Review after rollout"],
                "authors": [author],
                "created": created,
                "updated": updated,
                "links": [{"rel": "project", "id": subject}],
                "commit_sha": token[:40],
            }
        )
    if key == "runbooks":
        return _json(
            {
                "apiVersion": "backstage.io/v1alpha1",
                "kind": "Component",
                "metadata": {
                    "uid": native_id,
                    "name": str(subject),
                    "namespace": "default",
                    "title": f"Runbook for {subject}",
                    "description": content,
                    "tags": ["production"],
                    "annotations": {
                        "backstage.io/managed-by-location": f"url:https://github.example/{subject}"
                    },
                    "createdAt": created,
                    "updatedAt": updated,
                },
                "spec": {
                    "type": "service",
                    "owner": author,
                    "system": str(subject),
                    "lifecycle": "production",
                    "steps": [{"order": 1, "instruction": content}],
                },
                "relations": [{"type": "ownedBy", "targetRef": f"group:default/{author}"}],
            }
        )
    if key == "expense_system":
        return _json(
            {
                "id": native_id,
                "cardholder": {"id": author, "name": author},
                "merchant": {"name": vendor, "category_code": "5734"},
                "amount": 499.99,
                "currency": "USD",
                "state": "CLEARED",
                "category": "Software",
                "memo": content,
                "receipts": [{"id": token[:12], "url": f"https://receipts.example/{token[:12]}"}],
                "accounting_category": "Software subscriptions",
                "spent_at": created,
                "updated_at": updated,
            }
        )
    if key == "project_portfolio":
        return _json(
            {
                "gid": native_id,
                "resource_type": "task",
                "name": f"Portfolio item for {subject}",
                "notes": content,
                "completed": revision > 1,
                "assignee": {"gid": author, "name": author},
                "projects": [{"gid": subject, "name": str(subject)}],
                "memberships": [{"project": {"gid": subject}, "section": {"gid": "active"}}],
                "custom_fields": [{"gid": "health", "display_value": "On track"}],
                "due_on": updated[:10],
                "created_at": created,
                "modified_at": updated,
                "dependencies": [],
            }
        )
    if key == "knowledge_base":
        return _json(
            {
                "id": native_id,
                "type": "article",
                "title": f"Help article for {subject}",
                "description": "Customer-facing operational guidance",
                "body": content,
                "author_id": author,
                "state": "published",
                "created_at": epoch,
                "updated_at": epoch + revision - 1,
                "parent_id": token[:16],
                "tags": [{"id": "operations", "name": "Operations"}],
            }
        )
    if key == "mobile_store_reviews":
        return _json(
            {
                "id": native_id,
                "app_id": subject,
                "rating": 4,
                "title": f"Review of {subject}",
                "body": content,
                "reviewer_nickname": author,
                "app_version": "4.2.0",
                "territory": "US",
                "created_at": created,
                "updated_at": updated,
                "developer_response": {
                    "body": "Thank you for the feedback",
                    "responded_at": updated,
                },
            }
        )
    raise ValueError(f"native payload builder is missing source: {key}")


def _attribute(intent: NativeSignalIntent, key: str, fallback: str) -> str:
    return dict(intent.attributes).get(key, fallback)


def _notion_rich_text(content: str) -> dict[str, JsonValue]:
    return _json(
        {
            "type": "text",
            "text": {"content": content, "link": None},
            "annotations": {
                "bold": False,
                "italic": False,
                "strikethrough": False,
                "underline": False,
                "code": False,
                "color": "default",
            },
            "plain_text": content,
            "href": None,
        }
    )


def _notion_blocks(
    content: str,
    token: str,
    created: str,
    updated: str,
    author: str,
) -> list[dict[str, JsonValue]]:
    blocks: list[dict[str, JsonValue]] = []
    for index, line in enumerate(content.split("\n")):
        block_type = "paragraph"
        if index == 0:
            block_type = "heading_1"
        elif line and line == line.upper() and len(line) <= 96:
            block_type = "heading_2"
        rich_text = [] if not line else [_notion_rich_text(line)]
        blocks.append(
            _json(
                {
                    "object": "block",
                    "id": hashlib.sha256(f"{token}:block:{index}".encode()).hexdigest()[:32],
                    "parent": {"type": "page_id", "page_id": token[:32]},
                    "created_time": created,
                    "last_edited_time": updated,
                    "created_by": {"object": "user", "id": author},
                    "last_edited_by": {"object": "user", "id": author},
                    "has_children": False,
                    "archived": False,
                    "in_trash": False,
                    "type": block_type,
                    block_type: {"rich_text": rich_text, "color": "default"},
                }
            )
        )
    return blocks


def _google_docs_content(content: str) -> list[dict[str, JsonValue]]:
    structural_elements: list[dict[str, JsonValue]] = []
    start_index = 1
    lines = content.splitlines(keepends=True)
    if not lines or "".join(lines) != content:
        lines = [content]
    for index, line in enumerate(lines):
        end_index = start_index + len(line)
        named_style = "NORMAL_TEXT"
        visible = line.rstrip("\n")
        if index == 0:
            named_style = "TITLE"
        elif visible and visible == visible.upper() and len(visible) <= 96:
            named_style = "HEADING_2"
        structural_elements.append(
            _json(
                {
                    "startIndex": start_index,
                    "endIndex": end_index,
                    "paragraph": {
                        "elements": [
                            {
                                "startIndex": start_index,
                                "endIndex": end_index,
                                "textRun": {"content": line, "textStyle": {}},
                            }
                        ],
                        "paragraphStyle": {"namedStyleType": named_style},
                    },
                }
            )
        )
        start_index = end_index
    return structural_elements


def _entity(intent: NativeSignalIntent, index: int, fallback: str) -> str:
    return intent.entity_ids[index] if len(intent.entity_ids) > index else fallback


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


_DIRECTORY_ROW = re.compile(
    r"^- (?P<id>U\d+) \| (?P<handle>@[\w]+) \| (?P<name>[^|\n]+?) \| [^\n]+$", re.MULTILINE
)


def parse_employee_directory(content: str) -> tuple[DirectoryIdentity, ...]:
    """Decode the Rook fixture's documented pipe-delimited employee-directory format."""
    rows = list(_DIRECTORY_ROW.finditer(content))
    if not rows:
        raise IdentityValidationError("directory has no valid rows")
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise IdentityValidationError("directory repeats a native identity")
    return tuple(
        DirectoryIdentity(
            native_id=row["id"],
            handle=row["handle"],
            name=row["name"],
            mention=Mention(text=row["name"], start=row.start("name"), end=row.end("name")),
        )
        for row in rows
    )
