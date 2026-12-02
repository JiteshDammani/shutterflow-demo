"""Postgres (Supabase) data layer for ShutterFlow.

Every collection is a real table with typed columns inside the dedicated `shutterflow`
schema (so other tables in the database are never touched). Nested lists such as
quotation items, checklists and delivery links are JSONB columns.

The `Collection` class offers the small query surface the API uses (find / find_one /
insert / update with $set, $push, $pull, $inc / delete / count) so route code stays
readable. Updates run read-modify-write inside a transaction with a row lock.
"""
import json
import os
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

import asyncpg

SCHEMA = "shutterflow"
T, N, I, B, J, TS = "text", "numeric(14,2)", "integer", "boolean", "jsonb", "timestamptz"

TABLES: Dict[str, Dict[str, Any]] = {
    "users": {"pk": "user_id", "cols": {"user_id": T, "email": T, "name": T, "picture": T, "role": T, "created_at": T}},
    "user_sessions": {"pk": "session_token", "cols": {"session_token": T, "user_id": T, "created_at": TS, "expires_at": TS}},
    "settings": {"pk": "key", "cols": {"key": T, "data": J}},
    "counters": {"pk": "key", "cols": {"key": T, "seq": I}},
    "clients": {"pk": "id", "cols": {"id": T, "name": T, "phone": T, "alt_phone": T, "email": T, "event_type": T, "event_date": T,
                                     "start_time": T, "end_time": T, "venue": T, "requirements": T, "notes": T, "status": T,
                                     "phone_key": T, "archived": B, "created_at": T, "created_by": T}},
    "client_events": {"pk": "id", "cols": {"id": T, "client_id": T, "booking_id": T, "event_type": T, "sub_event": T, "event_date": T,
                                          "start_time": T, "end_time": T, "venue": T, "notes": T, "photographers_needed": I,
                                          "roles": J, "created_at": T}},
    "team_members": {"pk": "id", "cols": {"id": T, "name": T, "phone": T, "roles": J, "default_rates": J, "notes": T, "active": B, "created_at": T}},
    "quotations": {"pk": "id", "cols": {"id": T, "number": T, "revision": I, "revisions": J, "client_id": T, "client_name": T, "client_phone": T,
                                        "event_type": T, "event_date": T, "start_time": T, "end_time": T, "venue": T, "details": T,
                                        "items": J, "subtotal": N, "discount": N, "discount_type": T, "discount_value": N, "tax_percent": N,
                                        "tax": N, "total": N, "advance_amount": N, "notes": T, "terms": T, "status": T, "valid_until": T,
                                        "booking_id": T, "duplicated_from": T, "sent_at": T, "created_at": T, "updated_at": T}},
    "bookings": {"pk": "id", "cols": {"id": T, "client_id": T, "client_name": T, "client_phone": T, "quotation_id": T, "quote_number": T,
                                      "event_type": T, "event_date": T, "end_date": T, "start_time": T, "end_time": T, "venue": T, "notes": T, "items": J,
                                      "total_amount": N, "status": T, "checklist": J, "prep_notes": T, "created_at": T, "updated_at": T}},
    "assignments": {"pk": "id", "cols": {"id": T, "booking_id": T, "member_id": T, "member_name": T, "member_phone": T, "role": T, "rate": N,
                                         "reporting_time": T, "instructions": T, "notes": T, "event_date": T, "event_id": T, "created_at": T}},
    "client_payments": {"pk": "id", "cols": {"id": T, "booking_id": T, "client_id": T, "amount": N, "date": T, "mode": T, "reference": T,
                                             "notes": T, "voided": B, "void_reason": T, "voided_at": T, "created_at": T, "created_by": T}},
    "team_payments": {"pk": "id", "cols": {"id": T, "assignment_id": T, "member_id": T, "member_name": T, "booking_id": T, "amount": N, "date": T,
                                           "mode": T, "reference": T, "notes": T, "voided": B, "void_reason": T, "voided_at": T, "created_at": T}},
    "expenses": {"pk": "id", "cols": {"id": T, "booking_id": T, "category": T, "amount": N, "date": T, "notes": T, "created_at": T}},
    "deliverables": {"pk": "id", "cols": {"id": T, "booking_id": T, "type": T, "stage": T, "due_date": T, "delivered_date": T, "notes": T,
                                          "links": J, "link_history": J, "stage_history": J, "created_at": T}},
    "activities": {"pk": "id", "cols": {"id": T, "action": T, "details": T, "at": T, "by": T, "entity_type": T, "client_id": T,
                                        "booking_id": T, "quotation_id": T}},
}
FKS = [  # relationships (no cascade: financial history is never silently removed)
    ("quotations", "client_id", "clients"), ("bookings", "client_id", "clients"), ("assignments", "booking_id", "bookings"),
    ("assignments", "member_id", "team_members"), ("client_payments", "booking_id", "bookings"), ("team_payments", "assignment_id", "assignments"),
    ("expenses", "booking_id", "bookings"), ("deliverables", "booking_id", "bookings"),
    ("client_events", "client_id", "clients"), ("client_events", "booking_id", "bookings"), ("assignments", "event_id", "client_events"),
]
INDEXES = [("users", "email", True), ("user_sessions", "user_id", False), ("clients", "phone_key", False), ("quotations", "client_id", False),
           ("bookings", "event_date", False), ("bookings", "client_id", False), ("assignments", "booking_id", False),
           ("assignments", "member_id", False), ("assignments", "event_date", False), ("client_payments", "booking_id", False),
           ("team_payments", "assignment_id", False), ("team_payments", "booking_id", False), ("expenses", "booking_id", False),
           ("deliverables", "booking_id", False), ("activities", "booking_id", False), ("activities", "client_id", False),
           ("client_events", "client_id", False), ("client_events", "booking_id", False), ("client_events", "event_date", False),
           ("assignments", "event_id", False)]


