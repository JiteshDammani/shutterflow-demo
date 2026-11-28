"""Async document layer on Postgres (Supabase).

ShutterFlow was written against MongoDB/motor. This module keeps the same
call style (`await db.clients.find_one({...}, {"_id": 0})`, `$set`, `$push`,
`$in`, ...) but stores every collection as a Postgres table:

    <prefix><collection> (seq bigint identity primary key, doc jsonb not null)

so the whole backend runs on Supabase by changing only the connection.
Datetimes are stored as {"__dt__": iso} and come back as aware datetimes.
"""
import asyncio
import json
import logging
import os
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import asyncpg

logger = logging.getLogger("shutterflow.pgdb")

ASCENDING = 1
DESCENDING = -1

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_FIELD = re.compile(r"^[A-Za-z0-9_]+$")


class ReturnDocument:
    BEFORE = False
    AFTER = True


class DuplicateKeyError(Exception):
    pass


class IndexModel:
    def __init__(self, keys, name: Optional[str] = None, unique: bool = False, expireAfterSeconds: Optional[int] = None):
        self.keys = list(keys)
        self.document = {"key": dict(self.keys), "unique": unique,
                         "name": name or "_".join(f"{k}_{d}" for k, d in self.keys)}
        if expireAfterSeconds is not None:
            self.document["expireAfterSeconds"] = expireAfterSeconds


class UpdateResult:
    def __init__(self, matched_count=0, modified_count=0, upserted_id=None):
        self.matched_count = matched_count
        self.modified_count = modified_count
        self.upserted_id = upserted_id


class InsertOneResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class DeleteResult:
    def __init__(self, deleted_count=0):
        self.deleted_count = deleted_count


# ---------------------------------------------------------------- json helpers
def _default(o):
    if isinstance(o, datetime):
        if o.tzinfo is None:
            o = o.replace(tzinfo=timezone.utc)
        return {"__dt__": o.astimezone(timezone.utc).isoformat()}
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(f"Cannot store {type(o).__name__} in the database")


def _dumps(v: Any) -> str:
    return json.dumps(v, default=_default)


def _hook(d: dict):
    if len(d) == 1 and "__dt__" in d:
        return datetime.fromisoformat(d["__dt__"])
    return d


def _loads(s: str) -> Any:
    return json.loads(s, object_hook=_hook)


def _clean(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "_id"}


def _project(doc: dict, proj: Optional[dict]) -> dict:
    if not proj:
        return doc
    incl = [k for k, v in proj.items() if v and k != "_id"]
    if incl:
        return {k: doc[k] for k in incl if k in doc}
    for k, v in proj.items():
        if not v:
            doc.pop(k, None)
    return doc


# ---------------------------------------------------------------- query builder
def _paths(field: str):
    parts = field.split(".")
    if not all(_FIELD.match(p) for p in parts):
        raise ValueError(f"Bad field name: {field!r}")
    if len(parts) == 1:
        return f"(doc->'{parts[0]}')", f"(doc->>'{parts[0]}')"
    arr = "{" + ",".join(parts) + "}"
    return f"(doc #> '{arr}')", f"(doc #>> '{arr}')"


