"""Explicit fresh-source shared conversation; ordinary ingestion defaults are unchanged."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from typing import Any, Protocol
from uuid import uuid4

from pydantic import ValidationError

from fyralis.app.compose import RuntimeApplication
from fyralis.app.shared_identity import SharedIdentitySource
from fyralis.evidence import EvidenceRouteEvent
from fyralis.foundation import EvidenceId, HandleKind, ObjectId, PrincipalContext, RunHandle
from fyralis.objects import (
    IdentityCandidate,
    IdentityContext,
    IdentityModelOutput,
    IdentityOutput,
    IdentityProposal,
    IdentitySupport,
    IdentityValidationError,
    Mention,
    ObjectKind,
    normalize_alias,
    source_spans,
)
from fyralis.providers import (
    IdentityBatchDecisions,
    IdentityBatchLookup,
    IdentityWireBatchDecisions,
    compact_identity_context,
)
from fyralis.providers.source_passages import (
    IssuedPassage,
    PassageLocationError,
    issue_passages,
    locate_supported_surface,
    locate_surface,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    ContextBundle,
    RetrievalBudget,
    RetrievalBudgetExceeded,
    RetrievalSnapshot,
    SearchRequest,
    anchors_from_contexts,
    make_run_handle,
)
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    ContinueInvestigationCall,
    GoalLookupReceipt,
    GoalUpdateCall,
    InlineSearchExecutor,
    InlineSearchQuestions,
    InlineSearchResult,
    InvestigateCall,
    InvestigationLookupModel,
    InvestigationSelection,
    PriorSearch,
    RejectInvestigationCall,
    ResolveInvestigationCall,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticHostDefect,
    SemanticModelPreflightError,
    SemanticRunLeaseLost,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    UpdateObjectStateCall,
    compact_search_results,
    compile_reconciliation,
    reconciliation_request,
    verify_goal_lookup_receipt,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.workflows import (
    AssimilationBatch,
    AssimilationBatchWorkResult,
    AssimilationStatus,
    SharedIdentitySessions,
)


class SharedBatchModel(Protocol):
    def reconcile_identity_batch(
        self,
        request: SemanticTurnRequest,
        sources: list[dict[str, Any]],
        execute_search: InlineSearchExecutor,
        apply_batch: Callable[
            [IdentityBatchDecisions | IdentityWireBatchDecisions], dict[str, Any]
        ],
        lookup_batch: Callable[[IdentityBatchLookup], dict[str, Any]],
        current_turn: Callable[[], SemanticTurnRequest],
        *,
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        state_checkpoint: Callable[[dict[str, Any]], None] | None = None,
        restored_state: dict[str, Any] | None = None,
    ) -> BeliefReconciliationOutput: ...


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _link_initial_candidates(
    card: dict[str, Any],
    by_selector: dict[str, dict[str, Any]],
    issued_handles: dict[str, str],
) -> None:
    """Define each source-local selector once; use the global Object catalog when issued."""
    card["candidate_links"] = [
        {"selector": selector, "object": issued_handles[selector]}
        if selector in issued_handles
        else choice
        for selector, choice in by_selector.items()
    ]
    for field in ("initial_exact_candidates", "initial_affiliation_candidates"):
        if field in card:
            card[field] = [choice["selector"] for choice in card[field]]
    for source_card in (card["trigger"], *card["context"]):
        if "author_candidate" in source_card:
            source_card["author_candidate"] = source_card["author_candidate"]["selector"]
        for prior in source_card.get("prior_bindings", ()):
            prior["candidates"] = [choice["selector"] for choice in prior["candidates"]]


class _IdentityLocatorErrors(IdentityValidationError):
    def __init__(self, issues: list[dict[str, Any]]) -> None:
        super().__init__("identity locators require correction")
        self.issues = issues


class _AtomicJointRepairExhausted(ValueError):
    """A finished native correction, recoverable only by explicit reassessment."""


class _AtomicJointRejected(ValueError):
    def __init__(self, feedback: dict[str, Any]) -> None:
        super().__init__(str(feedback.get("error", "joint decision rejected")))
        self.feedback = feedback


def _ungrounded_goal_owner_rows(
    proposal: dict[str, Any], request: Any
) -> list[dict[str, Any]]:
    """Locate unsupported ADD owners for a precise Goal amendment."""
    issued = {item.handle.token: item for item in request.evidence}
    fallback = (
        request.company_state_fallback_handle.token
        if request.company_state_fallback_handle is not None
        else None
    )
    rows = []
    for index, row in enumerate(proposal["response"].get("goal_updates", [])):
        if row.get("operation") != "add":
            continue
        owner = row.get("owner")
        cited = [issued[token] for token in row.get("basis_evidence", []) if token in issued]
        bound = {
            handle.token
            for item in cited
            for handle in (
                *item.bound_object_handles,
                *((item.author_object_handle,) if item.author_object_handle else ()),
            )
        }
        if owner is not None and owner != fallback and owner not in bound:
            rows.append(
                {
                    "index": index,
                    "owner": owner,
                    "basis_evidence": row.get("basis_evidence", []),
                    "source_bound_objects": sorted(bound),
                    "issue": "Goal owner lacks source binding or company-owner authority",
                }
            )
    return rows


def _validation_targets(error: Exception, proposal: dict[str, Any]) -> list[dict[str, str]]:
    """Keep a validator's exact existing row path when it supplied one."""
    from fyralis.providers.native_joint_repair import target_value

    paths: list[dict[str, str]] = []
    if isinstance(error, ValidationError):
        for issue in error.errors():
            loc = tuple(issue["loc"])
            if loc[:1] == ("response",):
                loc = loc[1:]
            if len(loc) >= 5 and loc[:1] == ("sources",) and isinstance(loc[1], int):
                if loc[2:4] == ("decisions", "proposals") and isinstance(loc[4], int):
                    paths.append({
                        "path": f"/identity_batch/sources/{loc[1]}/decisions/proposals/{loc[4]}",
                        "kind": "identity_proposal",
                    })
            elif len(loc) >= 2 and loc[:1] == ("objects",) and isinstance(loc[1], int):
                if len(loc) >= 4 and loc[2] == "beliefs" and isinstance(loc[3], int):
                    paths.append({
                        "path": f"/response/objects/{loc[1]}/beliefs/{loc[3]}",
                        "kind": "state_belief",
                    })
                elif len(loc) >= 4 and loc[2] == "remove" and isinstance(loc[3], int):
                    paths.append({
                        "path": f"/response/objects/{loc[1]}/remove/{loc[3]}",
                        "kind": "state_remove",
                    })
                elif len(loc) >= 3 and loc[2] == "object":
                    paths.append({
                        "path": f"/response/objects/{loc[1]}/object",
                        "kind": "object_owner",
                    })
                else:
                    paths.append({"path": f"/response/objects/{loc[1]}", "kind": "object_row"})
            elif len(loc) >= 2 and loc[0] == "goal_updates" and isinstance(loc[1], int):
                paths.append({"path": f"/response/goal_updates/{loc[1]}", "kind": "goal_row"})
            elif len(loc) >= 2 and loc[0] == "open_investigations" and isinstance(loc[1], int):
                paths.append({
                    "path": f"/response/open_investigations/{loc[1]}",
                    "kind": "opening_row",
                })
            elif len(loc) >= 2 and loc[0] == "investigation_decisions" and isinstance(
                loc[1], int
            ):
                paths.append({
                    "path": f"/response/investigation_decisions/{loc[1]}",
                    "kind": "investigation_decision_row",
                })
            elif loc[:1] == ("investigation_assessment",):
                paths.append({
                    "path": "/response/investigation_assessment",
                    "kind": "investigation_assessment",
                })
    elif isinstance(error_path := getattr(error, "path", None), str) and isinstance(
        error_kind := getattr(error, "kind", None), str
    ):
        paths.append({"path": error_path, "kind": error_kind})
    selected: list[dict[str, str]] = []
    for target in paths:
        try:
            target_value(proposal, target["path"])
        except ValueError:
            continue
        if target not in selected:
            selected.append(target)
    return selected


def _canonical_call_targets(
    errors: tuple[str, ...],
    response: SemanticTurnResponse,
    output: BeliefReconciliationOutput,
    proposal: dict[str, Any],
    normalized: dict[str, Any],
) -> list[dict[str, str]]:
    """Map each exact canonical call ordinal back to a saved proposal row."""
    if len(errors) != 1:
        return []
    match = re.match(r"^semantic_repair\[([\d,]+)\]\|", errors[0])
    if match is None:
        if errors[0].startswith("goal_") and len(output.goal_updates) == 1 and len(
            proposal.get("response", {}).get("goal_updates", [])
        ) == 1:
            return [{"path": "/response/goal_updates/0", "kind": "goal_row"}]
        return []
    ordinals = [int(item) for item in match[1].split(",")]
    issue_ordinals = [
        int(item) for item in re.findall(r"(?:\||,)call_(\d+):", errors[0])
    ]
    if not ordinals or ordinals != issue_ordinals:
        return []
    original = proposal.get("response", {})
    final = normalized.get("response", {})
    targets: list[dict[str, str]] = []
    for ordinal in ordinals:
        if not 1 <= ordinal <= len(response.calls):
            return []
        call = response.calls[ordinal - 1]
        target = None
        if isinstance(call, InvestigateCall):
            matches = [i for i, item in enumerate(output.open_investigations) if item == call]
            if len(matches) == 1 and matches[0] < len(original.get("open_investigations", [])):
                target = {
                    "path": f"/response/open_investigations/{matches[0]}",
                    "kind": "opening_row",
                }
        elif isinstance(call, GoalUpdateCall):
            matches = [i for i, item in enumerate(output.goal_updates) if item == call]
            if len(matches) == 1 and len(output.goal_updates) == len(
                original.get("goal_updates", [])
            ):
                target = {"path": f"/response/goal_updates/{matches[0]}", "kind": "goal_row"}
        elif isinstance(call, UpdateObjectStateCall):
            rows = final.get("objects", [])
            if len(rows) == len(original.get("objects", [])):
                matches = [
                    i for i, row in enumerate(rows) if row.get("object") == call.object.token
                ]
                if len(matches) == 1:
                    target = {"path": f"/response/objects/{matches[0]}", "kind": "object_row"}
        elif isinstance(
            call,
            (ContinueInvestigationCall, ResolveInvestigationCall, RejectInvestigationCall),
        ):
            rows = original.get("investigation_decisions", [])
            matches = [
                i for i, row in enumerate(rows)
                if row.get("investigation") == call.investigation.token
            ]
            if len(matches) == 1:
                target = {
                    "path": f"/response/investigation_decisions/{matches[0]}",
                    "kind": "investigation_decision_row",
                }
        if target is None:
            return []
        if target not in targets:
            targets.append(target)
    return targets


def _identity_issue_targets(
    issues: list[dict[str, Any]], proposal: dict[str, Any]
) -> list[dict[str, str]]:
    from fyralis.providers.native_joint_repair import target_value

    targets: list[dict[str, str]] = []
    for issue in issues:
        path = issue.get("path")
        if (
            not isinstance(path, list)
            or len(path) < 6
            or path[:2] != ["identity_batch", "sources"]
            or path[3:5] != ["decisions", "proposals"]
            or type(path[2]) is not int
            or type(path[5]) is not int
        ):
            return []
        kind = (
            "identity_mention"
            if len(path) == 7 and path[6] == "mention"
            else "identity_proposal"
        )
        selected = {
            "path": f"/identity_batch/sources/{path[2]}/decisions/proposals/{path[5]}"
            + ("/mention" if kind == "identity_mention" else ""),
            "kind": kind,
        }
        try:
            target_value(proposal, selected["path"])
        except ValueError:
            return []
        if selected not in targets:
            targets.append(selected)
    return targets


def _has_local_joint_review(proposal: dict[str, Any], feedback: dict[str, Any]) -> bool:
    from fyralis.providers.native_joint_repair import editable_rows

    if feedback.get("code") == "proposal_review_requires_full_repair":
        return False
    if feedback.get("new_investigations") or feedback.get("requires_inquiry_lookup"):
        # The existing full correction path can load inquiries and review new working context.
        # A row-only reviewer has no inquiry lookup capability.
        return False
    if feedback.get("targets"):
        return True
    code = feedback.get("code")
    if code == "new_context_requires_review":
        return True
    if code == "identity_rejected":
        return bool(editable_rows(proposal, feedback)["identity_rows"])
    if code == "canonical_admission_rejected":
        return bool(editable_rows(proposal, feedback)["goal_rows"])
    return False


