"""Explicit authored personal preparation over native synthetic company records.

This is demo composition, not a semantic model or an API response substitute.
The existing PersonGoalSession checks exact delivered quotations and canonical
participation, and PersonGoalService owns custody, publication and replay.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fyralis.foundation import ObjectId

SUPPORT_FIELDS = ("relationship", "priority", "status", "next")


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


class AuthoredHomeReview:
    """A bounded, source-checked fixture response; no transport is installed."""

    def __init__(self, context):
        self.profiles = tuple(context["home_cards"])
        self.sources = {key: str(value) for key, value in context["source_ids"].items()}
        self.calls = 0

    def prepare_person_goals(self, session):
        self.calls += 1
        session.begin_phase(review=False)
        packet = session.packet()
        profiles = {profile["key"]: profile for profile in self.profiles}
        cards, unresolved, inspected = [], [], {}
        for goal in packet["goals"]:
            handle = goal["handle"]
            material = session.goal(handle)
            matching = [
                profile
                for profile in self.profiles
                if profile["desired_state"] == material["goal"]["desired_state"]
            ]
            if len(matching) != 1 or handle not in packet["direct_person_goals"]:
                unresolved.append(handle)
                continue
            profile = matching[0]
            key = profile["key"]
            if key in inspected:
                raise ValueError("A personal demo source must identify exactly one native Goal")
            delivered = material["sources"]
            if not any(str(source["evidence_id"]) == self.sources[key] for source in delivered):
                delivered = session.search(profile["source_query"])["sources"]
            source = next(
                (source for source in delivered if str(source["evidence_id"]) == self.sources[key]),
                None,
            )
            if source is None:
                raise ValueError(
                    "The personal demo original was not delivered through native search"
                )
            card = {
                field: profile[field]
                for field in (
                    "title",
                    "relationship",
                    "priority",
                    "priority_reason",
                    "status",
                    "position",
                    "next_move",
                    "next_reason",
                )
            }
            card["goal"] = handle
            for field in SUPPORT_FIELDS:
                quote = profile[field + "_quote"]
                if quote not in source["text"]:
                    raise ValueError("The authored personal view needs an exact original quote")
                card[field + "_support"] = [{"source": source["handle"], "quote": quote}]
            inspected[key] = (handle, source, card)
            cards.append(card)
        missing = set(profiles) - inspected.keys()
        if missing:
            raise ValueError(
                "Native personal participation/source support is missing for: "
                + ", ".join(sorted(missing))
            )
        priority = {"now": 0, "next": 1, "later": 2, "uncertain": 3}
        cards.sort(key=lambda card: priority[card["priority"]])
        result = {
            "cards": cards,
            "dispositions": [
                {
                    "goals": unresolved,
                    "disposition": "unresolved",
                    "reason": "No authored personal assessment for these other native Goals.",
                }
            ]
            if unresolved
            else [],
            "coverage": (
                "Authored synthetic demonstration: "
                + str(len(cards))
                + " source-backed personal Goals reviewed; other Goals remain unresolved. "
                "Priorities and next moves are controlled examples, not live-model judgments."
            ),
        }
        submitted = session.submit(result)
        if not submitted.get("acknowledged"):
            raise ValueError(submitted.get("error", "Personal Goal submission was rejected"))
        session.begin_phase(review=True)
        review = session.review_packet()
        # Independent fixed fixture expectations: account for the supplied source
        # profiles and verify their exact original support in the review closure.
        reviewed = review["proposed_view"]
        if len(reviewed["cards"]) != len(profiles):
            raise ValueError("The authored personal review omitted a required source profile")
        for profile in self.profiles:
            handle, source, expected = inspected[profile["key"]]
            actual = next(card for card in reviewed["cards"] if card["goal"] == handle)
            if actual != expected:
                raise ValueError("The reviewed personal card differs from its authored expectation")
            for field in SUPPORT_FIELDS:
                quote = profile[field + "_quote"]
                if not any(quote in text for text in review["delivered_sources"][source["handle"]]):
                    raise ValueError("The independent personal review lacks its original passage")
        session.check_coverage({"complete": True, "missing_or_incorrect": []})
        return session.released_result().model_dump(mode="json")


def install_production_style_home(
    runtime, principal, seed, context, directory: Path, *, read_only=False
):
    """Configure native readers and explicitly prepare once; readback never infers.

    ``home_cards`` contains an exact desired state/source query, authored fields,
    and four exact source quotes.
    The separate rich context installer owns native sources/relationships. This
    helper never repairs missing participation, writes canonical Goals or queues
    background preparation.
    """
    owners = frozenset(ObjectId(str(value)) for value in context["owner_ids"])
    reader = runtime.goal_gaps._reader_authorizer
    if not owners or reader is None:
        raise ValueError("Personal demo preparation requires the native Goal owner/reader scope")
    person = seed.actor.object_id
    service = runtime.person_goals
    service._owners = owners
    service._reader = lambda actor, goal: (
        actor == principal and goal.owner_object_id in owners and reader(actor, goal)
    )
    service._person = person
    model = None if read_only else AuthoredHomeReview(context)
    service._model = model
    service._authorize = (
        None if read_only else lambda actor, selected: actor == principal and selected == person
    )
    prepared = None
    if not read_only:
        digest = hashlib.sha256(
            _json({key: context[key] for key in ("goal_ids", "source_ids", "home_cards")}).encode()
        ).hexdigest()[:24]
        prepared = service.prepare(principal, person, "production-style-home:" + digest)
    view = service.read(principal, person)
    metadata = {
        "meaning": (
            "Authored source-backed native personal view; no actual-model priority judgment."
        ),
        "person_id": str(person),
        "owner_ids": sorted(map(str, owners)),
        "read_only": read_only,
        "authored_preparation_calls": 0 if model is None else model.calls,
        "physical_model_calls": 0,
        "prepared": prepared,
        "view_id": None if view is None else view["view_id"],
        "card_count": 0 if view is None else len(view["cards"]),
        "freshness": None if view is None else view["freshness"],
        "view": view,
    }
    if not read_only:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "personal-home.json").write_text(json.dumps(metadata, indent=2, default=str))
    return metadata
