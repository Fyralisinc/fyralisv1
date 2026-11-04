"""Provider-free work counts through current store methods; no database access."""

import hashlib
import json
from collections import Counter
from unittest.mock import patch

import pytest

from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.semantic_loop.capabilities import CapabilityReference, CapabilityView
from fyralis.semantic_loop.capability_store import PostgresCapabilityStore
from fyralis.semantic_loop.errors import SemanticRunConflict
from tests.capabilities.test_core import apply, create

BASE = apply((create(),))[0]
PRINCIPAL = PrincipalContext(
    tenant_id=TenantId("shape-tenant"), principal_id=PrincipalId("shape-reader"), policy_version=1
)


def records_for(edges):
    records = {}
    for name, children in edges.items():
        steps = (
            tuple(
                BASE.definition.steps[0].model_copy(
                    update={
                        "key": f"step-{index}",
                        "component": CapabilityReference(capability_id=child, version=1),
                    }
                )
                for index, child in enumerate(children)
            )
            or BASE.definition.steps
        )
        records[name] = BASE.model_copy(
            update={
                "capability_id": name,
                "definition": BASE.definition.model_copy(update={"steps": steps}),
            }
        )
    return records


class Fixture:
    def __init__(self, edges, *, same_publication=True, publication_of=None):
        self.count = Counter()
        self.records = records_for(edges)
        groups = {}
        for name, record in self.records.items():
            publication = (
                publication_of(name)
                if publication_of is not None
                else "shared"
                if same_publication
                else name
            )
            groups.setdefault(publication, []).append(record)
        self.rows = {}
        for publication, records in groups.items():
            values = [r.model_dump(mode="json") for r in records]
            request, context, prefix = {}, {}, {"questions": []}
            for record in records:
                self.rows[record.capability_id] = {
                    "capability_id": record.capability_id,
                    "version": 1,
                    "publication_id": publication,
                    "basis_cutoff": 1,
                    "basis_digest": PostgresCapabilityStore._basis_digest(
                        request, context, values, prefix
                    ),
                    "request": request,
                    "context": context,
                    "records": values,
                    "conversation_prefix": prefix,
                    "record": record.model_dump(mode="json"),
                }
        self.store = PostgresCapabilityStore(self.connection, self.prepare)

    def prepare(self, *args):
        self.count["prepare"] += 1
        self.count["fresh_authorize"] += 1

        def fresh(principal):
            self.count["fresh_authorize"] += 1

        return fresh

    def connection(self):
        owner = self

        class Connection:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def cursor(self, **kwargs):
                return self

            def execute(self, query, params):
                if "SELECT capability_id,version FROM (" in query:
                    owner.count["catalog_queries"] += 1
                    self.results = [(name, 1) for name in sorted(owner.records)][
                        params[8] : params[8] + params[7]
                    ]
                elif "unnest" in query:
                    owner.count["header_queries"] += 1
                    self.results = [
                        owner.stamped(owner.rows[name]) for name in params[2] if name in owner.rows
                    ]
                    owner.count["header_rows"] += len(self.results)
                elif "SELECT v.record,p.*" in query:
                    owner.count["wide_fetches"] += 1
                    self.results = [owner.stamped(owner.rows[params[2]])]
                elif "predecessor_version_id=ANY" in query:
                    owner.count["review_vertices"] += 1
                    self.results = []
                elif "SELECT v.record FROM" in query:
                    owner.count["current_child_edges"] += 1
                    self.results = [owner.rows[params[2]]]
                elif "SELECT record FROM semantic_runs.capability_versions" in query:
                    owner.count["prior_child_edges"] += 1
                    self.results = [owner.rows[params[2]]]
                else:
                    raise AssertionError(query)
                return self

            def fetchone(self):
                return self.results[0] if self.results else None

            def fetchall(self):
                return self.results

        return Connection()

    def stamped(self, row):
        body = [row[field] for field in ("request", "context", "records", "conversation_prefix")]
        return {
            **row,
            "receipt_fingerprint": hashlib.sha256(
                json.dumps(body, sort_keys=True).encode()
            ).hexdigest(),
            "record_fingerprint": self.record_fingerprint(row["record"]),
            "member_fingerprints": [
                [
                    value["capability_id"],
                    value["version"],
                    self.record_fingerprint(value),
                    self.rows[value["capability_id"]]["publication_id"],
                    self.record_fingerprint(self.rows[value["capability_id"]]["record"]),
                ]
                for value in row["records"]
            ],
        }

    @staticmethod
    def record_fingerprint(record):
        return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()

    def read(self, name, *, review=False):
        return self.store.get(
            PRINCIPAL, CapabilityReference(capability_id=name, version=1), review=review
        )


