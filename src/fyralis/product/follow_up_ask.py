"""Ask drafts approved follow-ups. Explicit confirmation issues the native command."""

from hashlib import sha256
from typing import Literal, TypedDict, cast

from pydantic import Field

from fyralis.app import (
    AnalyticsDomain as AnalyticsPreferenceDomain,
)
from fyralis.app import (
    AnalyticsPreferenceConflict,
    AnalyticsPreferences,
    LogTaughtFollowUp,
    PublishFollowUp,
    StartTaughtFollowUp,
)
from fyralis.execution import (
    FollowUpDefinition,
    FollowUpIntent,
    LogFollowUp,
    Note,
    ReadFollowUps,
    RuleValidation,
    StartFollowUp,
    TeachFollowUp,
    validation_examples,
    verify_examples,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef


class _CommandBasis(TypedDict):
    expected_revision: int
    command_id: str


class FollowUpPreview(Contract):
    expected_revision: int
    snapshot_revision: int | None = None
    intent: FollowUpIntent
    note: Note | None = None
    validation_source: ArtifactRef | None = None
    validation: RuleValidation | None = None


class FollowUpReply(Contract):
    domain: AnalyticsPreferenceDomain
    phase: Literal[
        "draft",
        "rule_validated",
        "update_preview",
        "published",
        "saved",
        "status",
        "needs_correction",
    ]
    answer: str = Field(min_length=1, max_length=12000)
    preview: FollowUpPreview | None = None
    finding_id: str | None = None


class FollowUpAsk:
    def __init__(self, preferences: AnalyticsPreferences) -> None:
        self.preferences = preferences

    def context(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        *,
        finding_id: str | None = None,
        snapshot_revision: int | None = None,
    ) -> dict[str, object]:
        view, visible = self.preferences.follow_up_context(principal, domain)
        if finding_id is not None:
            selected = visible.get(finding_id)
            if (
                selected is None
                or not snapshot_revision
                or selected.snapshot_revision != snapshot_revision
            ):
                raise ValueError(
                    "The briefing finding changed. Open it again from the current brief."
                )
            visible = {finding_id: selected}
        options = self.preferences.follow_up_preset_options(domain)
        categories = {
            category
            for method in view.follow_up_methods
            for category in options[method.preset]["categories"]
        }
        evidence_by_category = {
            category: method.evidence
            for method in view.follow_up_methods
            for category in options[method.preset]["categories"]
        }
        cases = {
            item.finding_id: item.follow_up for item in view.findings if item.follow_up is not None
        }
        entries = [
            {
                "finding_id": key,
                "description": item.description,
                "category": item.category,
                "can_start": item.status == "open" and item.category in categories,
                "can_log": key in cases and cases[key].status not in {"paid", "resolved"},
                "case_status": cases[key].status if key in cases else None,
                "currency": item.unit,
                "evidence": evidence_by_category.get(item.category),
            }
            for key, item in visible.items()
            if key in cases or (item.status == "open" and item.category in categories)
        ]
        return {
            "domain": domain,
            "today": self.preferences.follow_up_today().isoformat(),
            "presets": options,
            "findings": entries[:25],
            "methods": [item.model_dump(mode="json") for item in view.follow_up_methods],
        }

    def plan(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        intent: FollowUpIntent,
        message: str,
        *,
        finding_id: str | None = None,
        snapshot_revision: int | None = None,
    ) -> FollowUpReply:
        if isinstance(intent, ReadFollowUps):
            return self.status(principal, domain)
        view, visible = self.preferences.follow_up_context(principal, domain)
        definition: FollowUpDefinition | None
        if isinstance(intent, TeachFollowUp):
            definition = FollowUpDefinition.model_validate(intent.model_dump(exclude={"operation"}))
            self.preferences.check_follow_up_method(domain, definition)
            evidence = (
                "Finance's posted cash on the exact invoice"
                if definition.evidence == "posted_cash"
                else "ERP evidence that resolves the finding"
            )
            label = self.preferences.follow_up_preset_options(domain)[definition.preset]["label"]
            rule = definition.comparison_rule
            if rule is not None:
                source = self.preferences.rule_source(principal, domain, definition.preset)
                examples = validation_examples(source)
                if len(examples) < 3:
                    raise ValueError(
                        "Load at least three comparable ERP examples to validate this rule."
                    )
                lines = "\n".join(
                    f"{index}. {row.subject} · {observed} against {baseline} {source.unit}"
                    for index, row in enumerate(examples, start=1)
                    for observed, baseline in (row.values(),)
                )
                return FollowUpReply(
                    domain=domain,
                    phase="draft",
                    answer=(
                        f"Draft **{definition.title}**. {rule.description()} Between those "
                        f"thresholds, keep the previous state. Follow up on the confirmed date and "
                        f"every {definition.follow_up_days} day(s) after contact.\n\n"
                        f"ERP examples for {source.period:%B %Y}\n{lines}\n\n"
                        "Say **Validate follow-up rule** followed by one expected outcome per "
                        "example in order. Use **open**, **hold**, or **recover**."
                    ),
                    preview=FollowUpPreview(
                        expected_revision=view.revision,
                        intent=intent,
                        validation_source=source.snapshot,
                    ),
                )
            return FollowUpReply(
                domain=domain,
                phase="draft",
                answer=(
                    f"Draft **{definition.title}** for {label.lower()}. Follow up on the date in "
                    f"the confirmed update, then every {definition.follow_up_days} day(s) after "
                    f"each logged contact. Close when there is {evidence}. "
                    "Say **Publish follow-up workflow** to save this method."
                ),
                preview=FollowUpPreview(expected_revision=view.revision, intent=intent),
            )
        finding = visible.get(intent.finding_id)
        if finding_id is not None and (
            intent.finding_id != finding_id
            or finding is None
            or finding.snapshot_revision != snapshot_revision
        ):
            raise ValueError("The briefing finding changed. Open it again from the current brief.")
        if finding is None or finding.snapshot_revision is None:
            raise ValueError("Choose a current finding from the authorized ERP workspace.")
        tracked = next(
            (item.follow_up for item in view.findings if item.finding_id == intent.finding_id), None
        )
        if isinstance(intent, StartFollowUp):
            options = self.preferences.follow_up_preset_options(domain)
            definition = next(
                (
                    method
                    for method in view.follow_up_methods
                    if finding.category in options[method.preset]["categories"]
                ),
                None,
            )
            if definition is None or finding.status != "open":
                raise ValueError("Choose an open finding with a published follow-up method.")
            if (intent.amount is not None) != (definition.evidence == "posted_cash"):
                raise ValueError(
                    "Supply the amount for a cash promise, or the date alone for an operational follow-up."
                )
            if intent.due_date < self.preferences.follow_up_today():
                raise ValueError("Choose today or a later follow-up date.")
            amount = f" for {finding.unit} {intent.amount}" if intent.amount is not None else ""
            detail = f"Draft an update{amount} due {intent.due_date}."
        else:
            if tracked is None or tracked.status in {"paid", "resolved"}:
                raise ValueError("Choose an open follow-up case.")
            detail = (
                f"Log this contact and follow up on {intent.next_follow_up}."
                if intent.next_follow_up is not None
                else f"Log this contact and follow up in {tracked.record.definition.follow_up_days} day(s)."
            )
        return FollowUpReply(
            domain=domain,
            phase="update_preview",
            finding_id=finding.finding_id,
            answer=f"{finding.description}. {detail} Say **Confirm follow-up update** to save.",
            preview=FollowUpPreview(
                expected_revision=view.revision,
                snapshot_revision=finding.snapshot_revision,
                intent=intent,
                note=message.strip(),
            ),
        )

    def validate(
        self, principal: PrincipalContext, prior: FollowUpReply, expected: tuple[str, ...]
    ) -> FollowUpReply:
        preview = prior.preview
        if (
            preview is None
            or not isinstance(preview.intent, TeachFollowUp)
            or preview.intent.comparison_rule is None
            or preview.validation_source is None
        ):
            return prior.model_copy(update={"answer": "Open a comparison draft before validating."})
        source = self.preferences.rule_source(principal, prior.domain, preview.intent.preset)
        try:
            if not 3 <= len(expected) <= 8 or any(
                target not in {"open", "hold", "recover"} for target in expected
            ):
                raise ValueError("Supply one open, hold or recover outcome per displayed example.")
            validation = RuleValidation(
                snapshot=preview.validation_source,
                rule=preview.intent.comparison_rule,
                expected=cast(tuple[Literal["open", "hold", "recover"], ...], expected),
            )
            verify_examples(validation, source)
        except ValueError as error:
            return prior.model_copy(update={"answer": str(error)})
        return prior.model_copy(
            update={
                "phase": "rule_validated",
                "answer": "The ERP examples match. Say **Publish follow-up workflow** to save the validated rule.",
                "preview": preview.model_copy(update={"validation": validation}),
            }
        )

    def confirm(
        self, principal: PrincipalContext, prior: FollowUpReply, request_id: str
    ) -> FollowUpReply:
        pending = prior.preview
        if pending is None:
            raise ValueError("Open a current preview before confirming.")
        intent = pending.intent
        common: _CommandBasis = {
            "expected_revision": pending.expected_revision,
            "command_id": "ask-followup:" + sha256(request_id.encode()).hexdigest(),
        }
        command: PublishFollowUp | StartTaughtFollowUp | LogTaughtFollowUp
        phase: Literal["published", "saved"]
        if isinstance(intent, TeachFollowUp):
            if intent.comparison_rule is not None and pending.validation is None:
                return prior.model_copy(
                    update={
                        "answer": "Validate the displayed ERP examples before publishing this rule.",
                    }
                )
            command = PublishFollowUp(
                definition=FollowUpDefinition.model_validate(
                    intent.model_dump(exclude={"operation"})
                ),
                validation=pending.validation,
                **common,
            )
            phase = "published"
            answer = f"Published **{intent.title}** for your workspace."
        elif (
            isinstance(intent, StartFollowUp)
            and pending.note
            and pending.snapshot_revision is not None
        ):
            command = StartTaughtFollowUp(
                finding_id=intent.finding_id,
                snapshot_revision=pending.snapshot_revision,
                due_date=intent.due_date,
                note=pending.note,
                amount=intent.amount,
                **common,
            )
            phase = "saved"
            answer = f"Update saved. Follow-up due {intent.due_date}."
        elif isinstance(intent, LogFollowUp) and pending.note:
            command = LogTaughtFollowUp(
                finding_id=intent.finding_id,
                next_follow_up=intent.next_follow_up,
                note=pending.note,
                **common,
            )
            phase, answer = "saved", "Contact logged. The next follow-up is scheduled."
        else:
            raise ValueError("This preview cannot be confirmed.")
        try:
            self.preferences.change(principal, prior.domain, command)
        except (ValueError, AnalyticsPreferenceConflict) as error:
            return FollowUpReply(domain=prior.domain, phase="needs_correction", answer=str(error))
        return FollowUpReply(
            domain=prior.domain, phase=phase, answer=answer, finding_id=prior.finding_id
        )

    def status(
        self, principal: PrincipalContext, domain: AnalyticsPreferenceDomain
    ) -> FollowUpReply:
        view, visible = self.preferences.follow_up_context(principal, domain)
        cases = [
            (item.finding_id, item.follow_up)
            for item in view.findings
            if item.follow_up is not None
        ]
        cases.sort(key=lambda item: (not item[1].due, item[1].record.next_follow_up, item[0]))
        labels = {
            "open": "Open",
            "awaiting_payment": "Awaiting payment",
            "checking_erp": "Waiting for ERP evidence",
            "missed": "Promise overdue",
            "part_paid": "Partly paid",
            "paid": "Promise paid",
            "resolved": "Resolved by ERP",
        }
        lines = []
        for key, case in cases[:10]:
            amount = f" · {case.currency} {case.verified_amount} verified" if case.currency else ""
            due = " · Follow-up due" if case.due else ""
            check = (
                f" · next {case.record.next_follow_up}"
                if case.status not in {"paid", "resolved"}
                else ""
            )
            rows = (
                f" · ERP rows {', '.join(map(str, case.source_rows))}" if case.source_rows else ""
            )
            lines.append(
                f"- {visible[key].description} · {labels[case.status]}{amount}{due}{check}{rows}"
            )
        if not lines:
            titles = ", ".join(method.title for method in view.follow_up_methods)
            lines = [
                f"Published methods: {titles}. No cases yet."
                if titles
                else "No published follow-up methods."
            ]
        return FollowUpReply(domain=domain, phase="status", answer="\n".join(lines))