class ReturnDocument:
    BEFORE = False
    AFTER = True


def q(col: str) -> str:
    return '"' + col.replace('"', "") + '"'


_pool: Optional[asyncpg.Pool] = None


async def _init_conn(conn):
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def connect():
    global _pool
    _pool = await asyncpg.create_pool(dsn=os.environ["DATABASE_URL"], min_size=6, max_size=10, statement_cache_size=0,
                                      ssl=os.environ.get("DATABASE_SSL", "require"), init=_init_conn)
    stmts = [f"create schema if not exists {SCHEMA}"]
    for name, t in TABLES.items():
        cols = ", ".join(f"{q(k)} {v}" + (" primary key" if k == t["pk"] else "") for k, v in t["cols"].items())
        stmts.append(f"create table if not exists {SCHEMA}.{q(name)} ({cols})")
        stmts += [f"alter table {SCHEMA}.{q(name)} add column if not exists {q(k)} {v}" for k, v in t["cols"].items()]
    stmts += [f"create {'unique ' if u else ''}index if not exists {tb}_{col}_idx on {SCHEMA}.{q(tb)} ({q(col)})" for tb, col, u in INDEXES]
    for tb, col, ref in FKS:
        name = f"{tb}_{col}_fk"
        stmts.append(f"do $$ begin if not exists (select 1 from pg_constraint where conname='{name}') then "
                     f"alter table {SCHEMA}.{q(tb)} add constraint {name} foreign key ({q(col)}) references {SCHEMA}.{q(ref)}(id); end if; end $$")
    async with _pool.acquire() as c:  # one round trip: the whole migration script
        await c.execute(";\n".join(stmts))


async def close():
    if _pool:
        await _pool.close()


def _row(r) -> dict:
    return {k: (float(v) if isinstance(v, Decimal) else v) for k, v in dict(r).items()}


def _project(doc: dict, proj: Optional[dict]) -> dict:
    if not proj:
        return doc
    inc = [k for k, v in proj.items() if v and k != "_id"]
    if inc:
        return {k: doc.get(k) for k in inc}
    return {k: v for k, v in doc.items() if proj.get(k, 1)}


class Cursor:
    def __init__(self, coll: "Collection", filt: dict, proj: Optional[dict]):
        self.coll, self.filt, self.proj, self.order = coll, filt, proj, []

    def sort(self, key, direction: int = 1):
        self.order = key if isinstance(key, list) else [(key, direction)]
        return self

    async def to_list(self, n: int) -> List[dict]:
        return await self.coll._select(self.filt, self.proj, self.order, n)