@pytest.mark.parametrize("size", [2, 8, 65])
def test_sibling_references_share_one_preparation_across_fresh_reads(size):
    fixture = Fixture({f"alias-{i}": () for i in range(size)})
    first = [fixture.read(name) for name in fixture.records]
    assert fixture.count["prepare"] == 1
    assert fixture.count["fresh_authorize"] == size
    assert len(fixture.store._receipts) == 1
    fixture.count.clear()
    assert [fixture.read(name) for name in fixture.records] == first
    assert fixture.count["prepare"] == fixture.count["wide_fetches"] == 0
    assert fixture.count["fresh_authorize"] == size
    assert fixture.count["header_rows"] == size


def test_unrelated_cached_publications_do_not_expand_requested_header_work():
    fixture = Fixture({f"member-{i}": () for i in range(65)}, same_publication=False)
    for name in list(fixture.records)[:64]:
        fixture.read(name)
    fixture.count.clear()
    fixture.read("member-63")
    assert fixture.count["header_rows"] == 1
    assert fixture.count["header_queries"] == 1
    assert fixture.count["wide_fetches"] == 0


@pytest.mark.parametrize("depth,width", [(6, 1), (4, 2), (6, 2), (8, 2)])
def test_component_review_evaluates_vertices_and_edges_once(depth, width):
    levels = [[f"level-{level}-node-{node}" for node in range(width)] for level in range(depth)] + [
        ["root"]
    ]
    edges = {
        name: (() if level == 0 else tuple(levels[level - 1]))
        for level, names in enumerate(levels)
        for name in names
    }
    fixture = Fixture(edges)
    with fixture.store.authorization_boundary():
        first = fixture.read("root", review=True)
        assert not first.needs_review
        assert fixture.read("root", review=True) == first
        assert fixture.count["review_vertices"] == len(edges)
        assert fixture.count["current_child_edges"] == sum(map(len, edges.values()))
    fixture.count.clear()
    assert fixture.read("root", review=True) == first
    assert fixture.count["review_vertices"] == len(edges)
    assert fixture.count["fresh_authorize"] == 1


@pytest.mark.parametrize("size", [1, 65, 96])
def test_cold_publication_work_is_linear_independent_of_warm_cache_capacity(size):
    fixture = Fixture({f"member-{i}": () for i in range(size)}, same_publication=False)
    refs = tuple(CapabilityReference(capability_id=name, version=1) for name in fixture.records)
    first = fixture.store.get_many(PRINCIPAL, (*refs, *refs), review=False)
    assert fixture.count["prepare"] == fixture.count["fresh_authorize"] == size
    assert fixture.count["header_queries"] == 0
    assert len(fixture.store._receipts) <= 64
    fixture.count.clear()
    assert fixture.store.get_many(PRINCIPAL, (*refs, *refs), review=False) == first
    assert fixture.count["prepare"] <= size
    assert fixture.count["fresh_authorize"] == size
    assert fixture.count["header_rows"] + fixture.count["wide_fetches"] == size
    assert fixture.count["wide_fetches"] == max(0, size - 64)


def test_cycle_tainted_reviews_do_not_become_path_independent_memo_entries():
    fixture = Fixture({"a": ("b", "clean"), "b": ("a",), "clean": ()})
    with fixture.store.authorization_boundary():
        assert fixture.read("a", review=True).needs_review
        assert fixture.read("b", review=True).needs_review
        memo = fixture.store._reviews.get()
        assert all(key[2] not in {"a", "b"} for key in memo)
        assert any(key[2] == "clean" for key in memo)


def test_operation_preparation_survives_lru_eviction_before_a_later_sibling():
    edges = {f"publication-{i}-{member}": () for i in range(65) for member in ("a", "b")}
    fixture = Fixture(edges, publication_of=lambda name: name.rsplit("-", 1)[0])
    refs = tuple(
        CapabilityReference(capability_id=f"publication-{i}-{member}", version=1)
        for member in ("a", "b")
        for i in range(65)
    )
    fixture.store.get_many(PRINCIPAL, refs, review=False)
    assert fixture.count["prepare"] == fixture.count["wide_fetches"] == 65
    assert fixture.count["fresh_authorize"] == 65
    assert fixture.count["header_queries"] == 0
    assert len(fixture.store._receipts) == 64


def test_single_requested_member_does_not_fill_all_siblings_into_operation_records():
    fixture = Fixture({f"alias-{i}": () for i in range(65)})
    with fixture.store.authorization_boundary():
        fixture.read("alias-0")
        assert len(fixture.store._records.get()) == 1
        fixture.read("alias-1")
        assert len(fixture.store._records.get()) == 2
        assert fixture.count["prepare"] == fixture.count["fresh_authorize"] == 1