class _Query:
    def __init__(self):
        self.params: List[Any] = []

    def _p(self, v) -> str:
        self.params.append(v)
        return f"${len(self.params)}"

    def _jp(self, v) -> str:
        return self._p(_dumps(v)) + "::jsonb"

    def where(self, flt: Optional[dict]) -> str:
        parts = []
        for k, v in (flt or {}).items():
            if k == "$or":
                parts.append("(" + (" OR ".join(self.where(x) for x in v) or "FALSE") + ")")
            elif k == "$and":
                parts.append("(" + (" AND ".join(self.where(x) for x in v) or "TRUE") + ")")
            elif k.startswith("$"):
                raise NotImplementedError(f"Unsupported top-level operator {k}")
            else:
                parts.append(self._field(k, v))
        return " AND ".join(parts) if parts else "TRUE"

    def _eq(self, j: str, v) -> str:
        if v is None:
            return f"({j} IS NULL OR {j} = 'null'::jsonb)"
        return f"COALESCE({j} = {self._jp(v)}, FALSE)"

    def _in(self, j: str, vals) -> str:
        vals = list(vals)
        clauses = []
        nn = [x for x in vals if x is not None]
        if nn:
            clauses.append(f"COALESCE({j} IN ({', '.join(self._jp(x) for x in nn)}), FALSE)")
        if len(nn) != len(vals):
            clauses.append(f"({j} IS NULL OR {j} = 'null'::jsonb)")
        return "(" + (" OR ".join(clauses) or "FALSE") + ")"

    def _field(self, field: str, cond) -> str:
        j, t = _paths(field)
        if isinstance(cond, dict) and cond and all(k.startswith("$") for k in cond):
            out = []
            for op, a in cond.items():
                if op == "$options":
                    continue
                if op == "$eq":
                    out.append(self._eq(j, a))
                elif op == "$ne":
                    if a is None:
                        out.append("NOT " + self._eq(j, None))
                    else:
                        out.append(f"COALESCE({j} <> {self._jp(a)}, TRUE)")
                elif op == "$in":
                    out.append(self._in(j, a))
                elif op == "$nin":
                    out.append("NOT " + self._in(j, a))
                elif op in ("$gt", "$gte", "$lt", "$lte"):
                    sym = {"$gt": ">", "$gte": ">=", "$lt": "<", "$lte": "<="}[op]
                    if isinstance(a, bool) or not isinstance(a, (str, int, float)):
                        raise NotImplementedError(f"{op} with {type(a).__name__}")
                    if isinstance(a, str):
                        out.append(f"(CASE WHEN jsonb_typeof({j}) = 'string' THEN {t} COLLATE \"C\" {sym} {self._p(a)}::text ELSE FALSE END)")
                    else:
                        out.append(f"(CASE WHEN jsonb_typeof({j}) = 'number' THEN {t}::numeric {sym} {self._p(str(a))}::text::numeric ELSE FALSE END)")
                elif op == "$regex":
                    flags = cond.get("$options", "")
                    sym = "~*" if "i" in flags else "~"
                    out.append(f"(CASE WHEN jsonb_typeof({j}) = 'string' THEN {t} {sym} {self._p(a)}::text ELSE FALSE END)")
                elif op == "$exists":
                    out.append(f"({j} IS NOT NULL)" if a else f"({j} IS NULL)")
                else:
                    raise NotImplementedError(f"Unsupported operator {op}")
            return "(" + " AND ".join(out) + ")"
        if "." in field and field.count(".") == 1:
            # "links.id": Mongo matches when any element of the array `links` has id == cond
            a, b = field.split(".")
            arr = f"(doc->'{a}')"
            return (f"(CASE WHEN jsonb_typeof({arr}) = 'array' THEN EXISTS (SELECT 1 FROM jsonb_array_elements({arr}) e "
                    f"WHERE e->'{b}' = {self._jp(cond)}) ELSE {self._eq(j, cond)} END)")
        return self._eq(j, cond)


def _order(sort) -> str:
    if not sort:
        return "ORDER BY seq"
    items = [(sort, ASCENDING)] if isinstance(sort, str) else list(sort)
    parts = []
    for f, d in items:
        _, t = _paths(f)
        parts.append(f"{t} COLLATE \"C\" " + ("DESC NULLS LAST" if d == DESCENDING else "ASC NULLS FIRST"))
    return "ORDER BY " + ", ".join(parts) + ", seq"


# ---------------------------------------------------------------- update ops
def _walk(doc: dict, key: str, create: bool):
    parts = key.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            if not create:
                return None, parts[-1]
            cur[p] = {}
        cur = cur[p]
    return cur, parts[-1]


def _match_sub(item, cond) -> bool:
    if isinstance(cond, dict) and isinstance(item, dict):
        return all(item.get(k) == v for k, v in cond.items())
    return item == cond


def _positions(doc: dict, flt: Optional[dict]) -> Dict[str, int]:
    """Index of the first array element matched by an "array.field": value filter (for the `$` operator)."""
    pos: Dict[str, int] = {}
    for k, v in (flt or {}).items():
        if k.count(".") == 1 and not k.startswith("$"):
            a, b = k.split(".")
            if isinstance(doc.get(a), list):
                for i, x in enumerate(doc[a]):
                    if isinstance(x, dict) and x.get(b) == v:
                        pos[a] = i
                        break
    return pos


def _set_path(doc: dict, key: str, value, pos: Dict[str, int]):
    parts = key.split(".")
    if "$" in parts:
        i = parts.index("$")
        arr_parts, rest = parts[:i], parts[i + 1:]
        cur, last = _walk(doc, ".".join(arr_parts), False)
        idx = pos.get(arr_parts[-1]) if cur is not None else None
        if idx is None:
            raise ValueError(f"Positional operator in {key!r} did not match an array element")
        if not rest:
            cur[last][idx] = value
        else:
            tgt = cur[last][idx]
            for p in rest[:-1]:
                tgt = tgt.setdefault(p, {})
            tgt[rest[-1]] = value
        return
    cur, last = _walk(doc, key, True)
    cur[last] = value