class Collection:
    def __init__(self, name: str):
        self.name, self.t = name, TABLES[name]
        self.cols = self.t["cols"]
        self.table = f"{SCHEMA}.{q(name)}"

    # ---------------- filter translation
    def _where(self, filt: dict, args: list) -> str:
        parts = []
        for k, v in filt.items():
            if k == "$or":
                parts.append("(" + " or ".join(f"({self._where(x, args)})" for x in v) + ")")
                continue
            if "." in k:  # nested array match, evaluated in python
                continue
            if k not in self.cols:
                raise ValueError(f"{self.name}: unknown column {k}")
            col, typ = q(k), self.cols[k]
            ops = v if isinstance(v, dict) and any(str(x).startswith("$") for x in v) else {"$eq": v}
            for op, val in ops.items():
                if op == "$options":
                    continue
                if op == "$eq":
                    if val is None:
                        parts.append(f"{col} is null")
                    else:
                        args.append(val); parts.append(f"{col} = ${len(args)}")
                elif op == "$ne":
                    args.append(val); parts.append(f"{col} is distinct from ${len(args)}")
                elif op in ("$in", "$nin"):
                    args.append(list(val))
                    expr = f"{col} = any(${len(args)}::{typ.split('(')[0]}[])"
                    parts.append(expr if op == "$in" else f"({col} is null or not {expr})")
                elif op in ("$gte", "$lte", "$gt", "$lt"):
                    args.append(val); parts.append(f"{col} {dict(gte='>=', lte='<=', gt='>', lt='<')[op[1:]]} ${len(args)}")
                elif op == "$regex":
                    args.append(val); parts.append(f"{col} {'~*' if 'i' in ops.get('$options', '') else '~'} ${len(args)}")
                else:
                    raise ValueError(f"unsupported operator {op}")
        return " and ".join(parts) or "true"

    @staticmethod
    def _nested_ok(doc: dict, filt: dict) -> bool:
        for k, v in filt.items():
            if "." in k:
                arr, field = k.split(".", 1)
                if not any(isinstance(x, dict) and x.get(field) == v for x in doc.get(arr) or []):
                    return False
        return True

    async def _select(self, filt, proj, order, limit, conn=None, lock=False) -> List[dict]:
        args: list = []
        sql = f"select * from {self.table} where {self._where(filt, args)}"
        if order:
            sql += " order by " + ", ".join(f"{q(k)} {'asc' if d == 1 else 'desc'}" for k, d in order)
        if limit and not any("." in k for k in filt):
            sql += f" limit {int(limit)}"
        if lock:
            sql += " for update"
        rows = await (conn or _pool).fetch(sql, *args)
        docs = [d for d in (_row(r) for r in rows) if self._nested_ok(d, filt)]
        return [_project(d, proj) for d in docs]

    # ---------------- reads
    def find(self, filt: Optional[dict] = None, proj: Optional[dict] = None) -> Cursor:
        return Cursor(self, filt or {}, proj)

    async def find_one(self, filt: dict, proj: Optional[dict] = None):
        r = await self._select(filt, proj, [], 1)
        return r[0] if r else None

    async def count_documents(self, filt: dict) -> int:
        args: list = []
        return await _pool.fetchval(f"select count(*) from {self.table} where {self._where(filt, args)}", *args)

    # ---------------- writes
    def _clean(self, doc: dict) -> dict:
        extra = [k for k in doc if k not in self.cols and k != "_id"]
        if extra:
            raise ValueError(f"{self.name}: unknown fields {extra}")
        out = {}
        for k, v in doc.items():
            if k not in self.cols:
                continue
            typ = self.cols[k]
            if v is not None and typ == N:
                v = Decimal(str(v))
            elif v is not None and typ == I:
                v = int(v)
            out[k] = v
        return out

    async def insert_one(self, doc: dict, conn=None):
        d = self._clean(doc)
        keys = list(d)
        sql = f"insert into {self.table} ({', '.join(q(k) for k in keys)}) values ({', '.join(f'${i + 1}' for i in range(len(keys)))})"
        await (conn or _pool).execute(sql, *[d[k] for k in keys])

    @staticmethod
    def _apply(doc: dict, ops: dict, filt: dict) -> dict:
        d = dict(doc)
        for k, v in ops.get("$set", {}).items():
            if k.endswith(".$"):  # positional update of the array element matched by filter
                arr = k[:-2]
                key, val = next((fk.split(".", 1)[1], fv) for fk, fv in filt.items() if fk.startswith(arr + "."))
                d[arr] = [v if isinstance(x, dict) and x.get(key) == val else x for x in d.get(arr) or []]
            else:
                d[k] = v
        for k, v in ops.get("$inc", {}).items():
            d[k] = (d.get(k) or 0) + v
        for k, v in ops.get("$push", {}).items():
            d[k] = list(d.get(k) or []) + [v]
        for k, cond in ops.get("$pull", {}).items():
            d[k] = [x for x in d.get(k) or [] if not all(isinstance(x, dict) and x.get(ck) == cv for ck, cv in cond.items())]
        return d

    async def _update(self, filt, ops, many=False, upsert=False):
        """Returns (matched_count, before_docs, after_docs)."""
        async with _pool.acquire() as conn, conn.transaction():
            docs = await self._select(filt, None, [], 0 if many else 1, conn=conn, lock=True)
            docs = docs if many else docs[:1]
            befores, afters = [], []
            for doc in docs:
                new = self._clean(self._apply(doc, ops, filt))
                changed = [k for k in new if new[k] != (Decimal(str(doc[k])) if self.cols[k] == N and doc.get(k) is not None else doc.get(k))]
                if changed:
                    pk = self.t["pk"]
                    sets = ", ".join(f"{q(k)} = ${i + 2}" for i, k in enumerate(changed))
                    await conn.execute(f"update {self.table} set {sets} where {q(pk)} = $1", doc[pk], *[new[k] for k in changed])
                befores.append(doc); afters.append(new)
            if not docs and upsert:
                base = {k: v for k, v in filt.items() if not isinstance(v, dict) and "." not in k and not k.startswith("$")}
                new = self._apply(base, ops, {})
                try:
                    await self.insert_one(new, conn=conn)
                except asyncpg.UniqueViolationError:
                    raise
                afters.append(new)
            return len(docs), befores, afters

    def _simple(self, filt: dict, ops: dict) -> bool:
        return set(ops) <= {"$set", "$inc"} and not any("." in k for k in list(filt) + list(ops.get("$set", {})))

    async def _fast_update(self, filt: dict, ops: dict, many: bool) -> int:
        """Single-statement UPDATE (one network round trip) for plain $set / $inc."""
        args: list = []
        sets = []
        for k, v in self._clean(ops.get("$set", {})).items():
            args.append(v); sets.append(f"{q(k)} = ${len(args)}")
        for k, v in ops.get("$inc", {}).items():
            args.append(v); sets.append(f"{q(k)} = coalesce({q(k)}, 0) + ${len(args)}")
        where = self._where(filt, args)
        if not many:
            pk = q(self.t["pk"])
            where = f"{pk} = (select {pk} from {self.table} where {where} limit 1)"
        r = await _pool.execute(f"update {self.table} set {', '.join(sets)} where {where}", *args)
        return int(r.split()[-1])

    async def update_one(self, filt: dict, ops: dict, upsert: bool = False):
        if self._simple(filt, ops) and not upsert:
            n = await self._fast_update(filt, ops, False)
            return type("R", (), {"matched_count": n, "modified_count": n})()
        n, _, _ = await self._update(filt, ops, upsert=upsert)
        return type("R", (), {"matched_count": n, "modified_count": n})()

    async def update_many(self, filt: dict, ops: dict):
        if self._simple(filt, ops):
            n = await self._fast_update(filt, ops, True)
            return type("R", (), {"matched_count": n, "modified_count": n})()
        n, _, _ = await self._update(filt, ops, many=True)
        return type("R", (), {"matched_count": n, "modified_count": n})()

    async def find_one_and_update(self, filt: dict, ops: dict, upsert: bool = False, return_document: bool = ReturnDocument.BEFORE):
        for attempt in range(2):  # retry once if two first-time upserts collide
            try:
                _, before, after = await self._update(filt, ops, upsert=upsert)
                break
            except asyncpg.UniqueViolationError:
                if attempt:
                    raise
        if return_document:
            return after[0] if after else None
        return before[0] if before else None

    async def delete_one(self, filt: dict):
        args: list = []
        pk = q(self.t["pk"])
        r = await _pool.execute(f"delete from {self.table} where {pk} = (select {pk} from {self.table} where {self._where(filt, args)} limit 1)", *args)
        return type("R", (), {"deleted_count": int(r.split()[-1])})()

    async def delete_many(self, filt: dict):
        args: list = []
        r = await _pool.execute(f"delete from {self.table} where {self._where(filt, args)}", *args)
        return type("R", (), {"deleted_count": int(r.split()[-1])})()


class Database:
    def __init__(self):
        for name in TABLES:
            setattr(self, name, Collection(name))

    def __getitem__(self, name: str) -> Collection:
        return getattr(self, name)


db = Database()
