"""The browser's explicitly selected and durable read-only analytics scope."""

import re
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field

from fyralis.app import AnalyticsDomain as AnalyticsDomain
from fyralis.foundation import Contract

AnalyticsAccess = Literal["read", "import"]
AnalyticsFilterKey = Annotated[str, Field(pattern=r"^[a-z][a-z_]{0,39}$")]
AnalyticsFilter = Annotated[str, Field(min_length=1, max_length=160)]


class AnalyticsAskContext(Contract):
    domain: AnalyticsDomain
    as_of: AwareDatetime | None = None
    revision: Annotated[int, Field(ge=1)] | None = None
    filters: dict[AnalyticsFilterKey, AnalyticsFilter] = Field(default_factory=dict, max_length=16)
    finding_id: Annotated[str, Field(pattern=r"^finding-[0-9a-f]{64}$")] | None = None


_TOPICS = {
    "procurement": re.compile(
        r"\b(procurement|purchases?|landed|freight|suppliers?|grades?|spend|costs?|prices?|volumes?)\b",
        re.IGNORECASE,
    ),
    "inventory": re.compile(
        r"\b(inventory|stocks?|balances?|transfers?|receipts?|warehouses?|movements?|routes?|"
        r"received|unmatched|returned|shortage|dispatch)\b",
        re.IGNORECASE,
    ),
    "receivables": re.compile(
        r"\b(receivables?|aging|ageing|exposure|credit|dealers?|collections?|overdue|balances?|"
        r"due|payments?|invoices?)\b",
        re.IGNORECASE,
    ),
    "sales": re.compile(
        r"\b(dealers?|sales|volumes?|tonnes?|declines?|recover\w*)\b", re.IGNORECASE
    ),
    "profitability": re.compile(r"\b(profit\w*|margin|contribution|sales|costs?)\b", re.IGNORECASE),
    "cash_forecast": re.compile(
        r"\b(cash|forecast|reserves?|obligations?|runway|payroll)\b", re.IGNORECASE
    ),
    "expense_audit": re.compile(
        r"\b(expenses?|payments?|audit|invoices?|credits?|duplicates?)\b", re.IGNORECASE
    ),
    "working_capital": re.compile(
        r"\b(capital|dormant|stock|inventory|excess|valuation)\b", re.IGNORECASE
    ),
    "freight_audit": re.compile(
        r"\b(freight|routes?|carriers?|transport\w*|bills?|credits?)\b", re.IGNORECASE
    ),
}
_READ_REQUEST = re.compile(
    r"^\s*(?:please\s+)?(?:what|how|which|who|why|where|when|is|are|does|did|do|show|give|list|"
    r"compare|summarize|explain|tell|report|calculate|can|could)\b",
    re.IGNORECASE,
)


def analytics_question_supported(domain: AnalyticsDomain, question: str) -> bool:
    return bool(_READ_REQUEST.search(question) and _TOPICS[domain].search(question))


def analytics_answer_text(
    context: AnalyticsAskContext, data: dict[str, Any]
) -> tuple[str, str, str]:
    """Render only values already calculated by the scoped analytics query."""
    coverage = data.get("coverage")
    statement = coverage if isinstance(coverage, str) else "Based on the accepted ERP export."
    if isinstance(coverage, dict):
        messages = coverage.get("issues") or coverage.get("warnings")
        description = coverage.get("message") or coverage.get("note") or coverage.get("reason")
        if isinstance(description, str):
            statement = description
        elif isinstance(messages, list) and all(isinstance(value, str) for value in messages):
            statement = " ".join(messages) or statement
    rows = data.get("rows") or []
    view = context.filters.get("view")
    if context.domain == "procurement" and view in {"price_trend", "volume_trend"}:
        rows = data.get("trends") or []
    elif context.domain == "receivables" and view == "collections_trend":
        rows = [row for row in data.get("trends", []) if row.get("status") == "complete"]
    elif context.domain == "receivables" and view == "collections_queue":
        rows = data.get("queue") or []
    elif context.domain == "receivables" and "invoice_id" not in context.filters:
        rows = data.get("accounts") or []
    summary = data.get("summary")
    headings = {"source", "source_rows", "sources", "citations", "finding_id", "physical_row"}

    def fields(row: dict[str, Any], prefix: str = "", depth: int = 0) -> Iterator[str]:
        for key, value in row.items():
            if key in headings or value is None or isinstance(value, bool):
                continue
            label = prefix + key.replace("_", " ")
            if isinstance(value, (str, int, float)):
                yield f"{label} {value}"
            elif isinstance(value, dict) and depth < 1:
                yield from fields(value, label + " ", depth + 1)
            elif key == "periods" and isinstance(value, list) and depth < 1:
                for period in value[:2]:
                    if isinstance(period, dict):
                        yield from fields(period, "", depth + 1)

    lines = [", ".join(fields(row)) for row in rows[:20] if isinstance(row, dict)]
    rendered = "\n".join(line for line in lines if line)
    if not rendered:
        if (
            context.domain == "receivables"
            and view == "collections_queue"
            and isinstance(coverage, dict)
            and coverage.get("status") == "complete"
            and isinstance(summary, str)
        ):
            return summary, statement, "answer"
        return (
            summary
            if isinstance(summary, str) and context.domain == "receivables"
            else "The accepted ERP export has no verified figures for this view.",
            statement,
            "abstention",
        )
    if len(rows) > 20:
        statement += " Open the analytics view for all rows."
    if isinstance(summary, str) and summary:
        rendered = summary + "\n\n" + rendered
    return rendered, statement, "answer"
