"""Read-only presentation of persisted, publicly accessible company understanding."""
import json
from datetime import UTC, datetime, time
from functools import lru_cache

import psycopg

from fyralis.foundation import ObjectId, PrincipalContext, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop.object_states import PostgresObjectLocalStateStore

from demo.rook.server import public_source


class Company:
    def __init__(self, database):
        self.connect = lambda: psycopg.connect(
            "postgresql:///" + database, options="-c default_transaction_read_only=on"
        )
        self.principal = PrincipalContext.model_validate_json(json.dumps(dict(
            tenant_id="rook-shared48", principal_id="object-test", compartments=[], policy_version=1
        )))
        self.store = PostgresObjectLocalStateStore(self.connect)
        self.base = PostgresRetrieval(self.connect).bootstrap(
            self.principal.tenant_id, self.principal,
            BootstrapRequest(mode=BootstrapMode.ANSWER, scope_id=RunId("rook-company-browser"), question="Rook Systems"),
        ).snapshot

    def _sources(self, cutoff):
        with self.connect() as c:
            rows = [r[0] for r in c.execute(
                """SELECT to_jsonb(e) FROM evidence.items e WHERE tenant_id=%s
                AND access_compartments <@ %s::text[] AND recorded_at<=%s
                AND evidence.current_document_evidence_visible(tenant_id,evidence_id,%s,%s::text[])
                ORDER BY evidence_sequence""",
                (str(self.principal.tenant_id), [], cutoff, str(self.principal.principal_id), []),
            )]
        result = {}
        for row in rows:
            source = public_source(row)
            source.update(recorded_at=row["recorded_at"], sequence=row["evidence_sequence"])
            locator = str(source["source_locator"])
            source["channel"] = next((name for name in ("slack", "jira", "notion", "standup") if name in locator), "standup")
            result[row["evidence_id"]] = source
        return result

    @staticmethod
    def _entry(entry, sources, visible):
        ids = [str(value) for value in entry.full_support_evidence_ids]
        # Refuse partial source projection; the authorized store is the admission/read authority.
        if not ids or not set(ids) <= set(sources):
            return None
        return dict(id=entry.entry_id, version_id=entry.entry_version_id, version=entry.entry_version,
                    question=entry.dimension or "Recorded understanding", statement=entry.statement,
                    sources=ids, related=[str(i) for i in entry.grounded_object_ids if str(i) in visible],
                    mode=entry.formation_mode, recorded_at=entry.created_at.isoformat(),
                    predecessor=entry.predecessor_version_id)

    @lru_cache(maxsize=70)
    def snapshot(self, day="latest"):
        if day == "latest":
            cutoff = self.base.frozen_at
        else:
            date = datetime.strptime(day, "%Y-%m-%d").date()
            if not "2026-07-01" <= day <= "2026-08-31":
                raise ValueError("Choose a date in July or August 2026")
            cutoff = datetime.combine(date, time.max, UTC)
        sources = self._sources(cutoff)
        sequence = max((s["sequence"] for s in sources.values()), default=0)
        frozen = self.base.model_copy(update={"frozen_at": cutoff, "evidence_cutoff_sequence": sequence})
        with self.connect() as c:
            ids = tuple(ObjectId(row[0]) for row in c.execute(
                """SELECT object_id FROM objects.objects WHERE tenant_id=%s AND created_at<=%s
                AND objects.identity_visible(tenant_id,object_id,%s,%s::text[])
                AND NOT EXISTS (SELECT 1 FROM objects.object_merges m
                    WHERE m.tenant_id=objects.objects.tenant_id AND m.source_object_id=objects.objects.object_id)
                ORDER BY object_id""",
                (str(self.principal.tenant_id), cutoff, str(self.principal.principal_id), []),
            ))
        view = self.store.load(self.principal.tenant_id, self.principal, frozen, ids)
        visible = set(map(str, ids))
        objects = []
        for target in view.targets:
            entries = []
            if target.current:
                entries = [projected for entry in target.current.active_entries
                           if (projected := self._entry(entry, sources, visible))]
            objects.append(dict(id=str(target.object_id), name=target.canonical_name,
                                kind=target.object_kind.value, entries=entries,
                                state_version=target.current.state_version if target.current else 0))
        inquiries = []
        if day == "latest":
            with self.connect() as c:
                for row in c.execute(
                    """SELECT investigation_id,question,materiality,resolution_need,status,
                    focus_object_ids,created_at FROM semantic_runs.investigations
                    WHERE tenant_id=%s AND (access_compartments || state_access_compartments)<@%s::text[]
                    ORDER BY created_at DESC""", (str(self.principal.tenant_id), []),
                ):
                    inquiries.append(dict(id=row[0], question=row[1], why=row[2], needed=row[3],
                                          status=row[4], related=[x for x in row[5] if x in visible], recorded_at=row[6].isoformat()))
        return dict(day=day, cutoff=cutoff.isoformat(), objects=objects, sources=sources, inquiries=inquiries,
                    counts=dict(objects=len(objects), people=sum(o["kind"] == "person" for o in objects),
                                entries=sum(len(o["entries"]) for o in objects), sources=len(sources),
                                learned=sum(e["mode"] == "synthesized" for o in objects for e in o["entries"])))

    @lru_cache(maxsize=64)
    def history(self, object_id):
        latest = self.snapshot()
        visible = {o["id"] for o in latest["objects"]}
        if object_id not in visible:
            raise KeyError("Object not visible")
        with self.connect() as c:
            versions = c.execute(
                """SELECT state_version,created_at FROM semantic_runs.object_local_state_effects
                WHERE tenant_id=%s AND object_id=%s AND access_scope_digest=%s ORDER BY state_version""",
                (str(self.principal.tenant_id), object_id, self.base.access_scope_digest),
            ).fetchall()
        history, previous = [], {}
        for version, recorded in versions:
            state = self.store.load_version(self.principal.tenant_id, self.principal, ObjectId(object_id), version)
            if state is None:
                continue
            sources = {key:value for key,value in latest["sources"].items()
                       if datetime.fromisoformat(value["recorded_at"]) <= recorded}
            entries = [projected for e in state.active_entries if (projected := self._entry(e, sources, visible))]
            current = {e["id"]:e for e in entries}
            changes = []
            for key,entry in current.items():
                prior = previous.get(key)
                if prior is None or prior["version_id"] != entry["version_id"]:
                    changes.append(dict(kind="added" if prior is None else "revised", before=prior, after=entry))
            changes.extend(dict(kind="closed", before=entry, after=None) for key,entry in previous.items() if key not in current)
            if changes:
                history.append(dict(version=version, recorded_at=recorded.isoformat(), changes=changes))
            previous = current
        return dict(object_id=object_id, history=history)
