"""Source-cited authored conversation for the explicit synthetic company scenario."""

from __future__ import annotations

import re

from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.types import MessageInterpretation


class ProductionStyleAsk:
    def __init__(self, fallback):
        self.fallback = fallback
        self.company_context = {}
        self.calls = []
        self.requests = []

    def deliberate(self, request):
        text = request.question_user_message or ""
        lower = text.casefold()
        work = bool(re.match(r"^(run|prepare|produce|generate|reconcile)\b", lower)) and any(
            word in lower for word in ("supplier", "purchase", "accepted", "onboarding", "release")
        )
        work = work or lower.startswith("check the newly accepted")
        if work:
            response = self.fallback.deliberate(request)
            calls = tuple(
                call.model_copy(
                    update={
                        "segments": (
                            AnswerSegment(
                                text=(
                                    "I'll check the current company method and inputs, "
                                    "then show the work here."
                                ),
                                factual=False,
                            ),
                        ),
                        "coverage_statement": (
                            "Synthetic demo: authored decisions, real local tools."
                        ),
                    }
                )
                if isinstance(call, AnswerCall)
                else call
                for call in response.calls
            )
            self.calls.append(text)
            self.requests.append({"question": text, "kind": "work"})
            return SemanticTurnResponse(calls=calls)
        allowed = tuple(str(tool) for tool in request.allowed_tools)
        interpretation = (
            MessageInterpretation() if request.question_user_message is not None else None
        )
        self.calls.append(text)
        self.requests.append({"question": text, "allowed_tools": allowed, "kind": "read"})
        key = (
            "release"
            if any(w in lower for w in ("release", "f-77", "f77", "test report"))
            else "supplier"
            if any(w in lower for w in ("supplier", "purchase", "overdue", "receipt"))
            else "onboarding"
            if any(w in lower for w in ("onboard", "new employee", "ana"))
            else "quality"
            if any(w in lower for w in ("quality", "inspection", "calibration"))
            else "customer"
            if any(w in lower for w in ("customer", "launch", "pilot"))
            else "operating_review"
        )
        visible = [
            *request.context.visible_evidence,
            *(item for page in request.search_results for item in page.results.visible_evidence),
        ]
        original = self.company_context.get("source_texts", {}).get(key)
        source = next((item for item in visible if item.content == original), None)
        if "search_memory" in allowed and ("answer" not in allowed or source is None):
            return SemanticTurnResponse(calls=(SearchCall(questions=("DEMO-GOAL-" + key,)),))
        summary = self.company_context.get("source_summaries", {}).get(key, "")
        if source is None or not summary or summary not in source.content:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        message_interpretation=interpretation,
                        segments=(
                            AnswerSegment(
                                text=(
                                    "This demo has saved goal assessments, review decisions "
                                    "and local work. Open Company goals for the current records, "
                                    "or ask about supplier exceptions, F-77 release readiness, "
                                    "onboarding, quality or customers."
                                ),
                                factual=False,
                            ),
                        ),
                        coverage_statement=(
                            "This question is outside the cited synthetic scenario evidence."
                        ),
                    ),
                )
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    message_interpretation=interpretation,
                    segments=(
                        AnswerSegment(
                            text=summary, factual=True, citation_handles=(source.handle,)
                        ),
                    ),
                    coverage_statement=(
                        "Based on the saved synthetic operating note. Local preparation does not "
                        "establish employee acceptance, release approval or external delivery."
                    ),
                ),
            )
        )