def _identity_target_cards(
    targets: list[dict[str, str]], proposal: dict[str, Any], cards: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    identity = proposal.get("identity_batch")
    sources = identity.get("sources", []) if isinstance(identity, dict) else []
    selected: set[str] = set()
    for target in targets:
        match = re.match(r"^/identity_batch/sources/(\d+)/", target["path"])
        if match is not None and int(match[1]) < len(sources):
            selected.add(sources[int(match[1])]["source"])
    return [card for card in cards if card.get("source") in selected]


def _visible_markdown_source(content: str) -> tuple[str, tuple[int, ...]]:
    """Render inline link labels while retaining each visible character's raw offset."""
    visible: list[str] = []
    offsets: list[int] = []
    previous = 0
    for link in re.finditer(r"\[([^\[\]\n]+)\]\((?:https?://|/)[^)\n]+\)", content):
        visible.extend(content[previous : link.start()])
        offsets.extend(range(previous, link.start()))
        visible.extend(link.group(1))
        offsets.extend(range(link.start(1), link.end(1)))
        previous = link.end()
    visible.extend(content[previous:])
    offsets.extend(range(previous, len(content)))
    return "".join(visible), tuple(offsets)


def _speaker_quote_region(
    content: str, text: str, quote: str
) -> tuple[int, int, int] | None:
    """Locate one transcript turn when a speaker quote omits its lead-in.

    The model must still supply a substantial contiguous source passage under
    that same speaker. The returned bounds are raw speaker start, speaker end,
    and quoted-passage end; no semantic or fuzzy text matching is involved.
    """
    speaker, separator, body = quote.partition(":")
    body = body.strip()
    if (
        not separator
        or speaker.casefold() != text.casefold()
        or len(body) < 24
        or len(body.split()) < 5
        or "\n" in body
    ):
        return None
    found: list[tuple[int, int, int]] = []
    for match in re.finditer(r"(?m)^([^\n:]+):[ \t]*", content):
        if match.group(1).casefold() != speaker.casefold():
            continue
        line_end = content.find("\n", match.end())
        if line_end < 0:
            line_end = len(content)
        line = content[match.end() : line_end]
        start = line.casefold().find(body.casefold())
        if start < 0 or (start > 0 and line[start - 1].isalnum()):
            continue
        if len(body) < 48 and start > 16:
            continue
        if start + len(body) < len(line) and line[start + len(body)].isalnum():
            continue
        if line.casefold().find(body.casefold(), start + 1) >= 0:
            return None
        found.append(
            (match.start(), match.start(1) + len(speaker), match.end() + start + len(body))
        )
    return found[0] if len(found) == 1 else None


def _punctuation_variant_spans(
    content: str, quote: str
) -> tuple[tuple[int, int], ...]:
    """Find raw spans with the same words when a quoted comma or stop differs."""
    words = re.findall(r"\w+", quote)
    if not words:
        return ()
    pattern = r"(?<!\w)" + r"\W+".join(map(re.escape, words)) + r"(?!\w)"
    return tuple(
        match.span(1)
        for match in re.finditer(r"(?=(" + pattern + r"))", content)
    )


def _first_letter_quote_spans(
    content: str, quote: str
) -> tuple[tuple[int, int], ...]:
    """Locate an otherwise exact quote with only its first word's case changed."""
    word = re.match(r"[A-Za-z]+", quote)
    if word is None or len(word.group()) < 2 or word.group().isupper():
        return ()
    if "://" in quote or "@" in quote:
        return ()
    variant = quote[0].swapcase() + quote[1:]
    return tuple(
        (start, end)
        for start, end in source_spans(content, variant)
        if start == 0 or not (content[start - 1].isalnum() or content[start - 1] == "_")
    )


def _raw_support_quote(
    content: str, quote: str | None, start: int, end: int
) -> str:
    if quote is None:
        return content[start:end]
    regions = tuple(source_spans(content, quote))
    if not regions:
        regions = _punctuation_variant_spans(content, quote)
    if not regions:
        regions = _first_letter_quote_spans(content, quote)
    if not regions:
        visible, offsets = _visible_markdown_source(content)
        regions = tuple(
            (offsets[left], offsets[right - 1] + 1)
            for left, right in source_spans(visible, quote)
        )
    if not regions:
        speaker = _speaker_quote_region(content, content[start:end], quote)
        if speaker is not None and speaker[:2] == (start, end):
            return content[speaker[0] : speaker[2]]
    containing = {(left, right) for left, right in regions if left <= start and end <= right}
    if len(containing) != 1:
        raise IdentityValidationError("identity support quote has no unique raw source span")
    left, right = containing.pop()
    return content[left:right]


def _titlecase_name_spans(source: str, text: str) -> tuple[tuple[int, int], ...]:
    """Locate a title-cased name whose source words differ only in initial case."""
    if not re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)+", text):
        return ()
    spans = []
    for match in re.finditer(re.escape(text), source, flags=re.IGNORECASE):
        raw = match.group()
        if any(
            actual != expected
            and (
                (index != 0 and text[index - 1] != " ")
                or actual.lower() != expected.lower()
            )
            for index, (actual, expected) in enumerate(zip(raw, text, strict=True))
        ):
            continue
        start, end = match.span()
        if start > 0 and (source[start - 1].isalnum() or source[start - 1] == "_"):
            continue
        if end < len(source) and (source[end].isalnum() or source[end] == "_"):
            continue
        spans.append((start, end))
    return tuple(spans)


def _wire_span(
    content: str, text: str, quote: str | None, occurrence: int | None
) -> tuple[int, int]:
    spans = tuple(
        (start, end)
        for start, end in source_spans(content, text)
        if not (
            start > 0
            and (content[start - 1].isalnum() or content[start - 1] == "_")
            and (content[start].isalnum() or content[start] == "_")
        )
        and not (
            end < len(content)
            and (content[end].isalnum() or content[end] == "_")
            and (content[end - 1].isalnum() or content[end - 1] == "_")
        )
    )
    if quote is not None:
        quotes = tuple(source_spans(content, quote))
        if not quotes and occurrence is None:
            quotes = _punctuation_variant_spans(content, quote)
        if not quotes and occurrence is None:
            quotes = _first_letter_quote_spans(content, quote)
        rendered_quotes: tuple[tuple[int, int], ...] = ()
        visible = ""
        offsets: tuple[int, ...] = ()
        if not quotes and occurrence is None:
            visible, offsets = _visible_markdown_source(content)
            rendered_quotes = tuple(source_spans(visible, quote))
            if rendered_quotes:
                # A reader can quote an inline Markdown link as visible text.
                # Resolve only a unique rendering and keep support on raw bytes.
                quotes = tuple(
                    (offsets[start], offsets[end - 1] + 1)
                    for start, end in rendered_quotes
                )
                visible_mentions = tuple(
                    (start, end)
                    for start, end in source_spans(visible, text)
                    if not (
                        start > 0
                        and (visible[start - 1].isalnum() or visible[start - 1] == "_")
                        and (visible[start].isalnum() or visible[start] == "_")
                    )
                    and not (
                        end < len(visible)
                        and (visible[end].isalnum() or visible[end] == "_")
                        and (visible[end - 1].isalnum() or visible[end - 1] == "_")
                    )
                    and any(qs <= start and end <= qe for qs, qe in rendered_quotes)
                )
                spans = tuple(
                    (offsets[start], offsets[end - 1] + 1)
                    for start, end in visible_mentions
                )
            else:
                speaker = _speaker_quote_region(content, text, quote)
                if speaker is not None:
                    spans = (speaker[:2],)
                    quotes = ((speaker[0], speaker[2]),)
        if occurrence is None and re.match(r"#{1,6} ", quote):
            # A first-level Markdown heading is not a second occurrence merely
            # because its bytes also start inside a deeper heading marker.
            # Explicit occurrence remains indexed against the raw source.
            quotes = tuple(
                (start, end)
                for start, end in quotes
                if not re.fullmatch(
                    r" {0,3}#+", content[content.rfind("\n", 0, start) + 1 : start]
                )
            )
        same_link = occurrence is None and any(
            quotes and all(link.start() <= start and end <= link.end() for start, end in quotes)
            for link in re.finditer(r"\[(https?://[^\s|\]]+)\|\1\|smart-link\]", content)
        )
        if not quotes or (occurrence is None and len(quotes) != 1 and not same_link):
            raise IdentityValidationError(
                "identity quote must occur exactly once in the issued source"
            )
        spans = tuple(
            (start, end)
            for start, end in spans
            if any(quote_start <= start and end <= quote_end for quote_start, quote_end in quotes)
        )
        if not spans:
            # Match the ordinary anchor's first-letter policy inside the exact
            # quote. Canonical proposals retain the actual source spelling.
            variants = {text[:1].lower() + text[1:], text[:1].upper() + text[1:]}
            anchored_source = visible if rendered_quotes else content
            anchored_quotes = rendered_quotes if rendered_quotes else quotes
            variant_spans = {
                (start, end)
                for variant in variants
                for start, end in source_spans(anchored_source, variant)
                if any(qs <= start and end <= qe for qs, qe in anchored_quotes)
                and not (
                    start > 0
                    and (anchored_source[start - 1].isalnum() or anchored_source[start - 1] == "_")
                    and (anchored_source[start].isalnum() or anchored_source[start] == "_")
                )
                and not (
                    end < len(anchored_source)
                    and (anchored_source[end].isalnum() or anchored_source[end] == "_")
                    and (anchored_source[end - 1].isalnum() or anchored_source[end - 1] == "_")
                )
            }
            spans = tuple(
                sorted(
                    (offsets[start], offsets[end - 1] + 1)
                    if rendered_quotes
                    else (start, end)
                    for start, end in variant_spans
                )
            )
        if not spans and occurrence is None:
            # Transcript styling can lowercase every word of a proper name.
            # Keep the raw spelling/offset, and only accept one mention inside
            # the same unique quote. Acronyms, URLs and altered words stay strict.
            name_spans = (
                (start, end)
                for start, end in _titlecase_name_spans(anchored_source, text)
                if any(qs <= start and end <= qe for qs, qe in anchored_quotes)
            )
            spans = tuple(
                (offsets[start], offsets[end - 1] + 1)
                if rendered_quotes
                else (start, end)
                for start, end in name_spans
            )
    if occurrence is None and len(spans) > 1:
        # Two renderings of one identical-target/label link are one logical mention.
        for link in re.finditer(r"\[(https?://[^\s|\]]+)\|\1\|smart-link\]", content):
            if all(link.start() <= start and end <= link.end() for start, end in spans):
                spans = spans[:1]
                break
    if occurrence is None and len(spans) != 1:
        raise IdentityValidationError("identity locator must distinguish one whole-token mention")
    index = (occurrence or 1) - 1
    if index >= len(spans):
        raise IdentityValidationError(
            "identity whole-token occurrence is absent from the issued source"
        )
    return spans[index]