def test_deep_review_uses_one_push_pop_stack_and_copies_only_public_outputs():
    class Visiting(set):
        pushes = 0
        pops = 0

        def __or__(self, other):
            raise AssertionError("Copying the whole ancestor path is quadratic on a chain")

        def add(self, item):
            self.pushes += 1
            return super().add(item)

        def remove(self, item):
            self.pops += 1
            return super().remove(item)

    edges = {f"node-{i}": (() if i == 0 else (f"node-{i - 1}",)) for i in range(81)}
    fixture = Fixture(edges)
    stack = Visiting()
    original_copy = CapabilityView.model_copy
    with (
        fixture.store.authorization_boundary(),
        patch.object(
            CapabilityView, "model_copy", autospec=True, side_effect=original_copy
        ) as copies,
    ):
        assert not fixture.store._get(
            PRINCIPAL,
            CapabilityReference(capability_id="node-80", version=1),
            _review_stack=stack,
        ).needs_review
        assert copies.call_count == 0
        assert not stack and stack.pushes == stack.pops == len(edges)
        view = fixture.read("node-80", review=True)
        assert copies.call_count == 1
        copies.reset_mock()
        fixture.store.authorize_views(PRINCIPAL, (view,))
        assert copies.call_count == 0


@pytest.mark.parametrize("size", [3, 17, 41])
def test_warm_declared_dependency_closure_primes_one_reachable_batch(size):
    names = [f"reachable-{i}" for i in range(size)]
    fixture = Fixture({name: () for name in (*names, "unrelated")}, same_publication=False)
    for index, name in enumerate(names):
        row = fixture.rows[name]
        row["context"] = {
            "references": [{"capability_id": names[index - 1], "version": 1}] if index else []
        }
        row["basis_digest"] = fixture.store._basis_digest(
            row["request"], row["context"], row["records"], row["conversation_prefix"]
        )

    def prepare(principal, request_json, context_json, prefix):
        fixture.count["prepare"] += 1
        dependencies = tuple(
            CapabilityReference.model_validate(value)
            for value in context_json.get("references", ())
        )

        def authorize(viewer):
            fixture.count["fresh_authorize"] += 1
            fixture.store.get_many(viewer, dependencies, review=False)

        authorize._capability_references = dependencies
        authorize(principal)
        return authorize

    fixture.store._authorize_basis = prepare
    fixture.read("unrelated")
    fixture.count.clear()
    expected = fixture.read(names[-1])
    assert fixture.count["wide_fetches"] == fixture.count["prepare"] == size
    assert fixture.count["header_queries"] == 0
    fixture.count.clear()
    assert fixture.read(names[-1]) == expected
    assert fixture.count["header_queries"] == 1
    assert fixture.count["header_rows"] == size
    assert fixture.count["wide_fetches"] == fixture.count["prepare"] == 0
    assert fixture.count["fresh_authorize"] == size


def test_catalog_primes_its_actual_frontier_once_and_keeps_per_row_denial_filter():
    fixture = Fixture({f"member-{i}": () for i in range(4)}, same_publication=False)
    refs = tuple(CapabilityReference(capability_id=name, version=1) for name in fixture.records)
    fixture.store.get_many(PRINCIPAL, refs, review=False)
    fixture.count.clear()
    views, offset = fixture.store.catalog_page(PRINCIPAL, (BASE.provider_object_id,), limit=8)
    assert offset is None and len(views) == 4
    assert fixture.count["header_queries"] == 1
    assert fixture.count["header_rows"] == fixture.count["fresh_authorize"] == 4

    def denied(principal):
        raise PermissionError("Original input withdrawn")

    fixture.store._receipts[
        (*fixture.store._scope(PRINCIPAL), PRINCIPAL.model_dump_json(), "member-1")
    ].authorize = denied
    views, offset = fixture.store.catalog_page(PRINCIPAL, (BASE.provider_object_id,), limit=8)
    assert offset is None
    assert [view.record.capability_id for view in views] == ["member-0", "member-2", "member-3"]
    original = fixture.store._prime_receipt_stamps
    first = True

    def changed_group(principal, references):
        nonlocal first
        if first:
            first = False
            raise SemanticRunConflict("Catalog group changed")
        return original(principal, references)

    with patch.object(fixture.store, "_prime_receipt_stamps", changed_group):
        corrected, offset = fixture.store.catalog_page(
            PRINCIPAL, (BASE.provider_object_id,), limit=8
        )
    assert offset is None and corrected == views