def _apply(doc: dict, upd: dict, inserting: bool = False, pos: Optional[Dict[str, int]] = None) -> dict:
    pos = pos or {}
    if not upd or not all(k.startswith("$") for k in upd):
        raise NotImplementedError("Replacement-style updates are not supported; use update operators")
    for op, spec in upd.items():
        if op == "$set":
            for k, v in spec.items():
                _set_path(doc, k, v, pos)
        elif op == "$setOnInsert":
            if inserting:
                for k, v in spec.items():
                    cur, last = _walk(doc, k, True)
                    cur[last] = v
        elif op == "$unset":
            for k in spec:
                cur, last = _walk(doc, k, False)
                if cur is not None:
                    cur.pop(last, None)
        elif op == "$inc":
            for k, v in spec.items():
                cur, last = _walk(doc, k, True)
                cur[last] = (cur.get(last) or 0) + v
        elif op in ("$push", "$addToSet"):
            for k, v in spec.items():
                cur, last = _walk(doc, k, True)
                arr = cur.get(last)
                if not isinstance(arr, list):
                    arr = cur[last] = []
                vals = v["$each"] if isinstance(v, dict) and "$each" in v else [v]
                for x in vals:
                    if op == "$push" or x not in arr:
                        arr.append(x)
        elif op == "$pull":
            for k, cond in spec.items():
                cur, last = _walk(doc, k, False)
                if cur is not None and isinstance(cur.get(last), list):
                    cur[last] = [x for x in cur[last] if not _match_sub(x, cond)]
        else:
            raise NotImplementedError(f"Unsupported update operator {op}")
    return doc


def _upsert_seed(flt: dict) -> dict:
    seed: Dict[str, Any] = {}
    for k, v in (flt or {}).items():
        if k.startswith("$"):
            continue
        if isinstance(v, dict) and v and all(x.startswith("$") for x in v):
            if "$eq" in v:
                seed[k] = v["$eq"]
            continue
        cur, last = _walk(seed, k, True)
        cur[last] = v
    return seed


# ---------------------------------------------------------------- collection
class Cursor:
    def __init__(self, coll: "Collection", flt, proj):
        self._c, self._f, self._p = coll, flt, proj
        self._sort = None
        self._limit: Optional[int] = None

    def sort(self, key_or_list, direction=ASCENDING):
        self._sort = [(key_or_list, direction)] if isinstance(key_or_list, str) else list(key_or_list)
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    async def to_list(self, length: Optional[int] = None):
        n = self._limit if self._limit is not None else length
        return await self._c._select(self._f, self._p, self._sort, n)