class SharedIdentityBatchRunner:
    """One bounded provider session followed by the real semantic admission pipeline.

    A caller stages sources with append_for_identity first. Accepted identities are replayed,
    never regenerated. This entry point intentionally handles only held ASSIMILATE routes.
    """

    def __init__(
        self,
        app: RuntimeApplication,
        model: SharedBatchModel,
        config: SemanticExecutionConfig,
        *,
        execution_mode: str = "native",
        fault: Callable[[str], None] | None = None,
    ) -> None:
        if app.identities is None:
            raise ValueError("shared identity service is required")
        if execution_mode not in {"native", "rebased"}:
            raise ValueError("unknown shared identity execution mode")
        self.app, self.model, self.config = app, model, config
        self.identity_selectors = bool(getattr(model, "supports_identity_selectors", False))
        self.atomic_joint = (
            self.identity_selectors
            and bool(getattr(model, "supports_atomic_joint_submission", False))
            and execution_mode == "native"
        )
        self.execution_mode = execution_mode
        self.sessions = SharedIdentitySessions(app.connect)
        self.fault = fault or (lambda _: None)

    def _authorize_replay(self, batch: AssimilationBatch, principal: PrincipalContext) -> None:
        outcome = batch.terminal_outcome
        if outcome is None:
            return
        snapshot = batch.current_attempt.retrieval_snapshot
        inquiries = self.app.journal.investigation_context(
            batch.tenant_id, outcome.semantic_run_id
        )
        if inquiries is not None:
            if snapshot is None:
                raise ValueError("Inquiry receipt is missing its authorization snapshot")
            self.app.investigations.reauthorize_activation(
                batch.tenant_id, principal, snapshot, inquiries
            )
        if snapshot is None:
            raise ValueError("Goal receipt is missing its authorization snapshot")
        for receipt in self.app.journal.goal_lookup_receipts(
            batch.tenant_id, outcome.semantic_run_id
        ):
            verify_goal_lookup_receipt(
                self.app.goals, batch.tenant_id, principal, snapshot, receipt
            )
        if outcome.goal_receipt is None:
            return
        versions = outcome.goal_receipt.versions
        visible = self.app.goals.load(
            batch.tenant_id,
            principal,
            snapshot,
            goal_ids=tuple(v.goal_id for v in versions),
            publication_sequence=max(v.publication_sequence for v in versions),
        )
        if {v.version_id for v in visible.goals} != {v.version_id for v in versions}:
            raise ValueError("Goal receipt support is no longer visible")

    def run(
        self,
        principal: PrincipalContext,
        sources: tuple[EvidenceId, ...],
        *,
        route_event_ids: tuple[str, ...] | None = None,
    ) -> AssimilationBatchWorkResult:
        maximum = 8 if route_event_ids is None else 100
        if not 1 <= len(sources) <= maximum or len(set(sources)) != len(sources):
            raise ValueError(f"one to {maximum} distinct sources required")
        if route_event_ids is not None and (
            len(route_event_ids) != len(sources) or len(set(route_event_ids)) != len(sources)
        ):
            raise ValueError("frozen routes must exactly cover the requested sources")
        tenant = principal.tenant_id
        if (
            RunCapability.GOAL in self.app.normal_write_capabilities
            and getattr(self.model, "requires_core_goal_participation_review", False)
            and not callable(getattr(self.model, "review_core_goal_participation", None))
        ):
            raise SemanticModelPreflightError("core_goal_participation_review_unavailable")
        if (
            RunCapability.GOAL in self.app.normal_write_capabilities
            and getattr(self.model, "requires_core_goal_participation_review", False)
            and not self.atomic_joint
        ):
            raise SemanticModelPreflightError("core_goal_participation_requires_atomic_joint")
        spec: dict[str, Any] = {
            "principal": principal.model_dump(mode="json"),
            "sources": list(sources),
            "config": self.config.model_dump(mode="json"),
            "contract": "shared-identity-batch-v5-sparse-rebased"
            if self.identity_selectors and self.execution_mode == "rebased"
            else "shared-identity-batch-v27-local-first-repair"
            if self.atomic_joint
            else "shared-identity-batch-v21-full-wire-host-fixes"
            if self.identity_selectors
            else "shared-identity-batch-v2-rebased"
            if self.execution_mode == "rebased"
            else "shared-identity-batch-v1",
        }
        if RunCapability.GOAL in self.app.normal_write_capabilities:
            spec["goal_contract"] = "goal-v2"
            if getattr(self.model, "requires_core_goal_participation_review", False):
                spec["contract"] = "shared-identity-batch-v31-participant-correction"
        if route_event_ids is not None:
            spec["frozen_route_event_ids"] = list(route_event_ids)
        previous = self.sessions.find(tenant, spec)
        if previous is not None:
            batch = self.app.assimilation_batches.get_batch(tenant, previous)
            assert batch is not None
            # Authorize even a receipt-only replay.
            if any(self.app.evidence.get(tenant, source, principal) is None for source in sources):
                raise ValueError("shared source no longer visible")
            if batch.status in {
                AssimilationStatus.COMPLETE,
                AssimilationStatus.FAILED,
            } and self.app.evidence.outbox_batch_published(
                tenant, tuple(m.event_id for m in batch.members)
            ):
                self._authorize_replay(batch, principal)
                return AssimilationBatchWorkResult(batch=batch, acknowledged=True, replayed=True)
        owner = f"shared:{uuid4()}"
        until = datetime.now(UTC) + self.app.workflow_lease_duration
        if not self.app.assimilation_batches.claim_tenant(tenant, owner, until):
            raise ValueError("tenant assimilation is already owned")

        def renew_ownership() -> None:
            self.app.database_scope.renew_owned(self.app.workflow_lease_duration)

        events: tuple[EvidenceRouteEvent, ...] = ()
        batch = None
        try:
            with self.app.database_scope.owned(str(tenant), owner):
                events = (
                    self.app.evidence.claim_identity_sources(tenant, sources, owner, until)
                    if route_event_ids is None
                    else self.app.evidence.claim_outbox_events(
                        tenant, route_event_ids, owner, until
                    )
                )
                if {event.evidence_id for event in events} != set(sources):
                    if route_event_ids is None:
                        raise ValueError(
                            "shared batch requires fresh held sources for this capability selection"
                        )
                    raise ValueError("claimed frozen routes differ from requested sources")
                if len(events) != len(sources):
                    raise ValueError(
                        "shared batch requires fresh held sources for this capability selection"
                    )
                # Submission order can differ from route order when timestamps tie.
                # Keep the caller spec for replay lookup; execute canonical frozen membership.
                events = tuple(sorted(events, key=lambda event: (event.created_at, event.event_id)))
                sources = tuple(event.evidence_id for event in events)
                if previous is not None:
                    self.app.assimilation_batches.continue_interrupted(tenant, previous)
                batch = self.app.assimilation_batches.begin_or_load(
                    events,
                    principal,
                    self.config,
                    2,
                    policy_id=spec["contract"],
                    target_size=len(sources),
                )
                if batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                    self.app.evidence.acknowledge_outbox_batch(
                        tenant, tuple(e.event_id for e in events), owner
                    )
                    self._authorize_replay(batch, principal)
                    return AssimilationBatchWorkResult(
                        batch=batch, acknowledged=True, replayed=True
                    )
                if tuple(m.evidence_id for m in batch.members) != sources:
                    raise ValueError("shared source order differs from frozen batch")
                bootstrap = BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=batch.current_attempt.semantic_run_id,
                    trigger_evidence_ids=sources,
                    budget=RetrievalBudget(
                        max_results=10, max_characters=self.config.bootstrap_max_characters
                    ),
                )
                saved = self.sessions.load(tenant, batch.batch_id)
                initial = None
                if saved is None:
                    initial = self.app.retrieval.bootstrap(tenant, principal, bootstrap)
                    saved = self.sessions.begin(
                        tenant, batch.batch_id, spec, initial.snapshot.model_dump(mode="json")
                    )
                snapshot = RetrievalSnapshot.model_validate_json(json.dumps(saved["snapshot"]))
                if snapshot.scope_id != bootstrap.scope_id:
                    raise ValueError(
                        "Shared semantic attempt is terminal. Start a reviewed retry; "
                        "original receipts are preserved."
                    )
                session = _BatchSession(
                    self,
                    principal,
                    sources,
                    batch.batch_id,
                    bootstrap,
                    snapshot,
                    saved,
                    initial_context=initial,
                )

                if saved["final"] is None:
                    session.restore_prefix()
                    turn, cards = self.prepare_context(session)

                    def guarded(callback: Callable[..., Any]) -> Callable[..., Any]:
                        def invoke(*args: Any, **kwargs: Any) -> Any:
                            # Host sleep advances the database clock while pausing the
                            # local provider deadline. MCP callbacks run on worker threads,
                            # so restore ownership there before renewing or touching storage.
                            with self.app.database_scope.owned(str(tenant), owner):
                                renew_ownership()
                                try:
                                    return callback(*args, **kwargs)
                                except SemanticRunLeaseLost as error:
                                    raise SemanticHostDefect(
                                        "shared_worker_ownership_lost"
                                    ) from error
                                except RetrievalBudgetExceeded as error:
                                    raise SemanticHostDefect(
                                        "mandatory_context_budget_exceeded"
                                    ) from error

                        return invoke

                    options: dict[str, Any] = {}
                    if (
                        isinstance(self.model, InvestigationLookupModel)
                        and self.model.supports_investigation_lookup
                    ):
                        options["lookup_investigations"] = guarded(session.lookup_investigations)
                    if getattr(self.model, "supports_proposal_validation", False):
                        options["validate_proposal"] = guarded(session.validate_proposal)
                    if getattr(self.model, "supports_state_checkpoint", False):
                        options.update(
                            state_checkpoint=guarded(session.checkpoint_state),
                            restored_state=session.state_draft,
                        )
                    if getattr(self.model, "supports_goal_lookup", False):
                        options["lookup_goals"] = guarded(session.lookup_goals)
                    renew_ownership()
                    if self.atomic_joint:
                        return self._run_atomic_native(
                            session,
                            cards,
                            batch,
                            events,
                            owner,
                            guarded,
                            renew_ownership,
                        )
                    if self.execution_mode == "rebased":
                        output = self._run_rebased(session, cards)
                    else:
                        output = self.model.reconcile_identity_batch(
                            turn,
                            cards,
                            guarded(session.search),
                            guarded(session.apply),
                            guarded(session.lookup),
                            guarded(session.turn),
                            **options,
                        )
                    renew_ownership()
                    if not session.ready:
                        empty_decisions = (
                            IdentityWireBatchDecisions(sources=(), finish=True)
                            if self.identity_selectors
                            else IdentityBatchDecisions(sources=(), finish=True)
                        )
                        result = session.apply(empty_decisions)
                        if not result.get("state_ready"):
                            raise ValueError(f"identity incomplete: {result}")
                    final = {
                        "snapshot": session.snapshot.model_dump(mode="json"),
                        "output": output.model_dump(mode="json"),
                    }
                    compile_reconciliation(reconciliation_request(session.turn()), output)
                    self.sessions.record_final(tenant, batch.batch_id, final)
                else:
                    final = saved["final"]
                session.snapshot = RetrievalSnapshot.model_validate_json(
                    json.dumps(final["snapshot"])
                )
                request = session.request()
                output = BeliefReconciliationOutput.model_validate_json(json.dumps(final["output"]))
                self.app.assimilation_batches.record_snapshot(
                    tenant,
                    batch.batch_id,
                    request.semantic_run_id,
                    request.context.snapshot,
                )
                with self.app.semantic_loop.conversation(request) as conversation:
                    if conversation.turn is not None:
                        response = compile_reconciliation(
                            reconciliation_request(conversation.turn.current_turn()), output
                        )
                        conversation.accept(response)
                    outcome = self.app.semantic_loop.finish_conversation(conversation)
                self.fault("after_state_commit")
                if outcome.disposition == SemanticDisposition.FAILED_RETRYABLE:
                    # This frozen shared semantic session is terminal. A new semantic
                    # attempt needs an explicit reassessment, not relabelled session bytes.
                    batch = self.app.assimilation_batches.record_exhausted(
                        tenant,
                        batch.batch_id,
                        outcome.semantic_run_id,
                        outcome.error_code or "shared_semantic_reassessment_required",
                        outcome=outcome,
                    )
                else:
                    batch = self.app.assimilation_batches.record_outcome(
                        tenant, batch.batch_id, outcome
                    )
                self.fault("after_batch_receipt")
                if batch.status not in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                    return AssimilationBatchWorkResult(batch=batch, acknowledged=False)
                self.app.evidence.acknowledge_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
                return AssimilationBatchWorkResult(
                    batch=batch, acknowledged=True, replayed=outcome.replayed
                )
        except SemanticRunLeaseLost:
            # The new owner is solely responsible for recovery. Never settle its work.
            raise
        except Exception as error:
            if batch is not None:
                # An external provider/tool wait can outlive the prior deadline. Reclaim
                # only the still-owned lease so cleanup can durably record the interruption;
                # renew_owned refuses to cross a replacement owner's claim.
                with self.app.database_scope.owned(str(tenant), owner):
                    renew_ownership()
                    current = self.app.assimilation_batches.get_batch(tenant, batch.batch_id)
                    if current is not None and current.status == AssimilationStatus.RUNNING:
                        code = type(error).__name__
                        ownership_interruption = (
                            isinstance(error, SemanticHostDefect)
                            and str(error) == "shared_worker_ownership_lost"
                        )
                        if ownership_interruption:
                            self.app.assimilation_batches.record_retryable_error(
                                tenant,
                                batch.batch_id,
                                batch.current_attempt.semantic_run_id,
                                "shared_worker_ownership_lost",
                            )
                        elif isinstance(
                            error,
                            (
                                RetrievalBudgetExceeded,
                                SemanticHostDefect,
                                SemanticModelPreflightError,
                                _AtomicJointRepairExhausted,
                            ),
                        ):
                            self.app.assimilation_batches.record_exhausted(
                                tenant, batch.batch_id, batch.current_attempt.semantic_run_id, code
                            )
                        else:
                            self.app.assimilation_batches.record_retryable_error(
                                tenant, batch.batch_id, batch.current_attempt.semantic_run_id, code
                            )
            raise
        finally:
            if events:
                self.app.evidence.release_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
            self.app.assimilation_batches.release_tenant(tenant, owner)

    def prepare_context(
        self, session: "_BatchSession"
    ) -> tuple[SemanticTurnRequest, list[dict[str, Any]]]:
        """Prepare the native input through existing authorized readers and session receipts.

        Qualification may use read-only company connections with a local receipt sink;
        this method neither invokes a model nor publishes company understanding.
        """
        tenant, principal, snapshot = session.tenant, session.principal, session.snapshot
        initial_contexts: dict[str, IdentityContext] = {}
        affiliation_candidates: dict[str, tuple[IdentityCandidate, ...]] = {}
        seeded_ids: list[ObjectId] = []
        if self.identity_selectors and self.execution_mode == "native":
            assert self.app.identities is not None
            visible_names = self.app.identities.visible_exact_names(tenant, principal)
            for ref, source in session.refs.items():
                context = self.app.identities.preview_exact_source_names(
                    tenant,
                    principal,
                    source,
                    as_of_sequence=session.snapshot.evidence_cutoff_sequence,
                    visible_names=visible_names,
                )
                # Email domains are cheap affiliation hints, never identity
                # bindings or evidence that the speaker speaks for the company.
                domain_stems = {
                    domain.split(".", 1)[0].casefold()
                    for domain in re.findall(
                        r"[\w.+-]+@([\w.-]+\.[a-zA-Z]{2,})",
                        context.trigger.text,
                    )
                }
                affiliation_names = tuple(
                    name
                    for name in visible_names
                    if len(name) >= 6
                    and re.sub(r"[^a-z0-9]", "", name.casefold()) in domain_stems
                )[:8]
                affiliation = (
                    tuple(
                        candidate
                        for candidate in self.app.identities.preview_compact(
                            tenant,
                            principal,
                            source,
                            names=affiliation_names,
                            as_of_sequence=session.snapshot.evidence_cutoff_sequence,
                            exact_names_only=True,
                        ).candidates
                        if candidate.kind == ObjectKind.ORGANIZATION
                    )
                    if affiliation_names
                    else ()
                )
                affiliation_candidates[ref] = affiliation
                if affiliation:
                    context = context.model_copy(
                        update={
                            "candidates": tuple(
                                {
                                    candidate.object_id: candidate
                                    for candidate in (
                                        *context.candidates,
                                        *affiliation,
                                    )
                                }.values()
                            )
                        }
                    )
                initial_contexts[ref] = context
                linked = [
                    identifier
                    for hint in (context.trigger, *context.context)
                    for identifier in (
                        *((hint.author_object_id,) if hint.author_object_id else ()),
                        *(
                            identifier
                            for prior in hint.prior_bindings
                            if prior.status == "resolved"
                            for identifier in prior.object_ids
                        ),
                    )
                ]
                for identifier in (
                    *(candidate.object_id for candidate in affiliation),
                    *linked,
                    *(c.object_id for c in context.candidates),
                ):
                    if identifier not in seeded_ids:
                        seeded_ids.append(identifier)
            if seeded_ids:
                session.bootstrap = session.bootstrap.model_copy(
                    update={
                        "object_ids": tuple(
                            dict.fromkeys((*session.bootstrap.object_ids, *seeded_ids))
                        )
                    }
                )
                session._bootstrap_context = None
                session.save_recovery()
        turn = session.turn()
        projected = reconciliation_request(turn, identity_pending=True)
        evidence = projected.model_dump(mode="json")["evidence"]
        catalog_handles = {item.object.token for item in projected.object_catalog}
        cards = []
        assert self.app.identities is not None
        for ref, source in session.refs.items():
            context = initial_contexts.get(ref) or self.app.identities.preview_compact(
                tenant,
                principal,
                source,
                names=() if self.identity_selectors else None,
                as_of_sequence=session.snapshot.evidence_cutoff_sequence,
            )
            initial_exact = (
                tuple(
                    c
                    for c in context.candidates
                    if c.object_id in seeded_ids
                    and c.object_id
                    not in {
                        candidate.object_id
                        for candidate in affiliation_candidates.get(ref, ())
                    }
                )
                if ref in initial_contexts
                else ()
            )
            if ref in initial_contexts:
                context = context.model_copy(
                    update={
                        "candidates": tuple(
                            {
                                c.object_id: c
                                for c in (
                                    *initial_exact,
                                    *affiliation_candidates.get(ref, ()),
                                )
                            }.values()
                        )
                    }
                )
            hint_candidates = list(context.candidates)
            if self.identity_selectors:
                known = {candidate.object_id for candidate in hint_candidates}
                hinted: list[ObjectId] = []
                for source_hint in (context.trigger, *context.context):
                    references = []
                    if source_hint.author_object_id is not None:
                        references.append(source_hint.author_object_id)
                    for prior in source_hint.prior_bindings:
                        if prior.status == "resolved":
                            references.extend(prior.object_ids)
                    for identifier in references:
                        if identifier not in known:
                            hinted.append(identifier)
                            known.add(identifier)
                if hinted:
                    explicit = self.app.identities.preview_compact(
                        tenant,
                        principal,
                        source,
                        candidate_ids=tuple(hinted[:64]),
                        as_of_sequence=snapshot.evidence_cutoff_sequence,
                    )
                    hint_candidates = [*explicit.candidates, *hint_candidates]
            # Initial native context contains source facts and exact prior/native
            # hints, never a source-wide lexical candidate page.
            prompt_context = context.model_copy(
                update={
                    "candidates": (),
                    "candidate_coverage_complete": False,
                    "checked_candidate_names": (),
                }
            )
            card = compact_identity_context(prompt_context, evidence)
            source_item = self.app.evidence.get(tenant, source, principal)
            if source_item is None:
                raise IdentityValidationError("identity source is no longer visible")
            delivered_start = context.trigger.source_start or 0
            delivered_end = delivered_start + len(context.trigger.text)
            if source_item.candidate.content[
                delivered_start:delivered_end
            ] != context.trigger.text:
                raise IdentityValidationError(
                    "delivered identity source differs from its raw revision"
                )
            passages = issue_passages(
                ref,
                source_item.candidate.content,
                start=delivered_start,
                end=delivered_end,
            )
            session.issued_passages[ref] = {
                item.handle: item for item in passages
            }
            card["passages"] = [
                item.card(source_item.candidate.content) for item in passages
            ]
            if self.identity_selectors:
                for field in (
                    "candidates",
                    "candidate_coverage_complete",
                    "checked_candidate_names",
                ):
                    card.pop(field, None)
            session.issued_evidence.update(
                str(s.evidence_id) for s in (context.trigger, *context.context)
            )
            # Exact source hints are already visible and can be used without
            # publishing the broad lexical candidate page.
            hinted_ids = []
            for source_hint in (context.trigger, *context.context):
                if source_hint.author_object_id is not None:
                    hinted_ids.append(source_hint.author_object_id)
                for prior in source_hint.prior_bindings:
                    if prior.status == "resolved":
                        hinted_ids.extend(prior.object_ids)
            if self.identity_selectors:
                hint_cards = session.offer_candidates(ref, hint_candidates)
            else:
                session.issue(hinted_ids)
            card.update(
                source=ref,
                accepted=ref in session.accepted,
                pending_decisions=session.pending.get(ref),
                pending_issue=session.issues.get(ref),
                withdrawal_reason=session.withdrawals.get(ref),
                **(
                    {
                        "accepted_local_references": [
                            f"{ref}/{local}" for local in session.mappings.get(ref, {})
                        ]
                    }
                    if self.identity_selectors
                    else {"local_to_object_ids": session.mappings.get(ref, {})}
                ),
            )
            if self.identity_selectors:
                by_object = {
                    str(candidate.object_id): choice["selector"]
                    for candidate, choice in zip(
                        hint_candidates, hint_cards, strict=True
                    )
                }
                by_selector = {choice["selector"]: choice for choice in hint_cards}
                if ref in initial_contexts:
                    card["initial_exact_candidates"] = [
                        by_selector[by_object[str(candidate.object_id)]]
                        for candidate in initial_exact
                    ]
                    card["initial_exact_lookup_complete"] = False
                    card["initial_affiliation_candidates"] = [
                        by_selector[by_object[str(candidate.object_id)]]
                        for candidate in affiliation_candidates.get(ref, ())
                    ]
                for source_card in (card["trigger"], *card["context"]):
                    author = source_card.pop("author_object_id", None)
                    if author is not None:
                        selector = by_object.get(str(author))
                        if selector is not None:
                            source_card["author_candidate"] = by_selector[selector]
                    for prior in source_card.get("prior_bindings", []):
                        ids = prior.pop("object_ids", [])
                        prior["candidates"] = [
                            by_selector[by_object[str(identifier)]]
                            for identifier in ids
                            if str(identifier) in by_object
                        ]
                        prior["unissued_referent_count"] = len(ids) - len(
                            prior["candidates"]
                        )
                if self.atomic_joint:
                    linked_handles = {
                        selector: handle
                        for selector, object_id in session.candidate_selectors[
                            ref
                        ].items()
                        if (
                            handle := make_run_handle(
                                tenant,
                                session.snapshot,
                                HandleKind.OBJECT,
                                object_id,
                            ).token
                        )
                        in catalog_handles
                    }
                    _link_initial_candidates(card, by_selector, linked_handles)
            cards.append(card)
        session.fence()
        return turn, cards

    def _run_atomic_native(
        self,
        session: "_BatchSession",
        cards: list[dict[str, Any]],
        batch: AssimilationBatch,
        events: tuple[EvidenceRouteEvent, ...],
        owner: str,
        guarded: Callable[[Callable[..., Any]], Callable[..., Any]],
        renew_ownership: Callable[[], None],
    ) -> AssimilationBatchWorkResult:
        """Interpret outside the transaction; publish the accepted joint decision once."""
        from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
        from fyralis.semantic_loop import question_review
        from fyralis.semantic_loop.belief_reconciliation import resolve_initial_state

        propose = getattr(self.model, "propose_atomic_joint_batch", None)
        if propose is None:
            raise SemanticModelPreflightError("atomic_joint_provider_unavailable")
        selector_digest = _digest(
            {
                card["source"]: card.get("passages", ())
                for card in cards
            }
        )
        tenant = session.tenant
        initial_investigation_catalog = (
            self.app.semantic_loop.initial_investigation_catalog(session.request())
        )
        if initial_investigation_catalog["complete"]:
            session.inquiry_lookup_ids.update(
                item["investigation_id"] for item in initial_investigation_catalog["items"]
            )
            session.save_recovery()
        max_attempts = 3
        for attempt in range(max_attempts):
            draft = session.state_draft or {}
            completed_attempts = int(draft.get("attempt", 0))
            reviewed_state_ids = set(draft.get("reviewed_state_ids", []))
            reviewed_goal_ids = set(draft.get("reviewed_goal_ids", []))
            reviewed_investigation_ids = set(draft.get("reviewed_investigation_ids", []))
            prior_feedback = draft.get("feedback") or {}
            if prior_feedback.get("code") == "new_context_requires_review":
                reviewed_state_ids.update(
                    item["belief"]["token"] for item in prior_feedback.get("new_state", [])
                )
                reviewed_goal_ids.update(
                    item["handle"]["token"] for item in prior_feedback.get("new_goals", [])
                )
                reviewed_investigation_ids.update(
                    item["handle"]["token"]
                    for item in prior_feedback.get("new_investigations", [])
                )
            if (
                draft.get("atomic_joint_status") == "rejected"
                and completed_attempts >= max_attempts
            ):
                raise _AtomicJointRepairExhausted("atomic joint proposal exhausted its repair allowance")
            if draft.get("atomic_joint_status") == "rejected" and attempt < completed_attempts:
                continue
            if draft.get("atomic_joint_status") == "candidate" and attempt + 1 < completed_attempts:
                continue
            if (
                draft.get("atomic_joint_status") == "candidate"
                and draft.get("attempt") == attempt + 1
            ):
                proposal = draft["proposal"]
            else:
                feedback = draft.get("feedback") if attempt else None
                initial_turn = session.turn()
                review = getattr(self.model, "review_atomic_joint_proposal", None)
                if (
                    feedback is not None
                    and _has_local_joint_review(draft["proposal"], feedback)
                    and callable(review)
                ):
                    proposal = review(initial_turn, draft["proposal"], feedback)
                    renew_ownership()
                    if proposal is None:
                        session.state_draft = {
                            **draft,
                            "atomic_joint_status": "rejected",
                            "attempt": attempt + 1,
                            "feedback": {
                                **feedback,
                                "code": "proposal_review_requires_full_repair",
                            },
                        }
                        session.save_recovery()
                        if attempt + 1 == max_attempts:
                            raise _AtomicJointRepairExhausted("atomic joint proposal exhausted its repair allowance")
                        continue
                else:
                    proposal = propose(
                        initial_turn,
                        cards,
                        guarded(partial(
                            session.search,
                            initially_visible_evidence_handles=initial_turn.model_evidence_handles,
                        )),
                        guarded(session.lookup),
                        guarded(session.turn),
                        lookup_investigations=guarded(session.lookup_investigations),
                        initial_investigation_catalog=initial_investigation_catalog,
                        lookup_goals=(guarded(session.lookup_goals)
                                      if RunCapability.GOAL in session.request().capabilities
                                      else None),
                        repair_feedback=(
                            {**feedback, "rejected_proposal": draft["proposal"]}
                            if feedback is not None else None
                        ),
                    )
                renew_ownership()
                if not isinstance(proposal, dict):
                    raise ValueError("atomic joint provider returned no proposal")
                session.state_draft = {
                    "atomic_joint_status": "candidate",
                    "attempt": attempt + 1,
                    "proposal": proposal,
                    "core_participation_review": draft.get("core_participation_review"),
                    "selector_digest": selector_digest,
                    "reviewed_state_ids": sorted(reviewed_state_ids),
                    "reviewed_goal_ids": sorted(reviewed_goal_ids),
                    "reviewed_investigation_ids": sorted(reviewed_investigation_ids),
                }
                session.save_recovery()
            initial_context = reconciliation_request(session.turn(), identity_pending=True)
            seen_state = {
                belief.belief.token
                for item in initial_context.objects
                for belief in item.beliefs
            }
            seen_state.update(reviewed_state_ids)
            seen_goals = {item.handle.token for item in initial_context.goals}
            seen_goals.update(reviewed_goal_ids)
            seen_investigations = {
                item.handle.token for item in initial_context.activated_investigations
            } | reviewed_investigation_ids
            if draft.get("selector_digest", selector_digest) != selector_digest:
                raise ValueError("issued atomic selector view changed across replay")
            try:
                # Interpret the batch's participation before canonical publication, not
                # later in a person-specific view. Persist the accepted proposal first so
                # an interrupted review never forces generation to be repeated.
                participant_review = getattr(self.model, "review_core_goal_participation", None)
                if RunCapability.GOAL in session.request().capabilities:
                    if not callable(participant_review) and getattr(
                        self.model, "requires_core_goal_participation_review", False
                    ):
                        raise SemanticModelPreflightError(
                            "core_goal_participation_review_unavailable"
                        )
                    if callable(participant_review):
                        from fyralis.providers import goal_participation_review

                        inputs = goal_participation_review.packet(initial_context, proposal)
                        input_digest = _digest(inputs)
                        saved_review = (session.state_draft or {}).get("core_participation_review")
                        if not saved_review or saved_review["input_digest"] != input_digest:
                            check = participant_review(inputs)
                            renew_ownership()
                            session.state_draft = {
                                **(session.state_draft or {}),
                                "core_participation_review": {
                                    "contract": goal_participation_review.VERSION,
                                    "input_digest": input_digest, "review": check,
                                },
                            }
                            session.save_recovery()
                        else:
                            check = saved_review["review"]
                        gap_feedback = goal_participation_review.feedback(inputs, check)
                        if gap_feedback is not None:
                            raise _AtomicJointRejected(gap_feedback)
                        self.fault("after_core_participation_review")
                with self.app.database_scope.publication(repeatable_read=True):
                    try:
                        raw_identity = proposal.get("identity_batch")
                        identity = (
                            IdentityWireBatchDecisions(sources=(), finish=True)
                            if raw_identity is None
                            else IdentityWireBatchDecisions.model_validate_json(
                                json.dumps(raw_identity)
                            )
                        )
                    except (ValueError, TypeError) as error:
                        targets = _validation_targets(error, proposal)
                        raise _AtomicJointRejected(
                            {
                                "code": "identity_wire_invalid",
                                "path": "identity_batch",
                                "error": str(error),
                                "targets": targets,
                                "source_cards": _identity_target_cards(targets, proposal, cards),
                            }
                        ) from error
                    passage_targets = [
                        {
                            "path": f"/identity_batch/sources/{source_index}/decisions/proposals/"
                            f"{proposal_index}/mention",
                            "kind": "identity_mention",
                        }
                        for source_index, source in enumerate(identity.sources)
                        for proposal_index, decision in enumerate(source.decisions.proposals)
                        if decision.mention.passage is None or decision.mention.quote is not None
                    ]
                    if passage_targets:
                        raise _AtomicJointRejected(
                            {
                                "code": "identity_passage_required",
                                "path": "identity_batch.sources[].decisions.proposals[].mention",
                                "targets": passage_targets,
                                "source_cards": _identity_target_cards(
                                    passage_targets, proposal, cards
                                ),
                            }
                        )
                    result = session.apply(identity)
                    if not result.get("state_ready"):
                        issues = result.get("issues", [])
                        targets = _identity_issue_targets(issues, proposal)
                        raise _AtomicJointRejected(
                            {
                                "code": "identity_rejected",
                                "path": "identity_batch",
                                **result,
                                "targets": targets,
                                "source_cards": _identity_target_cards(targets, proposal, cards),
                            }
                        )
                    turn = session.turn()
                    after_identity = reconciliation_request(turn)
                    new_state = [
                        {"object": item.object.token, **belief.model_dump(mode="json")}
                        for item in after_identity.objects
                        for belief in item.beliefs
                        if belief.belief.token not in seen_state
                    ]
                    new_goals = [
                        item.model_dump(mode="json")
                        for item in after_identity.goals
                        if item.handle.token not in seen_goals
                    ]
                    new_investigations = [
                        item.model_dump(mode="json")
                        for item in after_identity.activated_investigations
                        if item.handle.token not in seen_investigations
                    ]
                    if new_state or new_goals or new_investigations:
                        raise _AtomicJointRejected(
                            {
                                "code": "new_context_requires_review",
                                "path": "response",
                                "new_state": new_state,
                                "new_goals": new_goals,
                                "new_investigations": new_investigations,
                                "allowed_tools": list(after_identity.allowed_tools),
                            }
                        )
                    try:
                        bound = json.loads(
                            resolve_initial_state(json.loads(json.dumps(proposal)), result, turn)
                        )
                        normalized = question_review.normalize(
                            bound, reconciliation_request(turn)
                        )
                        normalized.pop("identity_batch")
                        output = _parse_belief_reconciliation_response(
                            reconciliation_request(turn), json.dumps(normalized).encode()
                        )
                        response = compile_reconciliation(reconciliation_request(turn), output)
                    except (ValueError, TypeError, KeyError) as error:
                        inquiry_error = getattr(error, "kind", None) in {
                            "investigation_decision_row", "investigation_assessment"
                        }
                        raise _AtomicJointRejected(
                            {
                                "code": "joint_response_invalid",
                                "path": "response",
                                "error": str(error),
                                "targets": _validation_targets(error, proposal),
                                **({
                                    "requires_inquiry_lookup": True,
                                    "activated_investigations": [
                                        item.model_dump(mode="json")
                                        for item in after_identity.activated_investigations
                                    ],
                                    "allowed_tools": list(after_identity.allowed_tools),
                                } if inquiry_error else {}),
                            }
                        ) from error
                    errors = session.validate_proposal(response)
                    if errors:
                        admission_feedback: dict[str, Any] = {
                            "code": "canonical_admission_rejected",
                            "path": "response",
                            "errors": errors,
                        }
                        if errors == ("goal_object_not_grounded",):
                            admission_feedback["goal_rows"] = _ungrounded_goal_owner_rows(
                                normalized, reconciliation_request(turn)
                            )
                        else:
                            admission_feedback["targets"] = _canonical_call_targets(
                                errors, response, output, proposal, normalized
                            )
                        raise _AtomicJointRejected(
                            admission_feedback
                        )
                    request = session.request()
                    self.app.assimilation_batches.record_snapshot(
                        tenant, batch.batch_id, request.semantic_run_id, request.context.snapshot
                    )
                    with self.app.semantic_loop.conversation(request) as conversation:
                        if conversation.turn is not None:
                            conversation.accept(response)
                        if conversation.turn is not None:
                            scope = conversation.turn.current_turn().repair_scope
                            targets = []
                            if scope is not None:
                                ordinals = ",".join(str(item) for item in scope.original_ordinals)
                                issues = ",".join(
                                    f"call_{item}:runtime_repair"
                                    for item in scope.original_ordinals
                                )
                                targets = _canonical_call_targets(
                                    (f"semantic_repair[{ordinals}]|{issues}",),
                                    response, output, proposal, normalized,
                                )
                            raise _AtomicJointRejected(
                                {
                                    "code": "semantic_repair_required",
                                    "path": "response",
                                    "error": "canonical runtime requested a revised decision",
                                    "targets": targets,
                                }
                            )
                        outcome = conversation.outcome
                    assert outcome is not None
                    if outcome.disposition in {
                        SemanticDisposition.FAILED_RETRYABLE,
                        SemanticDisposition.FAILED_TERMINAL,
                    } or outcome.goal_rejection is not None:
                        targets = _canonical_call_targets(
                            (outcome.error_code,), response, output, proposal, normalized
                        ) if outcome.error_code is not None else []
                        if (
                            not targets
                            and outcome.goal_rejection is not None
                            and len(proposal.get("response", {}).get("goal_updates", [])) == 1
                        ):
                            targets = [{"path": "/response/goal_updates/0", "kind": "goal_row"}]
                        raise _AtomicJointRejected(
                                {
                                    "code": "semantic_outcome_rejected",
                                    "path": "response",
                                    "error": outcome.error_code
                                    or (
                                        outcome.goal_rejection.error_code
                                        if outcome.goal_rejection is not None
                                        else "Goal admission rejected"
                                    ),
                                    "targets": targets,
                                }
                        )
                    self.fault("after_state_commit")
                    self.sessions.record_final(
                        tenant,
                        batch.batch_id,
                        {
                            "snapshot": session.snapshot.model_dump(mode="json"),
                            "output": output.model_dump(mode="json"),
                            "contract": "atomic-joint-v1",
                            "selector_digest": selector_digest,
                            "proposal_digest": _digest(normalized),
                        },
                    )
                    batch = self.app.assimilation_batches.record_outcome(
                        tenant, batch.batch_id, outcome
                    )
                    self.fault("after_batch_receipt")
                    self.app.evidence.acknowledge_outbox_batch(
                        tenant, tuple(item.event_id for item in events), owner
                    )
                return AssimilationBatchWorkResult(
                    batch=batch, acknowledged=True, replayed=outcome.replayed
                )
            except _AtomicJointRejected as error:
                saved = self.sessions.load(tenant, batch.batch_id)
                assert saved is not None
                snapshot = RetrievalSnapshot.model_validate_json(
                    json.dumps(saved["snapshot"])
                )
                passages = session.issued_passages
                session = _BatchSession(
                    self,
                    session.principal,
                    tuple(session.refs.values()),
                    session.batch_id,
                    session.bootstrap,
                    snapshot,
                    saved,
                )
                session.issued_passages = passages
                session.restore_prefix()
                if error.feedback.get("code") == "new_context_requires_review":
                    reviewed_state_ids.update(
                        item["belief"]["token"] for item in error.feedback.get("new_state", [])
                    )
                    reviewed_goal_ids.update(
                        item["handle"]["token"] for item in error.feedback.get("new_goals", [])
                    )
                    reviewed_investigation_ids.update(
                        item["handle"]["token"]
                        for item in error.feedback.get("new_investigations", [])
                    )
                session.state_draft = {
                    "atomic_joint_status": "rejected",
                    "attempt": attempt + 1,
                    "proposal": proposal,
                    "core_participation_review": (session.state_draft or {}).get(
                        "core_participation_review"
                    ),
                    "selector_digest": selector_digest,
                    "feedback": error.feedback,
                    "reviewed_state_ids": sorted(reviewed_state_ids),
                    "reviewed_goal_ids": sorted(reviewed_goal_ids),
                    "reviewed_investigation_ids": sorted(reviewed_investigation_ids),
                }
                session.save_recovery()
                if attempt + 1 == max_attempts:
                    raise _AtomicJointRepairExhausted(
                        f"atomic joint proposal rejected after two repairs: {error.feedback}"
                    ) from error
        raise AssertionError("unreachable atomic joint attempt")

    def _run_rebased(
        self, session: "_BatchSession", cards: list[dict[str, Any]]
    ) -> BeliefReconciliationOutput:
        """Run each semantic action from a new, host-constructed model context."""
        from fyralis.app import semantic_workspace as workspace_contract
        from fyralis.providers import goal_wire
        from fyralis.providers.codex_cli import (
            CodexCliProvider,
            _belief_reconciliation_output_schema,
            _belief_reconciliation_payload,
            _parse_belief_reconciliation_response,
        )
        from fyralis.providers.evidence_navigation import EvidenceNavigation
        from fyralis.providers.identity_batch import joint_identity_schema
        from fyralis.providers.state_review_session import StateReviewSession
        from fyralis.semantic_loop import question_review

        model_turn = getattr(self.model, "rebased_identity_turn", None)
        if model_turn is None:
            raise ValueError("rebased mode requires isolated model turns")
        stored = self.sessions.load(session.tenant, session.batch_id)
        assert stored is not None
        workspace = stored["recovery"].get("workspace")
        access_digest = _digest(
            {
                "principal": session.principal.model_dump(mode="json"),
                "scope": str(session.snapshot.scope_id),
                "evidence_cutoff": session.snapshot.evidence_cutoff_sequence,
            }
        )
        if workspace is None:
            workspace = workspace_contract.initial_workspace(
                access_digest, tuple(map(str, session.refs.values()))
            )
            self.sessions.update_workspace(session.tenant, session.batch_id, None, None, workspace)
        elif workspace["access_digest"] != access_digest:
            raise ValueError("semantic workspace authorization scope changed")
        if workspace["phase"] == "semantic" and not session.ready:
            raise ValueError("semantic workspace identity checkpoint is incomplete")

        def current_request() -> Any:
            return reconciliation_request(session.turn(), identity_pending=not session.ready)

        def current_payload() -> dict[str, Any]:
            return _belief_reconciliation_payload(current_request())

        def current_identity_cards() -> list[dict[str, Any]]:
            if self.identity_selectors:
                return [
                    {**card, "completed_name_lookups": session.lookups.get(card["source"], [])}
                    for card in cards
                ]
            # The empty initial catalog stays frozen. Completed name lookups are newer;
            # don't present the initial incomplete flag as if it superseded them.
            return [
                {
                    **{
                        key: value
                        for key, value in card.items()
                        if key not in {"candidate_coverage_complete", "checked_candidate_names"}
                    },
                    "initial_candidate_coverage_complete": card.get(
                        "candidate_coverage_complete", False
                    ),
                    "initial_checked_candidate_names": card.get("checked_candidate_names", []),
                    "completed_name_lookups": session.lookups.get(card["source"], []),
                }
                for card in cards
            ]

        navigation = EvidenceNavigation(current_payload(), current_payload)
        base_validator = CodexCliProvider._review_validator(session.turn, session.validate_proposal)

        def checkpoint_reads(value: dict[str, Any]) -> None:
            session.checkpoint_state(
                {
                    **value,
                    "evidence_reads": [
                        *((session.state_draft or {}).get("evidence_reads", [])),
                        *navigation.receipts,
                    ],
                }
            )

        review = StateReviewSession(
            current_request,
            validator=lambda value, request: (
                navigation.validate(value)
                or (base_validator(value, request) if base_validator else ())
            ),
            checkpoint=checkpoint_reads,
        )
        # A saved draft is untrusted after a process restart. Re-stage against the current
        # authorized context so a prior digest alone cannot authorize publication.
        restaged_result = None
        if session.state_draft is not None and "payload" in session.state_draft:
            restaged_result = review.stage(session.state_draft["payload"])
        for prior in workspace["turns"]:
            for action in prior["response"]["actions"]:
                if action["kind"] == "read_evidence":
                    navigation.read(json.loads(action["arguments_json"])["reads"])

        def complete_draft(draft_digest: str) -> BeliefReconciliationOutput:
            reviewed = review.finalize({"result": {"reviewed_draft": draft_digest}})
            normalized = question_review.normalize(reviewed, current_request())
            normalized.pop("identity_batch")
            return _parse_belief_reconciliation_response(
                current_request(), json.dumps(normalized).encode()
            )

        # A crash after recording a settled stage must complete from the durable result,
        # without asking the model to repeat a mechanical digest acknowledgement.
        last_turn = workspace["turns"][-1] if workspace["turns"] else None
        last_actions = [] if last_turn is None else last_turn["response"]["actions"]
        last_result = workspace["new_material"]
        if (
            workspace["pending_turn"] is None
            and len(last_actions) == 1
            and last_actions[0]["kind"] in {"stage_state", "amend_state"}
            and isinstance(last_result, dict)
            and last_result.get("settled") is True
            and isinstance(restaged_result, dict)
            and restaged_result.get("settled") is True
            and restaged_result.get("draft_digest") == last_result.get("draft_digest")
        ):
            return complete_draft(last_result["draft_digest"])

        while workspace["revision"] < workspace_contract.MAX_TURNS:
            pending = workspace["pending_turn"]
            if pending is None:
                context = current_payload()
                schema = (
                    question_review.direct_schema(
                        joint_identity_schema(
                            _belief_reconciliation_output_schema(
                                current_request(), dynamic_identity=True
                            ),
                            allow_terminal_identity=False,
                        ),
                        current_request(),
                    )
                    if session.ready
                    else None
                )
                rendered = workspace_contract.prompt(
                    workspace,
                    context,
                    identity_sources=current_identity_cards(),
                    staging_schema=schema,
                    identity_selectors=self.identity_selectors,
                )
                pending = {"request_digest": _digest(rendered), "response": None, "results": []}
                new = workspace_contract.transition(workspace, pending_turn=pending)
                self.sessions.update_workspace(
                    session.tenant,
                    session.batch_id,
                    workspace["revision"],
                    workspace["digest"],
                    new,
                )
                workspace = new
            if pending["response"] is None:
                # Reauthorize on every turn, including a resumed request. The stored request
                # digest is evidence of the turn; it is not permission to reuse old content.
                context = current_payload()
                schema = (
                    question_review.direct_schema(
                        joint_identity_schema(
                            _belief_reconciliation_output_schema(
                                current_request(), dynamic_identity=True
                            ),
                            allow_terminal_identity=False,
                        ),
                        current_request(),
                    )
                    if session.ready
                    else None
                )
                rendered = workspace_contract.prompt(
                    workspace,
                    context,
                    identity_sources=current_identity_cards(),
                    staging_schema=schema,
                    identity_selectors=self.identity_selectors,
                )
                # The pending marker is not model-facing. Its digest must match the exact
                # previously reserved request after removal from this turn's workspace.
                if _digest(rendered) != pending["request_digest"]:
                    raise ValueError("rebased request changed before provider response")
                self.app.database_scope.renew_owned(self.app.workflow_lease_duration)
                raw = model_turn(session.turn(), rendered, workspace_contract.response_schema())
                self.app.database_scope.renew_owned(self.app.workflow_lease_duration)
                response = workspace_contract.validate_response(raw, workspace)
                pending = {
                    **pending,
                    "response": {
                        key: item for key, item in response.items() if key != "parsed_actions"
                    },
                }
                new = workspace_contract.transition(workspace, pending_turn=pending)
                self.sessions.update_workspace(
                    session.tenant,
                    session.batch_id,
                    workspace["revision"],
                    workspace["digest"],
                    new,
                )
                workspace = new
                self.fault("after_rebased_response")
            else:
                response = workspace_contract.validate_response(pending["response"], workspace)

            issued_evidence = {
                item["handle"]: item for item in current_payload().get("evidence", [])
            }
            for pin in response["pin_requests"]:
                evidence = issued_evidence.get(pin["evidence"])
                content = None if evidence is None else evidence.get("content")
                if not isinstance(content, str) or pin["end"] > len(content):
                    raise ValueError("pin range is not currently issued and authorized")
            for index, action in enumerate(response["parsed_actions"]):
                if index < len(pending["results"]):
                    continue
                kind, arguments = action["kind"], action["arguments"]
                try:
                    if kind == "identity_lookup" and not session.ready:
                        result = session.lookup(
                            IdentityBatchLookup.model_validate_json(json.dumps(arguments))
                        )
                    elif kind == "apply_identity" and not session.ready:
                        result = session.apply(
                            (
                                IdentityWireBatchDecisions
                                if self.identity_selectors
                                else IdentityBatchDecisions
                            ).model_validate_json(json.dumps(arguments))
                        )
                        if self.identity_selectors:
                            result = {
                                key: value
                                for key, value in result.items()
                                if key != "local_to_object_ids"
                            }
                    elif kind == "search_memory":
                        result = session.search(
                            InlineSearchQuestions.model_validate_json(json.dumps(arguments))
                        ).model_dump(mode="json")
                    elif kind == "lookup_goals" and session.ready:
                        query = goal_wire.parse_lookup(current_request(), arguments)
                        result = session.lookup_goals(query.model_dump(mode="json"))
                    elif kind == "lookup_investigations" and session.ready:
                        result = session.lookup_investigations(arguments)
                    elif kind == "read_evidence" and session.ready:
                        result = navigation.read(arguments["reads"])
                    elif kind == "stage_state" and session.ready:
                        result = review.stage(arguments)
                    elif kind == "amend_state" and session.ready:
                        result = review.amend(arguments)
                    elif kind == "read_state_draft" and session.ready:
                        result = review.read(arguments)
                    elif kind == "finish" and session.ready:
                        return complete_draft(arguments["reviewed_draft"])
                    else:
                        result = {"error": "action is unavailable in the current phase"}
                except (ValueError, TypeError, KeyError) as error:
                    if isinstance(error, IdentityValidationError) and "fence" in str(error):
                        raise
                    result = {"error": str(error), "error_type": type(error).__name__}

                self.fault("after_rebased_action")
                self.app.database_scope.renew_owned(self.app.workflow_lease_duration)
                pending = {**pending, "results": [*pending["results"], result]}
                new = workspace_contract.transition(workspace, pending_turn=pending)
                self.sessions.update_workspace(
                    session.tenant,
                    session.batch_id,
                    workspace["revision"],
                    workspace["digest"],
                    new,
                )
                workspace = new

            phase = "semantic" if session.ready else "identity"
            # Keep audit history durable, but only the latest result enters the next prompt.
            result = (
                pending["results"][0]
                if len(pending["results"]) == 1
                else {"action_results": pending["results"]}
            )
            receipts = [
                *workspace["turns"],
                {
                    "request_digest": pending["request_digest"],
                    "response": response,
                    "result_digest": _digest(result),
                    "result": result,
                },
            ]
            new = workspace_contract.transition(
                workspace,
                revision=workspace["revision"] + 1,
                phase=phase,
                working_account=response["working_account"],
                open_needs=response["open_needs"],
                pins=response["pin_requests"],
                new_material=result,
                pending_turn=None,
                turns=receipts,
            )
            self.sessions.update_workspace(
                session.tenant, session.batch_id, workspace["revision"], workspace["digest"], new
            )
            workspace = new
            self.fault("after_rebased_turn")
            if (
                phase == "semantic"
                and len(response["parsed_actions"]) == 1
                and response["parsed_actions"][0]["kind"] in {"stage_state", "amend_state"}
                and isinstance(result, dict)
                and result.get("settled") is True
            ):
                return complete_draft(result["draft_digest"])
            if phase == "semantic":
                cards = []
        raise SemanticModelPreflightError("rebased turn ceiling exhausted with unresolved work")