class Collection:
    def __init__(self, database: "PgDatabase", name: str):
        if not _IDENT.match(name):
            raise ValueError(f"Bad collection name: {name!r}")
        self._db = database
        self.name = name
        self.table = f'"{database.prefix}{name}"'

    # reads
    async def _select(self, flt, proj, sort, limit):
        q = _Query()
        sql = f"SELECT doc FROM {self.table} WHERE {q.where(flt)} {_order(sort)}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        rows = await self._db.fetch(sql, *q.params)
        return [_project(_loads(r["doc"]), proj) for r in rows]

    def find(self, flt: Optional[dict] = None, projection: Optional[dict] = None) -> Cursor:
        return Cursor(self, flt, projection)

    async def find_one(self, flt: Optional[dict] = None, projection: Optional[dict] = None, sort=None):
        rows = await self._select(flt, projection, sort, 1)
        return rows[0] if rows else None

    async def count_documents(self, flt: Optional[dict] = None) -> int:
        q = _Query()
        rows = await self._db.fetch(f"SELECT count(*) AS n FROM {self.table} WHERE {q.where(flt)}", *q.params)
        return int(rows[0]["n"])

    # writes
    async def insert_one(self, doc: dict) -> InsertOneResult:
        try:
            row = await self._db.fetchrow(f"INSERT INTO {self.table} (doc) VALUES ($1::jsonb) RETURNING seq", _dumps(_clean(doc)))
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateKeyError(str(exc)) from exc
        return InsertOneResult(row["seq"])

    async def _modify(self, flt, update, upsert=False, many=False, want_doc=None):
        """Read-modify-write under row locks. want_doc: None | 'before' | 'after'."""
        pool = await self._db._ready()
        async with pool.acquire() as c:
            async with c.transaction():
                if upsert:
                    await c.execute("SELECT pg_advisory_xact_lock(hashtext($1))", self.table)
                q = _Query()
                sql = f"SELECT seq, doc FROM {self.table} WHERE {q.where(flt)} ORDER BY seq"
                if not many:
                    sql += " LIMIT 1"
                rows = await c.fetch(sql + " FOR UPDATE", *q.params)
                matched = modified = 0
                returned = None
                for r in rows:
                    matched += 1
                    old = _loads(r["doc"])
                    new = _apply(_loads(r["doc"]), update, pos=_positions(old, flt))
                    if new != old:
                        modified += 1
                        await c.execute(f"UPDATE {self.table} SET doc = $1::jsonb WHERE seq = $2", _dumps(new), r["seq"])
                    if returned is None:
                        returned = old if want_doc == "before" else new
                if not rows and upsert:
                    new = _apply(_upsert_seed(flt), update, inserting=True)
                    row = await c.fetchrow(f"INSERT INTO {self.table} (doc) VALUES ($1::jsonb) RETURNING seq", _dumps(_clean(new)))
                    return UpdateResult(0, 0, row["seq"]), (new if want_doc == "after" else None)
                return UpdateResult(matched, modified), returned

    async def update_one(self, flt, update, upsert: bool = False) -> UpdateResult:
        return (await self._modify(flt, update, upsert=upsert))[0]

    async def update_many(self, flt, update, upsert: bool = False) -> UpdateResult:
        return (await self._modify(flt, update, upsert=upsert, many=True))[0]

    async def find_one_and_update(self, flt, update, upsert: bool = False, return_document=ReturnDocument.BEFORE, projection=None):
        _, doc = await self._modify(flt, update, upsert=upsert, want_doc="after" if return_document else "before")
        return _project(doc, projection) if doc is not None else None

    async def delete_one(self, flt) -> DeleteResult:
        q = _Query()
        res = await self._db.execute(
            f"DELETE FROM {self.table} WHERE seq = (SELECT seq FROM {self.table} WHERE {q.where(flt)} ORDER BY seq LIMIT 1)", *q.params)
        return DeleteResult(int(res.split()[-1]))

    async def delete_many(self, flt) -> DeleteResult:
        q = _Query()
        res = await self._db.execute(f"DELETE FROM {self.table} WHERE {q.where(flt)}", *q.params)
        return DeleteResult(int(res.split()[-1]))

    # schema
    async def ensure_table(self):
        await self._db.execute(
            f"CREATE TABLE IF NOT EXISTS {self.table} (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL)")
        # Supabase exposes public tables through its REST API. RLS with no policies
        # blocks that path; this backend connects directly as the postgres role.
        await self._db.execute(f"ALTER TABLE {self.table} ENABLE ROW LEVEL SECURITY")

    def index_sql(self, m: IndexModel) -> Optional[str]:
        if "expireAfterSeconds" in m.document:
            return None  # TTL is handled by purge jobs, Postgres has no TTL index
        cols = ", ".join(_paths(f)[1] for f, _ in m.keys)
        uniq = "UNIQUE " if m.document["unique"] else ""
        name = f'"ix_{self._db.prefix}{self.name}_{m.document["name"]}"'
        return f"CREATE {uniq}INDEX IF NOT EXISTS {name} ON {self.table} ({cols})"

    async def create_indexes(self, models: List[IndexModel]):
        for m in models:
            sql = self.index_sql(m)
            if sql:
                await self._db.execute(sql)


# ---------------------------------------------------------------- database
class PgDatabase:
    """`db.users`, `db["users"]` -> Collection. Call `await db.connect()` once at startup."""

    def __init__(self, dsn: str, prefix: str = "", min_size: int = 1, max_size: int = 10):
        self._dsn, self.prefix = dsn, prefix
        self._min, self._max = min_size, max_size
        self.pool: Optional[asyncpg.Pool] = None
        self._lock = asyncio.Lock()
        self._cols: Dict[str, Collection] = {}

    async def connect(self):
        async with self._lock:
            if self.pool is None:
                # statement_cache_size=0 keeps this compatible with Supabase's
                # transaction-mode pooler (port 6543), which has no prepared statements.
                self.pool = await asyncpg.create_pool(self._dsn, min_size=self._min, max_size=self._max,
                                                      statement_cache_size=0, command_timeout=60)
        return self.pool

    async def close(self):
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    def __getitem__(self, name: str) -> Collection:
        if name not in self._cols:
            self._cols[name] = Collection(self, name)
        return self._cols[name]

    def __getattr__(self, name: str) -> Collection:
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]

    async def _ready(self) -> asyncpg.Pool:
        return self.pool or await self.connect()

    async def fetch(self, sql, *args):
        pool = await self._ready()
        async with pool.acquire() as c:
            return await c.fetch(sql, *args)

    async def fetchrow(self, sql, *args):
        pool = await self._ready()
        async with pool.acquire() as c:
            return await c.fetchrow(sql, *args)

    async def execute(self, sql, *args):
        pool = await self._ready()
        async with pool.acquire() as c:
            return await c.execute(sql, *args)


def dsn_from_env() -> str:
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL")
    if not dsn:
        raise RuntimeError("Set DATABASE_URL to your Supabase Postgres connection string")
    return dsn