class _BatchSession:
    def __init__(
        self,
        runner: SharedIdentityBatchRunner,
        principal: PrincipalContext,
        sources: tuple[EvidenceId, ...],
        batch_id: str,
        bootstrap: BootstrapRequest,
        snapshot: RetrievalSnapshot,
        saved: dict[str, Any],
        *,
        initial_context: ContextBundle | None = None,
    ) -> None:
        self.runner, self.app, self.principal = runner, runner.app, principal
        self.tenant, self.batch_id, self.bootstrap = principal.tenant_id, batch_id, bootstrap
        self.snapshot = snapshot
        self._bootstrap_context = initial_context
        self.refs = {f"S{i}": s for i, s in enumerate(sources, 1)}
        self.accepted: dict[str, SharedIdentitySource] = {}
        self.mappings: dict[str, dict[str, str]] = {}
        self.lookups: dict[str, list[str]] = saved["lookups"]
        self.searches = [PriorSearch.model_validate_json(json.dumps(s)) for s in saved["searches"]]
        self.ready = False
        recovery = saved.get("recovery", {})
        self.bootstrap = self.bootstrap.model_copy(
            update={
                "object_ids": tuple(
                    dict.fromkeys(
                        (
                            *self.bootstrap.object_ids,
                            *(ObjectId(i) for i in recovery.get("state_context_object_ids", ())),
                        )
                    )
                )
            }
        )
        if self.bootstrap.object_ids != bootstrap.object_ids:
            self._bootstrap_context = None
        self.goal_lookups = tuple(
            GoalLookupReceipt.model_validate_json(json.dumps(item))
            for item in recovery.get("goal_lookups", ())
        )
        self.inquiry_lookup_ids: set[str] = set(recovery.get("inquiry_lookup_ids", ()))
        self.investigation_selections = tuple(
            InvestigationSelection.model_validate_json(json.dumps(item))
            for item in recovery.get("investigation_selections", ())
        )
        self.state_draft: dict[str, Any] | None = recovery.get("state_draft")
        self.pending: dict[str, dict[str, Any]] = recovery.get("pending", {})
        self.corrections: list[dict[str, str]] = recovery.get("corrections", [])
        self.withdrawals: dict[str, str] = recovery.get("withdrawals", {})
        self.issued: set[str] = set(recovery.get("issued", ()))
        self.candidate_selectors: dict[str, dict[str, str]] = recovery.get(
            "candidate_selectors", {}
        )
        self.lookup_seen: dict[str, list[str]] = recovery.get("lookup_seen", {})
        self.issues: dict[str, str] = recovery.get("issues", {})
        self.issued_evidence: set[str] = set(recovery.get("issued_evidence", ()))
        # Reference issuance only; never a cached visibility decision or raw-source read.
        # Restored turns reconstruct it from the native Goal/State lookup receipts.
        self._issued_source_references: set[RunHandle] = set()
        self.issued_passages: dict[str, dict[str, IssuedPassage]] = {}
        self.retained_state_entry_handles: list[str] = list(
            recovery.get("retained_state_entry_handles", ())
        )

    def save_recovery(self) -> None:
        self.runner.sessions.record_recovery(
            self.tenant,
            self.batch_id,
            {
                "goal_lookups": [item.model_dump(mode="json") for item in self.goal_lookups],
                "inquiry_lookup_ids": sorted(self.inquiry_lookup_ids),
                "investigation_selections": [
                    item.model_dump(mode="json") for item in self.investigation_selections
                ],
                "state_draft": self.state_draft,
                "pending": self.pending,
                "corrections": self.corrections,
                "issues": self.issues,
                "withdrawals": self.withdrawals,
                "issued": sorted(self.issued),
                "candidate_selectors": self.candidate_selectors,
                "lookup_seen": self.lookup_seen,
                "issued_evidence": sorted(self.issued_evidence),
                "retained_state_entry_handles": self.retained_state_entry_handles,
                "state_context_object_ids": list(map(str, self.bootstrap.object_ids)),
            },
        )

    def checkpoint_state(self, value: dict[str, Any]) -> None:
        self.fence()
        self.state_draft = value
        self.save_recovery()

    def issue(self, identifiers: Any) -> None:
        self.issued.update(str(identifier) for identifier in identifiers)
        self.save_recovery()

    def offer_candidates(
        self,
        ref: str,
        candidates: tuple[IdentityCandidate, ...] | list[IdentityCandidate],
        *,
        lookup_names: tuple[str, ...] = (),
    ) -> list[dict[str, Any]]:
        issued = self.candidate_selectors.setdefault(ref, {})
        reverse = {target: selector for selector, target in issued.items()}
        queried = {normalize_alias(name) for name in lookup_names}
        cards = []
        for candidate in candidates:
            target = str(candidate.object_id)
            selector = reverse.get(target)
            if selector is None:
                selector = f"{ref}/C{len(issued) + 1}"
                issued[selector] = target
                reverse[target] = selector
            card = {
                "selector": selector,
                "name": candidate.name,
                "kind": candidate.kind.value,
            }
            matched_alias = next(
                (alias for alias in candidate.aliases if normalize_alias(alias) in queried), None
            )
            if matched_alias is not None:
                card["matched_alias"] = matched_alias
            cards.append(card)
            self.issued.add(target)
        self.save_recovery()
        return cards

    def _convert_wire(
        self, batch: IdentityWireBatchDecisions
    ) -> tuple[IdentityBatchDecisions, dict[str, tuple[tuple[int, int], ...]]]:
        # Report every malformed locator in one cheap pass, before applying any
        # identity decisions; no semantic interpretation or inferred replacement.
        issues = []
        source_contents: dict[str, str] = {}
        for source_index, item in enumerate(batch.sources):
            source_id = self.refs.get(item.source)
            if source_id is None:
                continue
            evidence = self.app.evidence.get(self.tenant, source_id, self.principal)
            if evidence is None:
                continue
            source_contents[item.source] = evidence.candidate.content
            for proposal_index, proposal in enumerate(item.decisions.proposals):
                try:
                    self._locate_wire_mention(item.source, evidence.candidate.content,
                                              proposal.mention.model_dump(),
                                              tuple(support.quote for support in proposal.support
                                                    if support.evidence_id == source_id))
                except IdentityValidationError as error:
                    issues.append(
                        {
                            "source": item.source,
                            "path": [
                                "identity_batch",
                                "sources",
                                source_index,
                                "decisions",
                                "proposals",
                                proposal_index,
                                "mention",
                            ],
                            "text": proposal.mention.text,
                            "error": str(error),
                            "instruction": "Select an issued passage containing the whole "
                            "mention; choose a local occurrence if it repeats.",
                        }
                    )
        if issues:
            raise _IdentityLocatorErrors(issues)
        rows = []
        locations = {}
        for item in batch.sources:
            source_id = self.refs.get(item.source)
            if source_id is None:
                raise IdentityValidationError("identity source selector was not issued")
            content = source_contents.get(item.source)
            if content is None:
                raise IdentityValidationError("identity source is no longer visible")
            proposals = []
            spans_for_source = []
            issued = self.candidate_selectors.get(item.source, {})
            created_here = {
                proposal.local_id
                for proposal in item.decisions.proposals
                if proposal.action == "create" and proposal.local_id is not None
            }
            for proposal in item.decisions.proposals:
                if (
                    proposal.action == "create"
                    and proposal.local_id is not None
                    and "/" in proposal.local_id
                    and not proposal.local_id.startswith(f"{item.source}/")
                ):
                    raise IdentityValidationError(
                        "creation local reference must belong to its source"
                    )
                start, end = self._locate_wire_mention(
                    item.source, content, proposal.mention.model_dump(),
                    tuple(support.quote for support in proposal.support
                          if support.evidence_id == source_id),
                )
                targets = []
                for target in proposal.targets:
                    if target in issued:
                        targets.append(issued[target])
                    elif target in created_here and target.startswith(f"{item.source}/"):
                        targets.append(target[len(item.source) + 1 :])
                    elif re.fullmatch(r"S[1-9][0-9]*/N[\w-]+", target) or re.fullmatch(
                        r"N[\w-]+", target
                    ):
                        targets.append(target)
                    else:
                        raise IdentityValidationError(
                            "identity target is not an issued source-specific selector"
                        )
                proposals.append(
                    {
                        **proposal.model_dump(mode="json", exclude={"mention"}),
                        "local_id": (
                            proposal.local_id[len(item.source) + 1 :]
                            if proposal.action == "create"
                            and proposal.local_id is not None
                            and proposal.local_id.startswith(f"{item.source}/")
                            else proposal.local_id
                        ),
                        "mention": {"text": content[start:end], "quote": content[start:end]},
                        "targets": targets,
                    }
                )
                spans_for_source.append((start, end))
            rows.append(
                {
                    "source": item.source,
                    "decisions": {"proposals": proposals},
                    "withdrawal_reason": item.withdrawal_reason,
                }
            )
            locations[item.source] = tuple(spans_for_source)
        converted = IdentityBatchDecisions.model_validate_json(
            json.dumps({"sources": rows, "finish": batch.finish})
        )
        return converted, locations

    def _locate_wire_mention(
        self, ref: str, content: str, mention: dict[str, Any],
        support_quotes: tuple[str, ...] = (),
    ) -> tuple[int, int]:
        selected = mention.get("passage")
        if selected is None:
            return _wire_span(content, mention["text"], mention.get("quote"),
                              mention.get("occurrence"))
        passage = self.issued_passages.get(ref, {}).get(selected)
        if passage is None:
            raise IdentityValidationError("identity passage was not issued for this source")
        try:
            supported = locate_supported_surface(
                content, tuple(self.issued_passages[ref].values()),
                mention["text"], support_quotes,
            )
            if supported is not None:
                return supported
            return locate_surface(content, passage, mention["text"],
                                  occurrence=mention.get("occurrence"),
                                  support_quotes=support_quotes)
        except PassageLocationError as error:
            raise IdentityValidationError(str(error)) from error

    def _anchored_wire_output(
        self,
        ref: str,
        decisions: IdentityModelOutput,
        locations: tuple[tuple[int, int], ...],
        raw: dict[str, Any],
    ) -> IdentityOutput:
        evidence = self.app.evidence.get(self.tenant, self.refs[ref], self.principal)
        if evidence is None:
            raise IdentityValidationError("identity source is no longer visible")
        content = evidence.candidate.content
        proposals = []
        for proposal, (start, end), wire in zip(
            decisions.proposals, locations, raw["proposals"], strict=True
        ):
            fields = proposal.model_dump(exclude={"mention"})
            fields["support"] = tuple(
                dict.fromkeys(
                    (
                        IdentitySupport(
                            evidence_id=self.refs[ref],
                            quote=_raw_support_quote(
                                content, wire["mention"].get("quote"), start, end
                            ),
                        ),
                        *proposal.support,
                    )
                )
            )
            proposals.append(
                IdentityProposal(
                    **fields,
                    mention=Mention(text=content[start:end], start=start, end=end),
                )
            )
        return IdentityOutput(
            proposals=tuple(proposals),
            model_response_json=json.dumps(raw, sort_keys=True),
        )

    def command(self, ref: str) -> str:
        return f"shared:{self.batch_id}:{ref}"

    def validate_proposal(self, response: SemanticTurnResponse) -> tuple[str, ...]:
        if not self.ready and not (
            self.runner.identity_selectors and self.runner.execution_mode == "native"
        ):
            return ("identity_not_ready: apply identity decisions and restage with issued handles",)
        return self.runner.app.semantic_loop.validate_identity_proposal(self.request(), response)

    def fence(self) -> None:
        if (
            self.app.objects.object_registry_version(self.tenant)
            != self.snapshot.object_cutoff_version
        ):
            raise IdentityValidationError(
                "shared identity registry fence changed; unrelated writes are not admitted"
            )

    def advance(self, ref: str, source: SharedIdentitySource) -> None:
        assert self.app.identities is not None and source.result is not None
        checkpoint = self.app.identities.checkpoint(self.tenant, self.principal, source.command)
        if (checkpoint.object_before, checkpoint.binding_before) != (
            self.snapshot.object_cutoff_version,
            self.snapshot.binding_cutoff_sequence,
        ):
            raise IdentityValidationError("identity checkpoint is not the frozen accepted prefix")
        self.snapshot = self.snapshot.model_copy(
            update={
                "object_cutoff_version": checkpoint.object_after,
                "binding_cutoff_sequence": checkpoint.binding_after,
            }
        )
        self.accepted[ref] = source
        output = source.accepted_output
        assert output is not None
        names = [
            p.local_id for p in output.proposals if p.action == "create" and p.local_id is not None
        ]
        mapping = self.mappings.setdefault(ref, {})
        for local, target in zip(names, source.result.created_object_ids, strict=True):
            if local in mapping and mapping[local] != target:
                raise IdentityValidationError("identity local reference changed its issued Object")
            mapping[local] = target
        self.pending.pop(ref, None)
        self.issues.pop(ref, None)
        self.issued.update(str(identifier) for identifier in source.result.created_object_ids)

    def restore_prefix(self) -> None:
        assert self.app.identities is not None
        for ref, source in self.refs.items():
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, self.command(ref))
            except IdentityValidationError:
                break
            prepared = SharedIdentitySource(
                self.app.identities,
                self.principal,
                source,
                self.command(ref),
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                on_demand_candidates=self.runner.identity_selectors,
            )
            self.advance(ref, prepared)
        self.ready = len(self.accepted) == len(self.refs)
        for correction in self.corrections:
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, correction["command"])
            except IdentityValidationError:
                break  # Intent was saved, but this correction has not committed yet.
            ref = correction["source"]
            prepared = SharedIdentitySource(
                self.app.identities,
                self.principal,
                self.refs[ref],
                correction["command"],
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                on_demand_candidates=self.runner.identity_selectors,
            )
            self.advance(ref, prepared)
        self.fence()
        self.save_recovery()

    def check_creation_names(
        self, ref: str, source: SharedIdentitySource, decisions: IdentityModelOutput
    ) -> dict[str, Any] | None:
        """Issue exact collisions before either initial or later creation."""
        assert self.app.identities is not None
        # A broad lookup can be truncated by related names. Check each proposed
        # creation's exact name at the source cutoff before applying identity.
        # Only a newly discovered collision needs another model judgment.
        for name in dict.fromkeys(
            p.name for p in decisions.proposals if p.action == "create" and p.name
        ):
            previously_issued = (
                set(self.candidate_selectors.get(ref, {}).values())
                if self.runner.identity_selectors
                else set(self.issued)
                - {
                    object_id
                    for mapping in self.mappings.values()
                    for object_id in mapping.values()
                }
            )
            # The sparse path checks exact collisions without broad-name
            # overflow. Legacy batches retain their broader alias guard,
            # including Objects created earlier in this same batch.
            exact = source.lookup((name,), exact_names_only=self.runner.identity_selectors)
            self.runner.sessions.record_lookup(self.tenant, self.batch_id, ref, (name,))
            self.lookups[ref] = list(dict.fromkeys((*self.lookups.get(ref, []), name)))
            found = self.app.identities.preview_compact(
                self.tenant,
                self.principal,
                self.refs[ref],
                names=(name,),
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                exact_names_only=self.runner.identity_selectors,
            )
            self.fence()
            unseen = tuple(
                candidate
                for candidate in found.candidates
                if normalize_alias(name)
                in {
                    normalize_alias(candidate.name),
                    *(normalize_alias(alias) for alias in candidate.aliases),
                }
                if str(candidate.object_id) not in previously_issued
            )
            if unseen or exact["status"] == "partial":
                lookup_label = "exact-name" if self.runner.identity_selectors else "novelty"
                self.issue(c.object_id for c in unseen)
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "unfinished_source": ref,
                    "error": (
                        f"{lookup_label} lookup remains incomplete; retain uncertainty"
                        if exact["status"] == "partial"
                        else f"{lookup_label} lookup found candidates; review them and "
                        "resubmit a match, distinct creation, or unresolved decision"
                    ),
                    "name": name,
                    "candidates": self.offer_candidates(ref, unseen)
                    if self.runner.identity_selectors
                    else [c.model_dump(mode="json", exclude={"evidence"}) for c in unseen],
                    "accepted": list(self.accepted),
                    "pending_decisions": self.pending.get(ref),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        return None

    def correct_wire(
        self,
        ref: str,
        decisions: IdentityModelOutput,
        locations: tuple[tuple[int, int], ...],
        raw: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Append source discovery/correction; accepted receipts remain immutable."""
        assert self.app.identities is not None
        if not self.ready:
            raise IdentityValidationError("finish initial identity before correcting bindings")
        decisions = self.translate(decisions)
        output = self._anchored_wire_output(ref, decisions, locations, raw)
        accepted_output = self.accepted[ref].accepted_output
        if accepted_output is not None and output.proposals == accepted_output.proposals:
            return None
        locals_created = {
            proposal.local_id
            for proposal in decisions.proposals
            if proposal.action == "create" and proposal.local_id is not None
        }
        if locals_created & self.mappings.get(ref, {}).keys():
            raise IdentityValidationError("new identity creation reused an issued local reference")
        self.fence()
        command = None
        if self.corrections:
            last = self.corrections[-1]
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, last["command"])
            except IdentityValidationError:
                if last["source"] != ref:
                    raise IdentityValidationError(
                        "finish the pending source correction first"
                    ) from None
                command = last["command"]
        if command is None:
            command = f"shared:{self.batch_id}:correction:{len(self.corrections) + 1}:{ref}"
            self.corrections.append({"source": ref, "command": command})
            self.save_recovery()  # Record command membership before its atomic commit.
        source = SharedIdentitySource(
            self.app.identities,
            self.principal,
            self.refs[ref],
            command,
            as_of_sequence=self.snapshot.evidence_cutoff_sequence,
            expected_registry_version=self.snapshot.object_cutoff_version,
            on_demand_candidates=self.runner.identity_selectors,
        )
        creation_issue = self.check_creation_names(ref, source, decisions)
        if creation_issue is not None:
            return creation_issue
        issued = (
            set(self.refs.values())
            | self.issued_evidence
            | {e for s in self.searches for e in s.replay.evidence_ids}
        )
        requested = tuple(
            dict.fromkeys(
                support.evidence_id
                for proposal in decisions.proposals
                for support in proposal.support
                if support.evidence_id != source.source
            )
        )
        if not set(requested) <= issued:
            raise IdentityValidationError("identity correction support was not issued")
        if requested:
            source.extend(requested)
        targets = {target for proposal in decisions.proposals for target in proposal.targets}
        if not targets <= self.issued | locals_created:
            raise IdentityValidationError("identity correction target was not issued")
        issued_targets = targets & self.issued
        if issued_targets:
            source.context = self.app.identities.issue_prepared_objects(
                self.tenant,
                self.principal,
                source.source,
                command,
                tuple(ObjectId(target) for target in sorted(issued_targets)),
            )
        source.apply_anchored(output)
        source = SharedIdentitySource(
            self.app.identities,
            self.principal,
            self.refs[ref],
            command,
            as_of_sequence=self.snapshot.evidence_cutoff_sequence,
            on_demand_candidates=self.runner.identity_selectors,
        )
        self.advance(ref, source)
        self.runner.fault("after_identity_correction")
        self.save_recovery()
        return None

    def request(self) -> SemanticRunRequest:
        context = self._bootstrap_context
        if context is None or context.snapshot != self.snapshot:
            context = self.app.retrieval.bootstrap(
                self.tenant,
                self.principal,
                self.bootstrap.model_copy(update={"snapshot": self.snapshot}),
                in_write_transaction=self.app.database_scope.in_publication,
            )
            self._bootstrap_context = context
        else:
            # Reauthorize exact frozen members without rerunning candidate search/ranking.
            # Never reuse an authorization decision, including after document revocation.
            self.app.retrieval.expose(self.tenant, self.principal, context)
        seeds = []
        for seed in self.searches:
            if seed.request.snapshot == self.snapshot:
                seeds.append(seed)
                continue
            # Membership and original receipt remain frozen. Rehydrate those exact members
            # at our accepted identity checkpoint; this does not rerank or discover new results.
            coverage = seed.replay.retrieval_coverage.model_copy(
                update={
                    "object_cutoff_version": self.snapshot.object_cutoff_version,
                    "binding_cutoff_sequence": self.snapshot.binding_cutoff_sequence,
                    "omissions": (
                        *seed.replay.retrieval_coverage.omissions,
                        "Exact prior Search members rehydrated after identity; "
                        "new bindings were not searched.",
                    ),
                }
            )
            seeds.append(
                seed.model_copy(
                    update={
                        "request": seed.request.model_copy(update={"snapshot": self.snapshot}),
                        "replay": seed.replay.model_copy(update={"retrieval_coverage": coverage}),
                    }
                )
            )
        return SemanticRunRequest(
            tenant_id=self.tenant,
            semantic_run_id=self.snapshot.scope_id,
            principal=self.principal,
            mode=RunMode.ASSIMILATE,
            capabilities=self.app.normal_write_capabilities,
            context=context,
            config=self.runner.config,
            prior_searches=tuple(seeds),
            prior_goal_lookups=self.goal_lookups,
            prior_inquiry_lookup_ids=tuple(sorted(self.inquiry_lookup_ids)),
            prior_investigation_selections=self.investigation_selections,
            retained_state_entry_handles=tuple(
                ObjectLocalStateEntryHandle(token=token)
                for token in self.retained_state_entry_handles
            ),
            direct_state_object_ids=(
                self.bootstrap.object_ids
                if self.runner.identity_selectors and self.runner.execution_mode == "native"
                else ()
            ),
        )

    def turn(self) -> SemanticTurnRequest:
        turn = self.app.semantic_loop.preview_identity_turn(
            self.request(), retain_issued_state_entries=True
        )
        visible = tuple(
            entry.entry.token for owner in turn.object_local_states for entry in owner.entries
        )
        retained = list(dict.fromkeys((*self.retained_state_entry_handles, *visible)))
        if retained != self.retained_state_entry_handles:
            # Validation must retain every issued handle. The preview already reached
            # the fixed point using one fresh snapshot, so persist its final set once.
            self.retained_state_entry_handles = retained
            self.save_recovery()
        self._issued_source_references.update(turn.model_evidence_handles)
        self._issued_source_references.update(
            handle for goal in turn.goals for handle in goal.basis_evidence
        )
        for result in turn.goal_lookup_results:
            self._issue_goal_sources(result)
        self._issued_source_references.update(
            handle for owner in turn.object_local_states for entry in owner.entries
            for handle in (*entry.supporting_evidence_handles,
                           *entry.corroborating_evidence_handles)
        )
        return turn

    def lookup(self, lookup: IdentityBatchLookup) -> dict[str, Any]:
        self.fence()
        assert self.app.identities is not None
        result = []
        for item in lookup.sources:
            if item.source not in self.refs:
                raise ValueError("lookup source was not issued")
            self.runner.sessions.record_lookup(self.tenant, self.batch_id, item.source, item.names)
            self.lookups[item.source] = list(
                dict.fromkeys((*self.lookups.get(item.source, []), *item.names))
            )
            # Novelty is name-scoped. A broad name must not erase a narrow name's check.
            candidates: dict[ObjectId, IdentityCandidate] = {}
            checked_names: list[str] = []
            for name in item.names:
                context = self.app.identities.preview_compact(
                    self.tenant,
                    self.principal,
                    self.refs[item.source],
                    names=(name,),
                    exclude_candidate_ids=tuple(
                        ObjectId(i) for i in self.lookup_seen.get(item.source, [])
                    ),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                )
                candidates.update((c.object_id, c) for c in context.candidates)
                checked_names.extend(context.checked_candidate_names)
            self.lookup_seen[item.source] = list(
                dict.fromkeys((*self.lookup_seen.get(item.source, []), *map(str, candidates)))
            )
            cards = (
                self.offer_candidates(
                    item.source, list(candidates.values()), lookup_names=item.names
                )
                if self.runner.identity_selectors
                else [c.model_dump(mode="json", exclude={"evidence"}) for c in candidates.values()]
            )
            if not self.runner.identity_selectors:
                self.issue(c.object_id for c in candidates.values())
            else:
                # Deliver State for exact requested names before the model drafts changes.
                # Broad lexical candidates remain orientation, without flooding State context.
                names = {normalize_alias(name) for name in item.names}
                state_ids = tuple(
                    candidate.object_id
                    for candidate in candidates.values()
                    if names & {normalize_alias(n) for n in (candidate.name, *candidate.aliases)}
                )
                ids = tuple(dict.fromkeys((*self.bootstrap.object_ids, *state_ids)))
                if ids != self.bootstrap.object_ids:
                    self.bootstrap = self.bootstrap.model_copy(update={"object_ids": ids})
                    self._bootstrap_context = None
                    self.save_recovery()
            result.append(
                {
                    "source": item.source,
                    "candidates": cards,
                    "checked_candidate_names": tuple(dict.fromkeys(checked_names)),
                    "more_candidates_available": any(
                        normalize_alias(name) not in checked_names for name in item.names
                    ),
                    "continuation": "Repeat these names for the next candidate page; "
                    "previously returned candidates remain usable.",
                }
            )
        self.fence()
        return {"sources": result}

    def _wire_keys(self, ref: str, proposals: list[dict[str, Any]]) -> set[tuple[Any, ...]]:
        evidence = self.app.evidence.get(self.tenant, self.refs[ref], self.principal)
        if evidence is None:
            raise IdentityValidationError("identity source is no longer visible")
        keys = set()
        for proposal in proposals:
            mention = proposal["mention"]
            span: tuple[int | None, int | None]
            try:
                span = self._locate_wire_mention(ref, evidence.candidate.content, mention)
            except IdentityValidationError:
                # A rejected location established no referent. Retain its diagnostic
                # record, but permit correcting or dropping that invalid proposal.
                continue
            keys.add((normalize_alias(mention["text"]), *span))
        return keys

    def apply(self, batch: IdentityBatchDecisions | IdentityWireBatchDecisions) -> dict[str, Any]:
        wire_rows = (
            {item.source: item.decisions.model_dump(mode="json") for item in batch.sources}
            if isinstance(batch, IdentityWireBatchDecisions)
            else {}
        )
        wire_locations: dict[str, tuple[tuple[int, int], ...]] = {}
        if isinstance(batch, IdentityWireBatchDecisions):
            try:
                batch, wire_locations = self._convert_wire(batch)
            except IdentityValidationError as error:
                for ref, incoming in wire_rows.items():
                    if ref in self.accepted or ref not in self.refs:
                        continue
                    previous = self.pending.get(ref, {"proposals": []})
                    proposals = list(previous["proposals"])
                    if not proposals and not incoming["proposals"]:
                        continue
                    known = {
                        (
                            normalize_alias(p["mention"]["text"]),
                            p["mention"].get("passage"),
                            p["mention"].get("quote"),
                            p["mention"].get("occurrence"),
                        )
                        for p in proposals
                    }
                    for proposal in incoming["proposals"]:
                        key = (
                            normalize_alias(proposal["mention"]["text"]),
                            proposal["mention"].get("passage"),
                            proposal["mention"].get("quote"),
                            proposal["mention"].get("occurrence"),
                        )
                        if key not in known:
                            proposals.append(proposal)
                            known.add(key)
                    self.pending[ref] = {"proposals": proposals, "wire": True}
                self.save_recovery()
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "error": str(error),
                    **(
                        {"issues": error.issues}
                        if isinstance(error, _IdentityLocatorErrors)
                        else {}
                    ),
                    "pending_sources": list(self.pending),
                    "pending_decisions": self.pending,
                    "accepted": list(self.accepted),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        supplied = {s.source: s.decisions for s in batch.sources}
        withdrawals = {s.source: s.withdrawal_reason for s in batch.sources if s.withdrawal_reason}
        if len(supplied) != len(batch.sources) or not supplied.keys() <= self.refs.keys():
            raise ValueError("identity decisions require unique issued source references")
        order = list(self.refs)
        stop = (
            len(order) if batch.finish else max((order.index(r) + 1 for r in supplied), default=0)
        )
        if not batch.finish and any(
            r not in supplied and r not in self.accepted for r in order[:stop]
        ):
            raise ValueError("unfinished prefix requires explicit decisions, including no-ops")
        for item in batch.sources:
            if item.source not in self.accepted and item.decisions.proposals:
                incoming = wire_rows.get(item.source, item.decisions.model_dump(mode="json"))
                previous = self.pending.get(item.source, {"proposals": []})
                # Retain previously declared occurrences across failed retries, including work
                # behind a rejected source. These are model proposals, not a noun census.
                proposals = list(previous["proposals"])
                if item.source in wire_rows:
                    if previous.get("proposals") and not previous.get("wire"):
                        raise IdentityValidationError("identity repair protocol changed")
                    retained_keys = {
                        (
                            normalize_alias(p["mention"]["text"]),
                            p["mention"].get("passage"),
                            p["mention"].get("quote"),
                            p["mention"].get("occurrence"),
                        )
                        for p in proposals
                    }
                    for proposal in incoming["proposals"]:
                        key = (
                            normalize_alias(proposal["mention"]["text"]),
                            proposal["mention"].get("passage"),
                            proposal["mention"].get("quote"),
                            proposal["mention"].get("occurrence"),
                        )
                        if key not in retained_keys:
                            proposals.append(proposal)
                            retained_keys.add(key)
                    self.pending[item.source] = {"proposals": proposals, "wire": True}
                else:
                    retained = Counter(normalize_alias(p["mention"]["text"]) for p in proposals)
                    seen: Counter[str] = Counter()
                    for proposal in incoming["proposals"]:
                        label = normalize_alias(proposal["mention"]["text"])
                        seen[label] += 1
                        if seen[label] > retained[label]:
                            proposals.append(proposal)
                    self.pending[item.source] = {"proposals": proposals}
        # Save intent before commits: an interruption cannot discard later supplied sources.
        self.save_recovery()
        assert self.app.identities is not None
        for ref in order[:stop]:
            decisions = supplied.get(ref, IdentityModelOutput(proposals=()))
            try:
                if ref in self.accepted:
                    if ref in wire_rows and decisions.proposals:
                        correction_issue = self.correct_wire(
                            ref, decisions, wire_locations[ref], wire_rows[ref]
                        )
                        if correction_issue is not None:
                            return correction_issue
                    elif ref in supplied and ref not in wire_rows:
                        self.accepted[ref].apply(self.translate(decisions))
                    continue
                if (
                    self.pending.get(ref, {}).get("proposals")
                    and not decisions.proposals
                    and ref not in withdrawals
                    and (
                        not self.pending[ref].get("wire")
                        or self._wire_keys(ref, self.pending[ref]["proposals"])
                    )
                ):
                    raise IdentityValidationError(
                        "pending identity requires corrected decisions, supported uncertainty, "
                        "or an explicit withdrawal_reason; omission is not acceptance"
                    )
                if ref in wire_rows:
                    declared_wire = self._wire_keys(
                        ref, self.pending.get(ref, {}).get("proposals", [])
                    )
                    retained_wire = self._wire_keys(ref, wire_rows[ref]["proposals"])
                    labels = {key[0] for key in retained_wire}
                    omitted_wire = sorted(
                        (
                            key
                            for key in declared_wire - retained_wire
                            if key[1] is not None or key[0] not in labels
                        ),
                        key=repr,
                    )
                    omitted: Any = omitted_wire
                    omitted_display: Any = omitted_wire
                else:
                    declared_legacy = Counter(
                        normalize_alias(p["mention"]["text"])
                        for p in self.pending.get(ref, {}).get("proposals", [])
                    )
                    retained_legacy = Counter(
                        normalize_alias(p.mention.text) for p in decisions.proposals
                    )
                    omitted = declared_legacy - retained_legacy
                    omitted_display = dict(omitted)
                if omitted and ref not in withdrawals:
                    raise IdentityValidationError(
                        "pending identity omitted previously submitted mentions: "
                        f"{omitted_display}. "
                        "Retain supported proposals, explicitly retain source uncertainty, or "
                        "provide withdrawal_reason for the removed proposals."
                    )
                self.fence()
                source = SharedIdentitySource(
                    self.app.identities,
                    self.principal,
                    self.refs[ref],
                    self.command(ref),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                    expected_registry_version=self.snapshot.object_cutoff_version,
                    on_demand_candidates=self.runner.identity_selectors,
                )
                creation_issue = self.check_creation_names(ref, source, decisions)
                if creation_issue is not None:
                    return creation_issue
                # Every frozen batch trigger was issued in identity_sources. Supporting
                # another trigger does not require rediscovering it through Search.
                issued = (
                    set(self.refs.values())
                    | self.issued_evidence
                    | {e for s in self.searches for e in s.replay.evidence_ids}
                )
                requested = tuple(
                    dict.fromkeys(
                        s.evidence_id
                        for p in decisions.proposals
                        for s in p.support
                        if s.evidence_id != source.source
                    )
                )
                if not set(requested) <= set(issued):
                    raise IdentityValidationError(
                        "identity support was not issued in initial source context, "
                        "the batch, or Search: " + ", ".join(sorted(set(requested) - set(issued)))
                    )
                if requested:
                    source.extend(requested)
                decisions = self.translate(decisions)
                available = {str(c.object_id) for c in source.context.candidates}
                targets = {t for p in decisions.proposals for t in p.targets}
                additional = tuple(ObjectId(t) for t in sorted((targets & self.issued) - available))
                if additional:
                    source.context = self.app.identities.issue_prepared_objects(
                        self.tenant,
                        self.principal,
                        self.refs[ref],
                        self.command(ref),
                        additional,
                    )
                if ref in withdrawals:
                    self.withdrawals[ref] = withdrawals[ref]
                    self.save_recovery()
                outcome = (
                    source.apply_anchored(
                        self._anchored_wire_output(
                            ref, decisions, wire_locations[ref], wire_rows[ref]
                        )
                    )
                    if ref in wire_rows
                    else source.apply(decisions)
                )
                if outcome["status"] == "rejected":
                    self.issues[ref] = str(outcome["error"])
                    self.save_recovery()
                    self.runner.fault("after_identity_rejection")
                    return {
                        **outcome,
                        "unfinished_source": ref,
                        "pending_sources": list(self.pending),
                        "pending_decisions": self.pending.get(ref),
                        "accepted": list(self.accepted),
                        "state_ready": False,
                        "local_to_object_ids": self.mappings,
                    }
                # Reload the atomic accepted receipt, including anchored output/local mappings.
                source = SharedIdentitySource(
                    self.app.identities,
                    self.principal,
                    self.refs[ref],
                    self.command(ref),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                    on_demand_candidates=self.runner.identity_selectors,
                )
                self.advance(ref, source)
                self.pending.pop(ref, None)
                if ref in withdrawals:
                    self.withdrawals[ref] = withdrawals[ref]
                self.runner.fault("after_identity_checkpoint")
                self.save_recovery()
            except IdentityValidationError as error:
                self.issues[ref] = str(error)
                self.save_recovery()
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "unfinished_source": ref,
                    "pending_sources": list(self.pending),
                    "pending_decisions": self.pending.get(ref),
                    "error": str(error),
                    "accepted": list(self.accepted),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        self.ready = len(self.accepted) == len(self.refs)
        return {
            "status": "accepted",
            "withdrawals": self.withdrawals,
            "sources": {
                ref: {
                    "binding_ids": list(source.result.binding_ids),
                    "unresolved_count": source.result.unresolved_count,
                    "unanchored_mentions": [
                        a.model_dump(mode="json")
                        for a in source.accepted_output.unanchored_mentions
                    ],
                }
                for ref, source in self.accepted.items()
                if source.result is not None and source.accepted_output is not None
            },
            "accepted": list(self.accepted),
            "state_ready": self.ready,
            "local_to_object_ids": self.mappings,
        }

    def translate(self, decisions: IdentityModelOutput) -> IdentityModelOutput:
        mapping = {
            f"{ref}/{local}": target
            for ref, mappings in self.mappings.items()
            for local, target in mappings.items()
        }
        return decisions.model_copy(
            update={
                "proposals": tuple(
                    p.model_copy(update={"targets": tuple(mapping.get(t, t) for t in p.targets)})
                    for p in decisions.proposals
                )
            }
        )

    def lookup_goals(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.fence()
        receipt, result = self.app.semantic_loop.lookup_goals(self.request(), payload)
        self.goal_lookups = (*self.goal_lookups, receipt)
        self.save_recovery()
        self._issue_goal_sources(result)
        return result

    def _issue_goal_sources(self, result: dict[str, Any]) -> None:
        # These are authorized host lookup results, including restored history;
        # the reference identifies a possible read, never source visibility.
        self._issued_source_references.update(
            RunHandle.model_validate_json(json.dumps(handle))
            for goal in (*result.get("goals", ()), *result.get("history", ()))
            for handle in goal.get("basis_evidence", ())
        )

    def lookup_investigations(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.fence()
        if "select_investigation_id" in payload:
            selection = self.app.semantic_loop.select_investigation(self.request(), payload)
            if selection not in self.investigation_selections:
                self.investigation_selections = (*self.investigation_selections, selection)
                self.save_recovery()
            turn = reconciliation_request(self.turn())
            return {
                "reference_authority": "selected_update",
                "activated_investigations": [
                    item.model_dump(mode="json") for item in turn.activated_investigations
                ],
                "allowed_tools": list(turn.allowed_tools),
                "context": turn.model_dump(mode="json"),
            }
        result = self.app.semantic_loop.lookup_investigations(
            self.request(), payload, delivered_ids=self.inquiry_lookup_ids
        )
        self.save_recovery()
        return result

    def search(
        self,
        value: InlineSearchQuestions,
        *,
        initially_visible_evidence_handles: tuple[RunHandle, ...] | None = None,
    ) -> InlineSearchResult:
        # A model response is journaled before its action. If the process stops after the
        # Search receipt but before the workspace result, reconstruct that exact authorized
        # result instead of spending another Search round or returning a duplicate error.
        for seed in self.searches if self.runner.execution_mode == "rebased" else ():
            if (
                tuple(seed.request.questions) == tuple(value.questions)
                and seed.request.delivery_breadth == value.breadth
            ):
                request = self.request()
                hydrated = tuple(
                    self.app.retrieval.hydrate_search_replay(
                        self.tenant, self.principal, item.request, item.replay
                    )
                    for item in request.prior_searches
                )
                index = self.searches.index(seed)
                result = hydrated[index]
                projected = compact_search_results(
                    request.context,
                    hydrated[: index + 1],
                    initially_visible_evidence_handles=self.app.semantic_loop.preview_identity_turn(
                        request.model_copy(update={"prior_searches": ()})
                    ).model_evidence_handles,
                )[-1]
                exposure = self.app.retrieval.expose(self.tenant, self.principal, result.results)
                return InlineSearchResult(
                    identity_evidence_ids={
                        e.handle.token: e.evidence_id for e in exposure.evidence
                    },
                    identity_object_ids={}
                    if self.runner.identity_selectors
                    else {o.handle.token: str(o.object_id) for o in exposure.objects},
                    search=projected,
                    remaining_search_rounds=self.runner.config.max_search_rounds
                    - len(self.searches),
                    request_digest=_digest(value.model_dump(mode="json")),
                    result_digest=_digest(result.model_dump(mode="json")),
                    tool_result_digest=_digest(projected.model_dump(mode="json")),
                    elapsed_milliseconds=0,
                )
        if len(self.searches) >= self.runner.config.max_search_rounds:
            raise ValueError("shared Search budget exhausted")
        if len(value.questions) > self.runner.config.max_questions_per_search:
            raise ValueError("shared Search question budget exhausted")
        for question in value.questions:
            if question.strip().casefold().startswith("evidence:"):
                token = question.strip().partition(":")[2]
                if token not in {h.token for h in self._issued_source_references}:
                    raise ValueError(
                        "Exact Evidence read requires one bare issued Evidence reference; "
                        "copy a basis_evidence token from the current Goal or an issued "
                        "State/source reference as evidence:<token>."
                    )
        previous = {
            key
            for search in self.searches
            for key in InlineSearchQuestions(
                questions=search.request.questions,
                breadth=search.request.delivery_breadth,
            ).question_keys()
        }
        if any(key in previous for key in value.question_keys()):
            raise ValueError("duplicate Search question; use the previously returned result")
        request = self.request()
        prior = tuple(
            self.app.retrieval.hydrate_search_replay(
                self.tenant, self.principal, s.request, s.replay
            )
            for s in request.prior_searches
        )
        max_results, max_characters = value.budget_limits(
            self.runner.config.search_max_results,
            self.runner.config.search_max_characters,
        )
        anchors = anchors_from_contexts(request.context, *(s.results for s in prior))
        anchors = anchors.model_copy(update={
            "shown_handles": tuple(sorted(
                {*anchors.shown_handles, *self._issued_source_references}, key=str,
            )),
            "shown_evidence_handles": tuple(sorted(
                {*anchors.shown_evidence_handles, *self._issued_source_references}, key=str,
            )),
        })
        search = SearchRequest(
            delivery_breadth=value.breadth,
            questions=value.questions,
            snapshot=self.snapshot,
            anchors=anchors,
            budget=RetrievalBudget(
                max_results=max_results,
                max_characters=max_characters,
            ),
        )
        result = self.app.retrieval.search(self.tenant, self.principal, search)
        replay = self.app.retrieval.make_search_replay_payload(self.tenant, self.principal, result)
        seed = PriorSearch(request=search, replay=replay)
        self.runner.sessions.record_search(self.tenant, self.batch_id, seed.model_dump(mode="json"))
        self.searches.append(seed)
        projected = compact_search_results(
            request.context,
            (*prior, result),
            initially_visible_evidence_handles=(
                initially_visible_evidence_handles
                if initially_visible_evidence_handles is not None
                else self.app.semantic_loop.preview_identity_turn(
                    request.model_copy(update={"prior_searches": ()})
                ).model_evidence_handles
            ),
        )[-1]
        digest = _digest(result.model_dump(mode="json"))
        exposure = self.app.retrieval.expose(self.tenant, self.principal, result.results)
        self.issue(o.object_id for o in exposure.objects)
        return InlineSearchResult(
            identity_evidence_ids={e.handle.token: e.evidence_id for e in exposure.evidence},
            identity_object_ids={}
            if self.runner.identity_selectors
            else {o.handle.token: str(o.object_id) for o in exposure.objects},
            search=projected,
            remaining_search_rounds=self.runner.config.max_search_rounds - len(self.searches),
            request_digest=_digest(value.model_dump(mode="json")),
            result_digest=digest,
            tool_result_digest=_digest(projected.model_dump(mode="json")),
            elapsed_milliseconds=0,
        )
