"""ShutterFlow API — photography business management backend.

All business configuration lives in the single `settings` document (editable
from the app). Monetary values are stored as floats rounded to 2 decimals.
Dates are stored as "YYYY-MM-DD" strings, times as "HH:MM" (studio local time).
"""
import asyncio
import logging
import os
import re
import uuid
from contextlib import suppress
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.cors import CORSMiddleware

from pgdb import ASCENDING, IndexModel, PgDatabase, ReturnDocument, dsn_from_env

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

# Supabase Postgres. DATABASE_URL = the connection string from Supabase > Connect.
db = PgDatabase(dsn_from_env(), prefix=os.environ.get("DB_TABLE_PREFIX", ""))
EMERGENT_SESSION_URL = "https://api.emergent.sh/auth/v1/env/oauth/session-data"
logger = logging.getLogger("shutterflow")

INDEXES: Dict[str, List[IndexModel]] = {
    "settings": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "counters": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "users": [IndexModel([("email", ASCENDING)], name="email", unique=True),
              IndexModel([("user_id", ASCENDING)], name="user_id", unique=True)],
    "user_sessions": [IndexModel([("session_token", ASCENDING)], name="token", unique=True),
                      IndexModel([("user_id", ASCENDING)], name="uid"),
                      IndexModel([("expires_at", ASCENDING)], name="ttl", expireAfterSeconds=0)],
    "clients": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("phone_key", ASCENDING)], name="phone")],
    "quotations": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("client_id", ASCENDING)], name="cid")],
    "bookings": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("event_date", ASCENDING)], name="date"),
                 IndexModel([("client_id", ASCENDING)], name="cid")],
    "assignments": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("booking_id", ASCENDING)], name="bid"),
                    IndexModel([("member_id", ASCENDING)], name="mid")],
    "team_members": [IndexModel([("id", ASCENDING)], name="id", unique=True)],
    "client_payments": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("booking_id", ASCENDING)], name="bid")],
    "team_payments": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("assignment_id", ASCENDING)], name="aid")],
    "expenses": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("booking_id", ASCENDING)], name="bid")],
    "deliverables": [IndexModel([("id", ASCENDING)], name="id", unique=True), IndexModel([("booking_id", ASCENDING)], name="bid")],
    "activities": [IndexModel([("booking_id", ASCENDING)], name="bid"), IndexModel([("client_id", ASCENDING)], name="cid")],
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "studio_name": "ShutterFlow Studio", "tagline": "Photography & Cinematography", "logo": "",
    "phone": "", "whatsapp": "", "email": "", "address": "", "website": "", "gst_or_tax_id": "",
    "default_country_code": "91", "currency_code": "INR", "currency_symbol": "₹", "number_locale": "en-IN", "timezone": "Asia/Kolkata",
    "daily_capacity": 3,
    "capacity_statuses": ["Confirmed"],
    "booking_statuses": ["Tentative", "Confirmed", "Completed", "Cancelled"],
    "default_booking_status": "Confirmed",
    "inactive_booking_statuses": ["Cancelled"],
    "lead_statuses": ["New Inquiry", "Contacted", "Quoted", "Booked", "Lost"],
    "event_types": ["Wedding", "Pre-Wedding", "Engagement", "Birthday", "Corporate", "Maternity", "Baby Shoot"],
    "services": [
        {"name": "Traditional Photographer", "rate": 15000}, {"name": "Candid Photographer", "rate": 20000},
        {"name": "Cinematographer", "rate": 25000}, {"name": "Traditional Videographer", "rate": 15000},
        {"name": "Drone", "rate": 10000}, {"name": "Photo Editing", "rate": 8000}, {"name": "Album (30 sheets)", "rate": 12000},
        {"name": "Live Streaming", "rate": 15000}],
    "packages": [{"name": "Silver Wedding", "price": 75000, "description": "1 candid + 1 traditional photographer, 1 videographer, album"},
                 {"name": "Gold Wedding", "price": 150000, "description": "2 candid, 1 cinematographer, drone, highlight film, 2 albums"}],
    "allow_custom_items": True,
    "team_roles": ["Photographer", "Candid Photographer", "Cinematographer", "Videographer", "Drone Operator", "Editor", "Album Designer", "Assistant"],
    "payment_modes": ["Cash", "UPI", "Bank Transfer", "Card", "Cheque"],
    "allow_overpayment": False, "allow_team_overpayment": False,
    "quote_prefix": "SF-Q", "quote_validity_days": 15, "tax_percent": 0, "tax_label": "GST",
    "quote_statuses": ["Draft", "Sent", "Accepted", "Rejected", "Expired"],
    "quote_draft_status": "Draft", "quote_sent_status": "Sent", "quote_accepted_status": "Accepted",
    "quote_terms": "1. 30% advance confirms the booking.\n2. Balance payable before delivery.\n3. Travel & stay outside city charged extra.",
    "quote_notes": "Thank you for considering us for your special day.",
    "deliverable_types": ["Edited Photos", "Highlight Video", "Full Film", "Album", "Raw Files"],
    "deliverable_stages": ["Event Completed", "Files Organized", "Photo Editing", "Video Editing", "Album Design", "Client Approval", "Printing", "Final Delivery"],
    "deliverable_final_stage": "Final Delivery",
    "expense_categories": ["Travel", "Food", "Equipment Rental", "Printing/Album", "Other"],
    "checklist_items": [
        {"category": "Equipment", "item": "Cameras & lenses checked"}, {"category": "Equipment", "item": "Batteries charged"},
        {"category": "Equipment", "item": "Memory cards formatted"}, {"category": "Team", "item": "Team confirmed"},
        {"category": "Venue", "item": "Venue & timing confirmed"}, {"category": "Client", "item": "Client requirements reviewed"}],
    "assignment_buffer_minutes": 0,
    "reminders": {"enabled": True, "notify_time": "09:00", "event_days_before": 1, "missing_team_days_before": 7,
                  "payment_due_days_before": 3, "team_payment_after_days": 3, "quote_followup_days": 3,
                  "prep_days_before": 2, "delivery_deadline_days": 30},
    "staff_emails": [],
    "templates": {
        "quotation": "Hello {client_name},\nGreetings from {studio_name}!\nPlease find our quotation {quote_number} for your {event_type} on {event_date} at {venue}.\nServices:\n{services}\nTotal: {total}\nValid until {valid_until}.\nRegards, {studio_name} {studio_phone}",
        "booking_confirmation": "Hello {client_name},\nYour {event_type} booking with {studio_name} is CONFIRMED.\nDate: {event_date}\nTime: {start_time} - {end_time}\nVenue: {venue}\nServices / team:\n{services}\nTotal agreed: {total}\nReceived so far: {received}\nBalance: {balance}\nThank you!",
        "payment_receipt": "Hello {client_name},\nWe have received {amount} via {mode} on {payment_date} for your {event_type} on {event_date}.\nTotal agreed: {total}\nTotal received: {received}\nBalance: {balance}\nThank you - {studio_name}",
        "payment_reminder": "Hello {client_name},\nA gentle reminder: balance of {balance} is pending for your {event_type} on {event_date} (total {total}, received {received}).\n- {studio_name}",
        "delivery": "Hello {client_name},\nYour {event_type} deliverables are ready!\n{links}\nPlease download and keep a backup. Thank you for choosing {studio_name}.",
        "team_assignment": "Hi {member_name},\nYou are assigned as {role} for {client_name}'s {event_type}.\nDate: {event_date}\nReporting: {reporting_time}\nEvent: {start_time} - {end_time}\nVenue: {venue}\nInstructions: {instructions}\n- {studio_name}",
    },
}
SETTING_LIST_KEYS = ["capacity_statuses", "booking_statuses", "inactive_booking_statuses", "lead_statuses", "event_types",
                     "team_roles", "payment_modes", "quote_statuses", "deliverable_types", "deliverable_stages",
                     "expense_categories", "staff_emails"]

app = FastAPI()
api = APIRouter(prefix="/api")
capacity_lock = asyncio.Lock()  # single-process server: serialises capacity & assignment checks with the write
assign_lock = asyncio.Lock()


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


# ------------------------------------------------------------------ helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def money(v: float) -> float:
    return round(float(v or 0) + 0.0, 2)


def err(status: int, message: str, code: str = "error", **extra):
    raise HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*\.[^\s]{2,}$", re.I)


def check_date(v: Optional[str], field: str = "date", required: bool = False) -> Optional[str]:
    if not v:
        if required:
            err(422, f"{field} is required", "validation")
        return None
    if not DATE_RE.match(v):
        err(422, f"{field} must be YYYY-MM-DD", "validation")
    try:
        date.fromisoformat(v)
    except ValueError:
        err(422, f"{field} is not a valid date", "validation")
    return v


def check_time(v: Optional[str], field: str, required: bool = False) -> Optional[str]:
    if not v:
        if required:
            err(422, f"{field} is required", "validation")
        return None
    if not TIME_RE.match(v):
        err(422, f"{field} must be HH:MM (24h)", "validation")
    return v


def mins(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def phone_key(p: Optional[str]) -> str:
    d = re.sub(r"\D", "", p or "")
    return d[-10:] if len(d) >= 10 else d


async def get_settings() -> Dict[str, Any]:
    doc = await db.settings.find_one({"key": "main"}, {"_id": 0})
    merged = {**DEFAULT_SETTINGS, **((doc or {}).get("data") or {})}
    merged["templates"] = {**DEFAULT_SETTINGS["templates"], **(merged.get("templates") or {})}
    merged["reminders"] = {**DEFAULT_SETTINGS["reminders"], **(merged.get("reminders") or {})}
    return merged


def fmt_money(v: float, s: Dict[str, Any]) -> str:
    v = money(v)
    whole, frac = f"{abs(v):.2f}".split(".")
    if s.get("number_locale") == "en-IN" and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    else:
        whole = f"{int(whole):,}"
    out = f"{s.get('currency_symbol', '')}{whole}" + (f".{frac}" if frac != "00" else "")
    return ("-" if v < 0 else "") + out


FIN_ENTITIES = {"payment", "team_payment", "expense", "quotation", "settings", "backup"}


def visible_activities(acts: List[dict], owner: bool) -> List[dict]:
    if owner:
        return acts
    out = []
    for a in acts:
        if a.get("entity_type") in FIN_ENTITIES:
            continue
        if a.get("action") in ("Booking updated", "Assignment updated", "Team assigned", "Booking created"):
            a = {**a, "details": ""}
        out.append(a)
    return out


async def log_activity(user: dict, action: str, details: str = "", **refs):
    await db.activities.insert_one({"id": new_id("act"), "action": action, "details": details, "at": now_iso(),
                                    "by": user.get("email"), **refs})


# ------------------------------------------------------------------ auth
async def current_user(request: Request) -> dict:
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        err(401, "Not authenticated", "auth")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        err(401, "Session invalid", "auth")
    exp = sess["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        err(401, "Session expired", "auth")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user:
        err(401, "User not found", "auth")
    return user


async def active_user(user: dict = Depends(current_user)) -> dict:
    if user.get("role") == "staff":
        s = await get_settings()
        if user["email"].lower() not in [e.lower() for e in s["staff_emails"]]:
            err(403, "Your staff access has been removed. Ask the studio owner.", "forbidden")
    if user.get("role") not in ("owner", "staff"):
        err(403, "Your account is waiting for the studio owner to grant access.", "pending")
    return user


async def owner_user(user: dict = Depends(active_user)) -> dict:
    if user.get("role") != "owner":
        err(403, "Only the studio owner can access this.", "forbidden")
    return user


def owner_emails() -> List[str]:
    return [e.strip().lower() for e in os.environ.get("OWNER_EMAILS", "").split(",") if e.strip()]


async def resolve_role(email: str, existing: Optional[dict]) -> str:
    if (existing and existing.get("role") == "owner") or email.lower() in owner_emails():
        return "owner"
    if not owner_emails() and not await db.users.find_one({"role": "owner"}):
        return "owner"  # no owner configured: first sign-in claims the studio
    s = await get_settings()
    return "staff" if email.lower() in [e.lower() for e in s["staff_emails"]] else "pending"


class SessionIn(BaseModel):
    session_id: str


@api.post("/auth/session")
async def auth_session(body: SessionIn):
    try:
        async with httpx.AsyncClient(timeout=15) as hc:
            r = await hc.get(EMERGENT_SESSION_URL, headers={"X-Session-ID": body.session_id})
    except httpx.HTTPError:
        err(502, "Sign-in service unreachable. Please retry.", "network")
    if r.status_code != 200:
        err(401, "Sign-in failed or expired. Please try again.", "auth")
    data = r.json()
    email = data["email"].lower()
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    role = await resolve_role(email, existing)
    if existing:
        await db.users.update_one({"email": email}, {"$set": {"name": data.get("name"), "picture": data.get("picture"), "role": role}})
        user_id = existing["user_id"]
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        await db.users.insert_one({"user_id": user_id, "email": email, "name": data.get("name"), "picture": data.get("picture"),
                                   "role": role, "created_at": now_iso()})
    token = data["session_token"]
    await db.user_sessions.insert_one({"session_token": token, "user_id": user_id, "created_at": datetime.now(timezone.utc),
                                       "expires_at": datetime.now(timezone.utc) + timedelta(days=7)})
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    return {"session_token": token, "user": user}


@api.get("/auth/me")
async def auth_me(user: dict = Depends(current_user)):
    if user.get("role") != "owner":  # staff list may have changed since last login
        role = await resolve_role(user["email"], user)
        if role != user.get("role"):
            await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"role": role}})
            user["role"] = role
    return user


@api.post("/auth/logout")
async def auth_logout(request: Request):
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        await db.user_sessions.delete_one({"session_token": auth[7:]})
    return {"ok": True}


# ------------------------------------------------------------------ settings
@api.get("/settings")
async def read_settings(user: dict = Depends(active_user)):
    s = await get_settings()
    if user["role"] != "owner":
        s.pop("staff_emails", None)
    return s


@api.put("/settings")
async def write_settings(body: Dict[str, Any], user: dict = Depends(owner_user)):
    s = await get_settings()
    unknown = [k for k in body if k not in DEFAULT_SETTINGS]
    if unknown:
        err(422, f"Unknown settings: {', '.join(unknown)}", "validation")
    s.update(body)
    try:
        s["daily_capacity"] = int(s["daily_capacity"])
        s["quote_validity_days"] = int(s["quote_validity_days"])
        s["tax_percent"] = float(s["tax_percent"])
        s["assignment_buffer_minutes"] = int(s["assignment_buffer_minutes"])
    except (TypeError, ValueError):
        err(422, "Numeric settings must be numbers", "validation")
    if s["daily_capacity"] < 1 or s["daily_capacity"] > 50:
        err(422, "Daily capacity must be between 1 and 50", "validation")
    if s["quote_validity_days"] < 1 or not (0 <= s["tax_percent"] <= 100) or s["assignment_buffer_minutes"] < 0:
        err(422, "Validity days must be >= 1, tax 0-100, buffer >= 0", "validation")
    for k in SETTING_LIST_KEYS:
        if not isinstance(s[k], list) or not all(isinstance(x, str) for x in s[k]):
            err(422, f"{k} must be a list of text values", "validation")
        s[k] = [x.strip() for x in s[k] if x.strip()]
    for k in ("booking_statuses", "event_types", "payment_modes", "quote_statuses", "deliverable_stages"):
        if not s[k]:
            err(422, f"{k} cannot be empty", "validation")
    if s["default_booking_status"] not in s["booking_statuses"]:
        err(422, "Default booking status must be one of the booking statuses", "validation")
    for k in ("quote_draft_status", "quote_sent_status", "quote_accepted_status"):
        if s[k] not in s["quote_statuses"]:
            err(422, f"{k.replace('_', ' ')} must be one of the quotation statuses", "validation")
    if s["deliverable_final_stage"] not in s["deliverable_stages"]:
        err(422, "Final delivery stage must be one of the deliverable stages", "validation")
    if len(s.get("logo") or "") > 400_000:
        err(422, "Logo image is too large; choose a smaller image", "validation")
    s.pop("_id", None)
    await db.settings.update_one({"key": "main"}, {"$set": {"data": s}}, upsert=True)
    await log_activity(user, "Settings updated", ", ".join(body.keys()), entity_type="settings")
    return s


# ------------------------------------------------------------------ clients
class ClientIn(BaseModel):
    name: str
    phone: str
    alt_phone: Optional[str] = ""
    email: Optional[str] = ""
    event_type: Optional[str] = ""
    event_date: Optional[str] = ""
    start_time: Optional[str] = ""
    end_time: Optional[str] = ""
    venue: Optional[str] = ""
    requirements: Optional[str] = ""
    notes: Optional[str] = ""
    status: Optional[str] = ""
    force_new: bool = False

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if not v.strip():
            raise ValueError("Name is required")
        return v.strip()


def validate_client(c: ClientIn):
    if len(re.sub(r"\D", "", c.phone)) < 8:
        err(422, "Enter a valid mobile/WhatsApp number (with country code if outside your country)", "validation")
    check_date(c.event_date, "Event date")
    check_time(c.start_time, "Start time")
    check_time(c.end_time, "End time")
    if c.start_time and c.end_time and mins(c.end_time) <= mins(c.start_time):
        err(422, "End time must be after start time", "validation")


async def create_client_doc(c: ClientIn, user: dict) -> dict:
    validate_client(c)
    s = await get_settings()
    if not c.force_new:
        dups = await db.clients.find({"phone_key": phone_key(c.phone), "archived": {"$ne": True}}, {"_id": 0}).to_list(5)
        if dups:
            err(409, "A client with this number already exists. Use the existing record or confirm a new one.",
                "duplicate_client", matches=dups)
    doc = c.model_dump(exclude={"force_new"})
    doc.update({"id": new_id("cli"), "phone_key": phone_key(c.phone), "status": c.status or (s["lead_statuses"] or [""])[0],
                "archived": False, "created_at": now_iso(), "created_by": user["email"]})
    await db.clients.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Client created", doc["name"], client_id=doc["id"], entity_type="client")
    return doc


@api.get("/clients")
async def list_clients(q: str = "", status: str = "", archived: bool = False, user: dict = Depends(active_user)):
    f: Dict[str, Any] = {"archived": True if archived else {"$ne": True}}
    if status:
        f["status"] = status
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        f["$or"] = [{"name": rx}, {"phone": rx}, {"venue": rx}, {"event_type": rx}]
    return await db.clients.find(f, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.post("/clients")
async def create_client(c: ClientIn, user: dict = Depends(active_user)):
    return await create_client_doc(c, user)


@api.get("/clients/{cid}")
async def get_client(cid: str, user: dict = Depends(active_user)):
    c = await db.clients.find_one({"id": cid}, {"_id": 0})
    if not c:
        err(404, "Client not found", "not_found")
    owner = user["role"] == "owner"
    bookings = await enrich_bookings(await db.bookings.find({"client_id": cid}, {"_id": 0}).sort("event_date", -1).to_list(500), owner)
    out = {"client": c, "bookings": bookings,
           "activities": visible_activities(await db.activities.find({"client_id": cid}, {"_id": 0}).sort("at", -1).to_list(200), owner)}
    bids = [b["id"] for b in bookings]
    out["deliverables"] = await db.deliverables.find({"booking_id": {"$in": bids}}, {"_id": 0}).to_list(500)
    if owner:
        out["quotations"] = await db.quotations.find({"client_id": cid}, {"_id": 0, "revisions": 0}).sort("created_at", -1).to_list(500)
        out["payments"] = await db.client_payments.find({"booking_id": {"$in": bids}}, {"_id": 0}).sort("date", -1).to_list(1000)
        out["totals"] = {"contracted": money(sum(b["total_amount"] for b in bookings if not b["is_inactive"])),
                         "received": money(sum(b["finance"]["received"] for b in bookings)),
                         "balance": money(sum(b["finance"]["balance"] for b in bookings if not b["is_inactive"]))}
    return out


@api.put("/clients/{cid}")
async def update_client(cid: str, c: ClientIn, user: dict = Depends(active_user)):
    validate_client(c)
    old = await db.clients.find_one({"id": cid}, {"_id": 0})
    if not old:
        err(404, "Client not found", "not_found")
    if not c.force_new and phone_key(c.phone) != old["phone_key"]:
        dups = await db.clients.find({"phone_key": phone_key(c.phone), "id": {"$ne": cid}, "archived": {"$ne": True}}, {"_id": 0}).to_list(5)
        if dups:
            err(409, "Another client already uses this number.", "duplicate_client", matches=dups)
    upd = c.model_dump(exclude={"force_new"})
    upd["phone_key"] = phone_key(c.phone)
    upd["status"] = c.status or old.get("status", "")
    await db.clients.update_one({"id": cid}, {"$set": upd})
    await log_activity(user, "Client updated", c.name, client_id=cid, entity_type="client")
    return await db.clients.find_one({"id": cid}, {"_id": 0})


@api.post("/clients/{cid}/archive")
async def archive_client(cid: str, body: Dict[str, bool], user: dict = Depends(owner_user)):
    flag = bool(body.get("archived", True))
    r = await db.clients.update_one({"id": cid}, {"$set": {"archived": flag}})
    if not r.matched_count:
        err(404, "Client not found", "not_found")
    await log_activity(user, "Client archived" if flag else "Client restored", client_id=cid, entity_type="client")
    return {"ok": True}


# ------------------------------------------------------------------ quotations
class LineItem(BaseModel):
    description: str
    service: Optional[str] = ""
    kind: Optional[str] = "service"  # service | package | custom
    quantity: float = 1
    rate: float = 0


class QuoteIn(BaseModel):
    client_id: Optional[str] = None
    new_client: Optional[ClientIn] = None
    event_type: str
    event_date: str
    start_time: Optional[str] = ""
    end_time: Optional[str] = ""
    venue: Optional[str] = ""
    details: Optional[str] = ""
    items: List[LineItem] = []
    discount: float = 0
    discount_type: str = "amount"
    notes: Optional[str] = ""
    terms: Optional[str] = None
    advance_amount: float = 0


def calc_quote(q: QuoteIn, s: dict) -> dict:
    if not q.items:
        err(422, "Add at least one service or item", "validation")
    items = []
    for it in q.items:
        if not it.description.strip():
            err(422, "Every item needs a description", "validation")
        if it.quantity <= 0 or it.rate < 0:
            err(422, f"'{it.description}': quantity must be > 0 and rate cannot be negative", "validation")
        if it.kind == "custom" and not s["allow_custom_items"]:
            err(403, "Custom items are disabled in Settings", "forbidden")
        items.append({**it.model_dump(), "amount": money(it.quantity * it.rate)})
    subtotal = money(sum(i["amount"] for i in items))
    if q.discount < 0 or (q.discount_type == "percent" and q.discount > 100):
        err(422, "Discount must be 0 or more (max 100%)", "validation")
    disc = money(subtotal * q.discount / 100 if q.discount_type == "percent" else q.discount)
    if disc > subtotal:
        err(422, "Discount cannot exceed the subtotal", "validation")
    taxable = subtotal - disc
    tax = money(taxable * float(s["tax_percent"]) / 100)
    total = money(taxable + tax)
    if q.advance_amount < 0 or q.advance_amount > total:
        err(422, "Advance must be between 0 and the total", "validation")
    return {"items": items, "subtotal": subtotal, "discount_value": disc, "tax_percent": s["tax_percent"], "tax": tax, "total": total}


def validate_event(event_date, start_time, end_time):
    check_date(event_date, "Event date", required=True)
    check_time(start_time, "Start time")
    check_time(end_time, "End time")
    if start_time and end_time and mins(end_time) <= mins(start_time):
        err(422, "End time must be after start time", "validation")


async def next_quote_number(s: dict) -> str:
    year = datetime.now(timezone.utc).year
    c = await db.counters.find_one_and_update({"key": f"quote-{year}"}, {"$inc": {"seq": 1}}, upsert=True,
                                              return_document=ReturnDocument.AFTER)
    return f"{s['quote_prefix']}-{year}-{c['seq']:04d}"


async def quote_with_flags(q: dict, s: dict) -> dict:
    q["is_expired"] = bool(q.get("valid_until") and q["valid_until"] < date.today().isoformat()
                           and q["status"] in (s["quote_draft_status"], s["quote_sent_status"]))
    return q


@api.get("/quotations")
async def list_quotes(status: str = "", q: str = "", user: dict = Depends(owner_user)):
    s = await get_settings()
    f: Dict[str, Any] = {}
    if status:
        f["status"] = status
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        f["$or"] = [{"client_name": rx}, {"number": rx}, {"venue": rx}]
    docs = await db.quotations.find(f, {"_id": 0, "revisions": 0}).sort("created_at", -1).to_list(1000)
    return [await quote_with_flags(d, s) for d in docs]


@api.post("/quotations")
async def create_quote(q: QuoteIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    validate_event(q.event_date, q.start_time, q.end_time)
    calc = calc_quote(q, s)
    if q.client_id:
        cl = await db.clients.find_one({"id": q.client_id}, {"_id": 0})
        if not cl:
            err(404, "Selected client not found", "not_found")
    elif q.new_client:
        nc = q.new_client
        for k in ("event_type", "event_date", "start_time", "end_time", "venue"):
            if not getattr(nc, k):
                setattr(nc, k, getattr(q, k))
        cl = await create_client_doc(nc, user)
    else:
        err(422, "Select an existing client or enter new client details", "validation")
    doc = {"id": new_id("quo"), "number": await next_quote_number(s), "revision": 1, "revisions": [],
           "client_id": cl["id"], "client_name": cl["name"], "client_phone": cl["phone"],
           **q.model_dump(exclude={"client_id", "new_client", "items"}), **calc,
           "terms": q.terms if q.terms is not None else s["quote_terms"],
           "status": s["quote_draft_status"], "valid_until": (date.today() + timedelta(days=s["quote_validity_days"])).isoformat(),
           "booking_id": None, "created_at": now_iso(), "updated_at": now_iso()}
    await db.quotations.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Quotation created", f"{doc['number']} total {fmt_money(doc['total'], s)}",
                       client_id=cl["id"], quotation_id=doc["id"], entity_type="quotation")
    return doc


@api.get("/quotations/{qid}")
async def get_quote(qid: str, user: dict = Depends(owner_user)):
    q = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not q:
        err(404, "Quotation not found", "not_found")
    return await quote_with_flags(q, await get_settings())


@api.put("/quotations/{qid}")
async def update_quote(qid: str, q: QuoteIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    old = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not old:
        err(404, "Quotation not found", "not_found")
    if old.get("booking_id") or old["status"] == s["quote_accepted_status"]:
        err(409, "Accepted/converted quotations are locked. Duplicate it to make changes.", "locked")
    validate_event(q.event_date, q.start_time, q.end_time)
    calc = calc_quote(q, s)
    upd = {**q.model_dump(exclude={"client_id", "new_client", "items"}), **calc, "updated_at": now_iso()}
    if upd["terms"] is None:
        upd["terms"] = old.get("terms", "")
    ops: Dict[str, Any] = {"$set": upd}
    if old["status"] != s["quote_draft_status"]:  # keep a snapshot of what the client may already have seen
        snap = {k: v for k, v in old.items() if k not in ("revisions",)}
        snap["archived_at"] = now_iso()
        ops["$push"] = {"revisions": snap}
        upd["revision"] = old.get("revision", 1) + 1
        upd["status"] = s["quote_draft_status"]
    await db.quotations.update_one({"id": qid}, ops)
    await log_activity(user, "Quotation edited", f"{old['number']} rev {upd.get('revision', old.get('revision', 1))}",
                       client_id=old["client_id"], quotation_id=qid, entity_type="quotation")
    return await get_quote(qid, user)


@api.post("/quotations/{qid}/duplicate")
async def duplicate_quote(qid: str, user: dict = Depends(owner_user)):
    s = await get_settings()
    old = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not old:
        err(404, "Quotation not found", "not_found")
    doc = {**old, "id": new_id("quo"), "number": await next_quote_number(s), "revision": 1, "revisions": [],
           "status": s["quote_draft_status"], "booking_id": None, "created_at": now_iso(), "updated_at": now_iso(),
           "valid_until": (date.today() + timedelta(days=s["quote_validity_days"])).isoformat(), "duplicated_from": old["number"]}
    await db.quotations.insert_one(doc)
    doc.pop("_id", None)
    return doc


class StatusIn(BaseModel):
    status: str
    reason: Optional[str] = ""


@api.post("/quotations/{qid}/status")
async def quote_status(qid: str, body: StatusIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    q = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not q:
        err(404, "Quotation not found", "not_found")
    if body.status not in s["quote_statuses"]:
        err(422, "Unknown status", "validation")
    if q.get("booking_id"):
        err(409, "This quotation is already converted to a booking", "locked")
    await db.quotations.update_one({"id": qid}, {"$set": {"status": body.status, "updated_at": now_iso()}})
    await log_activity(user, f"Quotation marked {body.status}", q["number"], client_id=q["client_id"], quotation_id=qid,
                       entity_type="quotation")
    return await get_quote(qid, user)


@api.delete("/quotations/{qid}")
async def delete_quote(qid: str, user: dict = Depends(owner_user)):
    s = await get_settings()
    q = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not q:
        err(404, "Quotation not found", "not_found")
    if q["status"] != s["quote_draft_status"] or q.get("revisions"):
        err(409, "Only never-sent drafts can be deleted. Mark it Rejected instead.", "locked")
    await db.quotations.delete_one({"id": qid})
    await log_activity(user, "Draft quotation deleted", q["number"], client_id=q["client_id"], entity_type="quotation")
    return {"ok": True}


# ------------------------------------------------------------------ bookings & capacity
async def capacity_state(event_date: str, s: dict, exclude_id: Optional[str] = None) -> dict:
    f: Dict[str, Any] = {"event_date": event_date, "status": {"$in": s["capacity_statuses"]}}
    if exclude_id:
        f["id"] = {"$ne": exclude_id}
    others = await db.bookings.find(f, {"_id": 0, "id": 1, "client_name": 1, "event_type": 1}).to_list(100)
    limit = int(s["daily_capacity"])
    return {"date": event_date, "count": len(others), "limit": limit, "remaining": max(limit - len(others), 0),
            "full": len(others) >= limit, "bookings": others, "counted_statuses": s["capacity_statuses"]}


def capacity_guard(cap: dict, status: str, s: dict, confirmed: bool):
    if status not in s["capacity_statuses"]:
        return
    if cap["full"]:
        err(409, f"Daily limit reached: {cap['count']} of {cap['limit']} bookings already on {fdate(cap['date'])}. "
                 f"Change the date or raise the limit in Settings.", "capacity_full", capacity=cap)
    if cap["count"] > 0 and not confirmed:
        left = cap["limit"] - cap["count"] - 1
        err(409, f"{cap['count']} event{'s' if cap['count'] > 1 else ''} already booked on {fdate(cap['date'])}. "
                 f"After this booking {left} slot{'s' if left != 1 else ''} will remain.", "capacity_warning", capacity=cap)


@api.get("/capacity")
async def get_capacity(event_date: str, exclude_id: Optional[str] = None, user: dict = Depends(active_user)):
    check_date(event_date, required=True)
    return await capacity_state(event_date, await get_settings(), exclude_id)


async def finance_for(bookings: List[dict]) -> Dict[str, dict]:
    ids = [b["id"] for b in bookings]
    pays = await db.client_payments.find({"booking_id": {"$in": ids}, "voided": {"$ne": True}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000)
    asg = await db.assignments.find({"booking_id": {"$in": ids}}, {"_id": 0}).to_list(10000)
    tps = await db.team_payments.find({"booking_id": {"$in": ids}, "voided": {"$ne": True}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000)
    exps = await db.expenses.find({"booking_id": {"$in": ids}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000)
    out = {}
    for b in bookings:
        bid = b["id"]
        rec = money(sum(p["amount"] for p in pays if p["booking_id"] == bid))
        team = money(sum(a["rate"] for a in asg if a["booking_id"] == bid))
        tpaid = money(sum(p["amount"] for p in tps if p["booking_id"] == bid))
        ex = money(sum(e["amount"] for e in exps if e["booking_id"] == bid))
        total = money(b["total_amount"])
        status = "Fully Paid" if rec >= total and total > 0 else ("Partially Paid" if rec > 0 else "Pending")
        out[bid] = {"total": total, "received": rec, "balance": money(total - rec), "payment_status": status,
                    "team_cost": team, "team_paid": tpaid, "team_pending": money(team - tpaid), "expenses": ex,
                    "estimated_profit": money(total - team - ex), "net_cash": money(rec - tpaid - ex)}
    return out


async def enrich_bookings(bookings: List[dict], owner: bool) -> List[dict]:
    if not bookings:
        return []
    s = await get_settings()
    ids = [b["id"] for b in bookings]
    asg = await db.assignments.find({"booking_id": {"$in": ids}}, {"_id": 0}).to_list(10000)
    fin = await finance_for(bookings) if owner else {}
    for b in bookings:
        b["is_inactive"] = b["status"] in s["inactive_booking_statuses"]
        b["team"] = [{"member_name": a["member_name"], "role": a["role"], "member_id": a["member_id"]} for a in asg if a["booking_id"] == b["id"]]
        cl = b.get("checklist") or []
        b["prep_done"], b["prep_total"] = sum(1 for c in cl if c.get("done")), len(cl)
        if owner:
            b["finance"] = fin[b["id"]]
        else:
            b.pop("total_amount", None)
            b["items"] = [{"description": i["description"], "quantity": i["quantity"]} for i in b.get("items", [])]
    return bookings


class BookingIn(BaseModel):
    client_id: str
    event_type: str
    event_date: str
    start_time: str
    end_time: str
    venue: Optional[str] = ""
    notes: Optional[str] = ""
    items: List[LineItem] = []
    total_amount: float = 0
    status: Optional[str] = None
    confirm_capacity: bool = False


async def booking_conflicts_on_reschedule(bid: str, event_date: str, start: str, end: str, s: dict) -> List[str]:
    out = []
    for a in await db.assignments.find({"booking_id": bid}, {"_id": 0}).to_list(100):
        c = await member_conflicts(a["member_id"], event_date, a.get("reporting_time") or start, end, s, exclude_booking=bid)
        out += [f"{a['member_name']} is busy with {x['client_name']} ({x['start_time']}-{x['end_time']})" for x in c]
    return out


async def save_booking(body: BookingIn, user: dict, s: dict, bid: Optional[str] = None, quotation: Optional[dict] = None) -> dict:
    validate_event(body.event_date, body.start_time, body.end_time)
    check_time(body.start_time, "Start time", True)
    check_time(body.end_time, "End time", True)
    status = body.status or s["default_booking_status"]
    if status not in s["booking_statuses"]:
        err(422, "Unknown booking status", "validation")
    if body.total_amount < 0:
        err(422, "Amount cannot be negative", "validation")
    cl = await db.clients.find_one({"id": body.client_id}, {"_id": 0})
    if not cl:
        err(404, "Client not found", "not_found")
    async with capacity_lock:
        cap = await capacity_state(body.event_date, s, exclude_id=bid)
        old = await db.bookings.find_one({"id": bid}, {"_id": 0}) if bid else None
        if bid and not old:
            err(404, "Booking not found", "not_found")
        unchanged = old and old["event_date"] == body.event_date and old["status"] in s["capacity_statuses"]
        if not unchanged:
            capacity_guard(cap, status, s, body.confirm_capacity)
        if old and status not in s["inactive_booking_statuses"] and (
                old["event_date"], old["start_time"], old["end_time"]) != (body.event_date, body.start_time, body.end_time):
            conf = await booking_conflicts_on_reschedule(bid, body.event_date, body.start_time, body.end_time, s)
            if conf:
                err(409, "Rescheduling creates team conflicts: " + "; ".join(conf) + ". Reassign those members first.", "assignment_conflict")
        items = [{**i.model_dump(), "amount": money(i.quantity * i.rate)} for i in body.items]
        data = {**body.model_dump(exclude={"confirm_capacity", "items"}), "items": items, "status": status,
                "client_name": cl["name"], "client_phone": cl["phone"], "total_amount": money(body.total_amount), "updated_at": now_iso()}
        if old:
            if old.get("total_amount") != data["total_amount"]:
                paid = (await finance_for([old]))[bid]["received"]
                if data["total_amount"] < paid and not s["allow_overpayment"]:
                    err(422, f"Total cannot be below the amount already received ({fmt_money(paid, s)})", "validation")
            await db.bookings.update_one({"id": bid}, {"$set": data})
            changes = [f"{k}: {old.get(k)} → {data[k]}" for k in ("event_date", "start_time", "end_time", "status", "total_amount", "venue") if old.get(k) != data[k]]
            await log_activity(user, "Booking updated", "; ".join(changes), booking_id=bid, client_id=cl["id"], entity_type="booking")
        else:
            bid = new_id("bkg")
            data.update({"id": bid, "quotation_id": quotation["id"] if quotation else None,
                         "quote_number": quotation["number"] if quotation else None,
                         "checklist": [{"id": new_id("chk"), **c, "done": False} for c in s["checklist_items"]],
                         "prep_notes": "", "created_at": now_iso()})
            await db.bookings.insert_one(data)
            await log_activity(user, "Booking created", f"{body.event_type} on {body.event_date} ({status})", booking_id=bid,
                               client_id=cl["id"], entity_type="booking")
            if s["lead_statuses"] and "Booked" in s["lead_statuses"]:
                await db.clients.update_one({"id": cl["id"]}, {"$set": {"status": "Booked"}})
    return await db.bookings.find_one({"id": bid}, {"_id": 0})


@api.get("/bookings")
async def list_bookings(start: Optional[str] = None, end: Optional[str] = None, status: str = "", event_type: str = "",
                        q: str = "", user: dict = Depends(active_user)):
    f: Dict[str, Any] = {}
    if start or end:
        f["event_date"] = {k: v for k, v in (("$gte", start), ("$lte", end)) if v}
    if status:
        f["status"] = status
    if event_type:
        f["event_type"] = event_type
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        f["$or"] = [{"client_name": rx}, {"venue": rx}, {"event_type": rx}]
    docs = await db.bookings.find(f, {"_id": 0}).sort([("event_date", 1), ("start_time", 1)]).to_list(2000)
    return await enrich_bookings(docs, user["role"] == "owner")


@api.post("/bookings")
async def create_booking(body: BookingIn, user: dict = Depends(owner_user)):
    return await save_booking(body, user, await get_settings())


@api.put("/bookings/{bid}")
async def update_booking(bid: str, body: BookingIn, user: dict = Depends(owner_user)):
    return await save_booking(body, user, await get_settings(), bid=bid)


class ConvertIn(BaseModel):
    confirm_capacity: bool = False
    status: Optional[str] = None


@api.post("/quotations/{qid}/convert")
async def convert_quote(qid: str, body: ConvertIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    q = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not q:
        err(404, "Quotation not found", "not_found")
    if q.get("booking_id"):
        err(409, "Already converted to a booking", "locked")
    if q["status"] != s["quote_accepted_status"]:
        err(409, f"Mark the quotation as '{s['quote_accepted_status']}' before converting", "not_accepted")
    if not q.get("start_time") or not q.get("end_time"):
        err(422, "Add start and end time to the quotation before converting (needed for team scheduling)", "validation")
    bk = BookingIn(client_id=q["client_id"], event_type=q["event_type"], event_date=q["event_date"], start_time=q["start_time"],
                   end_time=q["end_time"], venue=q.get("venue", ""), notes=q.get("details", ""),
                   items=[LineItem(**{k: i[k] for k in ("description", "service", "kind", "quantity", "rate")}) for i in q["items"]],
                   total_amount=q["total"], status=body.status, confirm_capacity=body.confirm_capacity)
    claim = await db.quotations.find_one_and_update({"id": qid, "booking_id": None}, {"$set": {"booking_id": "__converting__"}})
    if not claim:
        err(409, "Already converted to a booking", "locked")
    try:
        b = await save_booking(bk, user, s, quotation=q)
    except BaseException:
        await db.quotations.update_one({"id": qid, "booking_id": "__converting__"}, {"$set": {"booking_id": None}})
        raise
    await db.quotations.update_one({"id": qid}, {"$set": {"booking_id": b["id"]}})
    return b


@api.get("/bookings/{bid}")
async def get_booking(bid: str, user: dict = Depends(active_user)):
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    owner = user["role"] == "owner"
    b = (await enrich_bookings([b], owner))[0]
    asg = await db.assignments.find({"booking_id": bid}, {"_id": 0}).to_list(100)
    tps = await db.team_payments.find({"booking_id": bid}, {"_id": 0}).sort("date", 1).to_list(1000)
    for a in asg:
        paid = money(sum(p["amount"] for p in tps if p["assignment_id"] == a["id"] and not p.get("voided")))
        a.update({"paid": paid, "pending": money(a["rate"] - paid),
                  "payment_status": "Fully Paid" if paid >= a["rate"] and a["rate"] > 0 else ("Partially Paid" if paid > 0 else "Unpaid")})
        a["payments"] = [p for p in tps if p["assignment_id"] == a["id"]]
        if not owner:
            for k in ("rate", "paid", "pending", "payments", "payment_status"):
                a.pop(k, None)
    out = {"booking": b, "assignments": asg,
           "deliverables": await db.deliverables.find({"booking_id": bid}, {"_id": 0}).sort("created_at", 1).to_list(100),
           "activities": visible_activities(await db.activities.find({"booking_id": bid}, {"_id": 0}).sort("at", -1).to_list(200), owner)}
    if owner:
        out["payments"] = await db.client_payments.find({"booking_id": bid}, {"_id": 0}).sort([("date", 1), ("created_at", 1)]).to_list(1000)
        out["expenses"] = await db.expenses.find({"booking_id": bid}, {"_id": 0}).sort("date", 1).to_list(1000)
    return out


class ChecklistIn(BaseModel):
    checklist: List[Dict[str, Any]]
    prep_notes: Optional[str] = ""


@api.put("/bookings/{bid}/checklist")
async def update_checklist(bid: str, body: ChecklistIn, user: dict = Depends(active_user)):
    items = [{"id": c.get("id") or new_id("chk"), "category": str(c.get("category", "")), "item": str(c.get("item", "")).strip(),
              "done": bool(c.get("done"))} for c in body.checklist if str(c.get("item", "")).strip()]
    r = await db.bookings.update_one({"id": bid}, {"$set": {"checklist": items, "prep_notes": body.prep_notes}})
    if not r.matched_count:
        err(404, "Booking not found", "not_found")
    return {"ok": True, "checklist": items}


# ------------------------------------------------------------------ team & assignments
class MemberIn(BaseModel):
    name: str
    phone: str
    roles: List[str] = []
    default_rates: Dict[str, float] = {}
    notes: Optional[str] = ""
    active: bool = True


def validate_member(m: MemberIn):
    if not m.name.strip():
        err(422, "Name is required", "validation")
    if len(re.sub(r"\D", "", m.phone)) < 8:
        err(422, "Enter a valid WhatsApp number", "validation")
    if not m.roles:
        err(422, "Select at least one role/specialization", "validation")
    if any(v < 0 for v in m.default_rates.values()):
        err(422, "Rates cannot be negative", "validation")


@api.get("/team")
async def list_team(user: dict = Depends(active_user)):
    docs = await db.team_members.find({}, {"_id": 0}).sort("name", 1).to_list(1000)
    if user["role"] != "owner":
        for d in docs:
            d.pop("default_rates", None)
    return docs


@api.post("/team")
async def create_member(m: MemberIn, user: dict = Depends(owner_user)):
    validate_member(m)
    doc = {"id": new_id("mem"), **m.model_dump(), "created_at": now_iso()}
    await db.team_members.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/team/{mid}")
async def update_member(mid: str, m: MemberIn, user: dict = Depends(owner_user)):
    validate_member(m)
    r = await db.team_members.update_one({"id": mid}, {"$set": m.model_dump()})
    if not r.matched_count:
        err(404, "Member not found", "not_found")
    await db.assignments.update_many({"member_id": mid}, {"$set": {"member_name": m.name, "member_phone": m.phone}})
    return await db.team_members.find_one({"id": mid}, {"_id": 0})


@api.get("/team/{mid}")
async def get_member(mid: str, user: dict = Depends(active_user)):
    m = await db.team_members.find_one({"id": mid}, {"_id": 0})
    if not m:
        err(404, "Member not found", "not_found")
    asg = await db.assignments.find({"member_id": mid}, {"_id": 0}).sort("event_date", -1).to_list(1000)
    bks = {b["id"]: b for b in await db.bookings.find({"id": {"$in": [a["booking_id"] for a in asg]}}, {"_id": 0}).to_list(1000)}
    tps = await db.team_payments.find({"member_id": mid}, {"_id": 0}).sort("date", -1).to_list(2000)
    for a in asg:
        b = bks.get(a["booking_id"], {})
        a.update({"client_name": b.get("client_name"), "event_type": b.get("event_type"), "venue": b.get("venue"), "booking_status": b.get("status")})
        a["paid"] = money(sum(p["amount"] for p in tps if p["assignment_id"] == a["id"] and not p.get("voided")))
        a["pending"] = money(a["rate"] - a["paid"])
    out = {"member": m, "assignments": asg}
    if user["role"] == "owner":
        out["payments"] = tps
        out["totals"] = {"payable": money(sum(a["rate"] for a in asg)), "paid": money(sum(a["paid"] for a in asg)),
                         "pending": money(sum(a["pending"] for a in asg))}
    else:
        m.pop("default_rates", None)
        for a in asg:
            for k in ("rate", "paid", "pending"):
                a.pop(k, None)
    return out


async def member_conflicts(mid: str, event_date: str, start: str, end: str, s: dict, exclude_booking: Optional[str] = None) -> List[dict]:
    buf = int(s["assignment_buffer_minutes"])
    f: Dict[str, Any] = {"member_id": mid, "event_date": event_date}
    if exclude_booking:
        f["booking_id"] = {"$ne": exclude_booking}
    out = []
    for a in await db.assignments.find(f, {"_id": 0}).to_list(100):
        b = await db.bookings.find_one({"id": a["booking_id"]}, {"_id": 0})
        if not b or b["status"] in s["inactive_booking_statuses"]:
            continue
        a_start = mins(a.get("reporting_time") or b["start_time"])
        if mins(start) < mins(b["end_time"]) + buf and a_start < mins(end) + buf:
            out.append({"booking_id": b["id"], "client_name": b["client_name"], "start_time": a.get("reporting_time") or b["start_time"],
                        "end_time": b["end_time"], "role": a["role"]})
    return out


@api.get("/bookings/{bid}/availability")
async def availability(bid: str, user: dict = Depends(active_user)):
    s = await get_settings()
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    out = []
    for m in await db.team_members.find({"active": True}, {"_id": 0}).sort("name", 1).to_list(1000):
        assigned_here = await db.assignments.find_one({"booking_id": bid, "member_id": m["id"]}, {"_id": 0})
        conf = await member_conflicts(m["id"], b["event_date"], b["start_time"], b["end_time"], s, exclude_booking=bid)
        same_day = await db.assignments.count_documents({"member_id": m["id"], "event_date": b["event_date"], "booking_id": {"$ne": bid}})
        status = "assigned" if assigned_here else ("conflict" if conf else ("booked_same_day" if same_day else "available"))
        if user["role"] != "owner":
            m.pop("default_rates", None)
        out.append({"member": m, "status": status, "conflicts": conf})
    return out


@api.get("/team-availability")
async def team_availability(event_date: str, start: Optional[str] = None, end: Optional[str] = None, user: dict = Depends(active_user)):
    s = await get_settings()
    check_date(event_date, required=True)
    out = []
    for m in await db.team_members.find({"active": True}, {"_id": 0, "default_rates": 0}).sort("name", 1).to_list(1000):
        if start and end:
            busy = await member_conflicts(m["id"], event_date, start, end, s)
        else:
            busy = await member_conflicts(m["id"], event_date, "00:00", "23:59", s)
        out.append({"member": m, "status": "busy" if busy else "available", "bookings": busy})
    return out


class AssignIn(BaseModel):
    member_id: str
    role: str
    rate: Optional[float] = None
    reporting_time: Optional[str] = ""
    instructions: Optional[str] = ""
    notes: Optional[str] = ""


@api.post("/bookings/{bid}/assignments")
async def add_assignment(bid: str, body: AssignIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    if b["status"] in s["inactive_booking_statuses"]:
        err(409, "Cannot assign team to a cancelled booking", "inactive")
    m = await db.team_members.find_one({"id": body.member_id}, {"_id": 0})
    if not m or not m.get("active"):
        err(404, "Team member not found or inactive", "not_found")
    if not body.role:
        err(422, "Select a role", "validation")
    check_time(body.reporting_time, "Reporting time")
    if body.reporting_time and mins(body.reporting_time) >= mins(b["end_time"]):
        err(422, "Reporting time must be before the event end time", "validation")
    rate = body.rate if body.rate is not None else float(m.get("default_rates", {}).get(body.role, 0))
    if rate < 0:
        err(422, "Rate cannot be negative", "validation")
    async with assign_lock:
        if await db.assignments.find_one({"booking_id": bid, "member_id": m["id"]}):
            err(409, f"{m['name']} is already assigned to this event", "duplicate")
        conf = await member_conflicts(m["id"], b["event_date"], body.reporting_time or b["start_time"], b["end_time"], s, exclude_booking=bid)
        if conf:
            c = conf[0]
            err(409, f"{m['name']} is already booked for {c['client_name']} ({c['start_time']}-{c['end_time']}) on {b['event_date']}.",
                "assignment_conflict", conflicts=conf)
        doc = {"id": new_id("asg"), "booking_id": bid, "member_id": m["id"], "member_name": m["name"], "member_phone": m["phone"],
               "role": body.role, "rate": money(rate), "reporting_time": body.reporting_time or "", "instructions": body.instructions,
               "notes": body.notes, "event_date": b["event_date"], "created_at": now_iso()}
        await db.assignments.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Team assigned", f"{m['name']} as {body.role} @ {fmt_money(rate, s)}", booking_id=bid,
                       client_id=b["client_id"], entity_type="assignment")
    return doc


class AssignUpdate(BaseModel):
    role: str
    rate: float
    reporting_time: Optional[str] = ""
    instructions: Optional[str] = ""
    notes: Optional[str] = ""


@api.put("/assignments/{aid}")
async def update_assignment(aid: str, body: AssignUpdate, user: dict = Depends(owner_user)):
    s = await get_settings()
    a = await db.assignments.find_one({"id": aid}, {"_id": 0})
    if not a:
        err(404, "Assignment not found", "not_found")
    b = await db.bookings.find_one({"id": a["booking_id"]}, {"_id": 0})
    check_time(body.reporting_time, "Reporting time")
    if body.rate < 0:
        err(422, "Rate cannot be negative", "validation")
    paid = money(sum(p["amount"] for p in await db.team_payments.find({"assignment_id": aid, "voided": {"$ne": True}}).to_list(1000)))
    if body.rate < paid and not s["allow_team_overpayment"]:
        err(422, f"Rate cannot be below the amount already paid ({fmt_money(paid, s)})", "validation")
    if body.reporting_time:
        conf = await member_conflicts(a["member_id"], b["event_date"], body.reporting_time, b["end_time"], s, exclude_booking=b["id"])
        if conf:
            err(409, f"New reporting time conflicts with {conf[0]['client_name']}", "assignment_conflict")
    await db.assignments.update_one({"id": aid}, {"$set": body.model_dump()})
    await log_activity(user, "Assignment updated", f"{a['member_name']}: rate {fmt_money(a['rate'], s)} → {fmt_money(body.rate, s)}",
                       booking_id=a["booking_id"], client_id=b["client_id"], entity_type="assignment")
    return await db.assignments.find_one({"id": aid}, {"_id": 0})


@api.delete("/assignments/{aid}")
async def delete_assignment(aid: str, user: dict = Depends(owner_user)):
    a = await db.assignments.find_one({"id": aid}, {"_id": 0})
    if not a:
        err(404, "Assignment not found", "not_found")
    if await db.team_payments.count_documents({"assignment_id": aid, "voided": {"$ne": True}}):
        err(409, "Payments are recorded for this assignment. Void them first to keep the ledger consistent.", "has_payments")
    await db.assignments.delete_one({"id": aid})
    await log_activity(user, "Team member removed", f"{a['member_name']} ({a['role']})", booking_id=a["booking_id"], entity_type="assignment")
    return {"ok": True}


# ------------------------------------------------------------------ payments
class PaymentIn(BaseModel):
    amount: float
    date: str
    mode: str
    reference: Optional[str] = ""
    notes: Optional[str] = ""


async def validate_payment(p: PaymentIn, s: dict):
    if p.amount <= 0:
        err(422, "Amount must be greater than zero", "validation")
    check_date(p.date, "Payment date", True)
    if p.date > (date.today() + timedelta(days=1)).isoformat():
        err(422, "Payment date cannot be in the future", "validation")
    if p.mode not in s["payment_modes"]:
        err(422, "Select a payment mode from Settings", "validation")


@api.post("/bookings/{bid}/payments")
async def add_payment(bid: str, p: PaymentIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    await validate_payment(p, s)
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    fin = (await finance_for([b]))[bid]
    if money(fin["received"] + p.amount) > fin["total"] and not s["allow_overpayment"]:
        err(422, f"This exceeds the balance of {fmt_money(fin['balance'], s)}. Overpayment is disabled in Settings.", "overpayment")
    doc = {"id": new_id("pay"), "booking_id": bid, "client_id": b["client_id"], **p.model_dump(), "amount": money(p.amount),
           "voided": False, "created_at": now_iso(), "created_by": user["email"]}
    await db.client_payments.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Payment received", f"{fmt_money(p.amount, s)} via {p.mode}", booking_id=bid, client_id=b["client_id"], entity_type="payment")
    return {"payment": doc, "finance": (await finance_for([b]))[bid]}


class VoidIn(BaseModel):
    reason: str


@api.post("/payments/{pid}/void")
async def void_payment(pid: str, body: VoidIn, user: dict = Depends(owner_user)):
    if not body.reason.strip():
        err(422, "A reason is required to void a payment", "validation")
    p = await db.client_payments.find_one({"id": pid}, {"_id": 0})
    if not p or p.get("voided"):
        err(404, "Payment not found or already voided", "not_found")
    await db.client_payments.update_one({"id": pid}, {"$set": {"voided": True, "void_reason": body.reason, "voided_at": now_iso()}})
    s = await get_settings()
    await log_activity(user, "Payment voided", f"{fmt_money(p['amount'], s)} - {body.reason}", booking_id=p["booking_id"], client_id=p["client_id"], entity_type="payment")
    return {"ok": True}


@api.post("/assignments/{aid}/payments")
async def add_team_payment(aid: str, p: PaymentIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    await validate_payment(p, s)
    a = await db.assignments.find_one({"id": aid}, {"_id": 0})
    if not a:
        err(404, "Assignment not found", "not_found")
    paid = money(sum(x["amount"] for x in await db.team_payments.find({"assignment_id": aid, "voided": {"$ne": True}}).to_list(1000)))
    if money(paid + p.amount) > a["rate"] and not s["allow_team_overpayment"]:
        err(422, f"This exceeds the pending amount of {fmt_money(a['rate'] - paid, s)} for {a['member_name']}.", "overpayment")
    doc = {"id": new_id("tpy"), "assignment_id": aid, "member_id": a["member_id"], "member_name": a["member_name"], "booking_id": a["booking_id"],
           **p.model_dump(), "amount": money(p.amount), "voided": False, "created_at": now_iso()}
    await db.team_payments.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Team payment made", f"{fmt_money(p.amount, s)} to {a['member_name']}", booking_id=a["booking_id"], entity_type="team_payment")
    return doc


@api.post("/team-payments/{pid}/void")
async def void_team_payment(pid: str, body: VoidIn, user: dict = Depends(owner_user)):
    if not body.reason.strip():
        err(422, "A reason is required", "validation")
    p = await db.team_payments.find_one({"id": pid}, {"_id": 0})
    if not p or p.get("voided"):
        err(404, "Payment not found or already voided", "not_found")
    await db.team_payments.update_one({"id": pid}, {"$set": {"voided": True, "void_reason": body.reason, "voided_at": now_iso()}})
    await log_activity(user, "Team payment voided", f"{p['member_name']} - {body.reason}", booking_id=p["booking_id"], entity_type="team_payment")
    return {"ok": True}


# ------------------------------------------------------------------ expenses
class ExpenseIn(BaseModel):
    category: str
    amount: float
    date: str
    notes: Optional[str] = ""


@api.post("/bookings/{bid}/expenses")
async def add_expense(bid: str, e: ExpenseIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    if e.amount <= 0:
        err(422, "Amount must be greater than zero", "validation")
    if e.category not in s["expense_categories"]:
        err(422, "Select a category from Settings", "validation")
    check_date(e.date, "Expense date", True)
    if not await db.bookings.find_one({"id": bid}):
        err(404, "Booking not found", "not_found")
    doc = {"id": new_id("exp"), "booking_id": bid, **e.model_dump(), "amount": money(e.amount), "created_at": now_iso()}
    await db.expenses.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Expense added", f"{e.category} {fmt_money(e.amount, s)}", booking_id=bid, entity_type="expense")
    return doc


@api.delete("/expenses/{eid}")
async def delete_expense(eid: str, user: dict = Depends(owner_user)):
    e = await db.expenses.find_one({"id": eid}, {"_id": 0})
    if not e:
        err(404, "Expense not found", "not_found")
    await db.expenses.delete_one({"id": eid})
    s = await get_settings()
    await log_activity(user, "Expense deleted", f"{e['category']} {fmt_money(e['amount'], s)}", booking_id=e["booking_id"], entity_type="expense")
    return {"ok": True}


# ------------------------------------------------------------------ deliverables & links
class DeliverableIn(BaseModel):
    type: str
    stage: str
    due_date: Optional[str] = ""
    delivered_date: Optional[str] = ""
    notes: Optional[str] = ""


async def validate_deliverable(d: DeliverableIn, s: dict):
    if d.type not in s["deliverable_types"]:
        err(422, "Select a deliverable type from Settings", "validation")
    if d.stage not in s["deliverable_stages"]:
        err(422, "Select a stage from Settings", "validation")
    check_date(d.due_date, "Due date")
    check_date(d.delivered_date, "Delivered date")


@api.post("/bookings/{bid}/deliverables")
async def add_deliverable(bid: str, d: DeliverableIn, user: dict = Depends(active_user)):
    s = await get_settings()
    await validate_deliverable(d, s)
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    doc = {"id": new_id("dlv"), "booking_id": bid, **d.model_dump(), "links": [], "link_history": [], "stage_history": [{"stage": d.stage, "at": now_iso()}],
           "created_at": now_iso()}
    await db.deliverables.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Deliverable added", f"{d.type} ({d.stage})", booking_id=bid, client_id=b["client_id"], entity_type="deliverable")
    return doc


@api.put("/deliverables/{did}")
async def update_deliverable(did: str, d: DeliverableIn, user: dict = Depends(active_user)):
    s = await get_settings()
    await validate_deliverable(d, s)
    old = await db.deliverables.find_one({"id": did}, {"_id": 0})
    if not old:
        err(404, "Deliverable not found", "not_found")
    ops: Dict[str, Any] = {"$set": d.model_dump()}
    if old["stage"] != d.stage:
        ops["$push"] = {"stage_history": {"stage": d.stage, "at": now_iso(), "by": user["email"]}}
        if d.stage == s["deliverable_final_stage"] and not d.delivered_date:
            ops["$set"]["delivered_date"] = date.today().isoformat()
        await log_activity(user, "Deliverable stage", f"{old['type']}: {old['stage']} → {d.stage}", booking_id=old["booking_id"], entity_type="deliverable")
    await db.deliverables.update_one({"id": did}, ops)
    return await db.deliverables.find_one({"id": did}, {"_id": 0})


@api.delete("/deliverables/{did}")
async def delete_deliverable(did: str, user: dict = Depends(owner_user)):
    old = await db.deliverables.find_one({"id": did}, {"_id": 0})
    if not old:
        err(404, "Deliverable not found", "not_found")
    await db.deliverables.delete_one({"id": did})
    await log_activity(user, "Deliverable removed", old["type"], booking_id=old["booking_id"], entity_type="deliverable")
    return {"ok": True}


class LinkIn(BaseModel):
    label: str
    url: str
    shared_date: Optional[str] = ""
    expiry_date: Optional[str] = ""
    notes: Optional[str] = ""


def validate_link(l: LinkIn):
    if not l.label.strip():
        err(422, "Link name is required", "validation")
    if not URL_RE.match(l.url.strip()):
        err(422, "Enter a full link starting with https:// (e.g. a Google Drive share link)", "invalid_url")
    check_date(l.shared_date, "Shared date")
    check_date(l.expiry_date, "Expiry date")


@api.post("/deliverables/{did}/links")
async def add_link(did: str, l: LinkIn, user: dict = Depends(active_user)):
    validate_link(l)
    d = await db.deliverables.find_one({"id": did}, {"_id": 0})
    if not d:
        err(404, "Deliverable not found", "not_found")
    link = {"id": new_id("lnk"), **l.model_dump(), "url": l.url.strip(), "created_at": now_iso(), "by": user["email"]}
    await db.deliverables.update_one({"id": did}, {"$push": {"links": link, "link_history": {**link, "action": "added", "at": now_iso()}}})
    await log_activity(user, "Delivery link added", f"{l.label}: {l.url}", booking_id=d["booking_id"], entity_type="link")
    return link


@api.put("/deliverables/{did}/links/{lid}")
async def update_link(did: str, lid: str, l: LinkIn, user: dict = Depends(active_user)):
    validate_link(l)
    d = await db.deliverables.find_one({"id": did}, {"_id": 0})
    old = next((x for x in (d or {}).get("links", []) if x["id"] == lid), None)
    if not old:
        err(404, "Link not found", "not_found")
    new = {**old, **l.model_dump(), "url": l.url.strip(), "updated_at": now_iso()}
    await db.deliverables.update_one({"id": did, "links.id": lid}, {"$set": {"links.$": new},
                                     "$push": {"link_history": {**old, "action": "replaced", "at": now_iso(), "by": user["email"]}}})
    await log_activity(user, "Delivery link updated", f"{old['url']} → {new['url']}", booking_id=d["booking_id"], entity_type="link")
    return new


@api.delete("/deliverables/{did}/links/{lid}")
async def delete_link(did: str, lid: str, user: dict = Depends(active_user)):
    d = await db.deliverables.find_one({"id": did}, {"_id": 0})
    old = next((x for x in (d or {}).get("links", []) if x["id"] == lid), None)
    if not old:
        err(404, "Link not found", "not_found")
    await db.deliverables.update_one({"id": did}, {"$pull": {"links": {"id": lid}},
                                     "$push": {"link_history": {**old, "action": "removed", "at": now_iso(), "by": user["email"]}}})
    await log_activity(user, "Delivery link removed", old["label"], booking_id=d["booking_id"], entity_type="link")
    return {"ok": True}


# ------------------------------------------------------------------ messages
class SafeDict(dict):
    def __missing__(self, k):
        return "{" + k + "}"


class MessageIn(BaseModel):
    kind: str
    booking_id: Optional[str] = None
    quotation_id: Optional[str] = None
    payment_id: Optional[str] = None
    assignment_id: Optional[str] = None
    deliverable_ids: Optional[List[str]] = None


def fdate(d: Optional[str]) -> str:
    if not d:
        return "-"
    try:
        return date.fromisoformat(d).strftime("%d %b %Y")
    except ValueError:
        return d


def ftime(t: Optional[str]) -> str:
    if not t:
        return "-"
    h, m = map(int, t.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


@api.post("/messages/render")
async def render_message(body: MessageIn, user: dict = Depends(active_user)):
    s = await get_settings()
    tpl = s["templates"].get(body.kind)
    if tpl is None:
        err(422, "Unknown message template", "validation")
    if user["role"] != "owner" and body.kind != "delivery":
        err(403, "Only the owner can send this message", "forbidden")
    v: Dict[str, Any] = {"studio_name": s["studio_name"], "studio_phone": s["phone"]}
    phone = ""
    if body.quotation_id:
        q = await db.quotations.find_one({"id": body.quotation_id}, {"_id": 0})
        if not q:
            err(404, "Quotation not found", "not_found")
        v.update(client_name=q["client_name"], quote_number=q["number"], event_type=q["event_type"], event_date=fdate(q["event_date"]),
                 venue=q.get("venue") or "venue to be confirmed", start_time=ftime(q.get("start_time")), end_time=ftime(q.get("end_time")),
                 total=fmt_money(q["total"], s), valid_until=fdate(q["valid_until"]),
                 services="\n".join(f"• {i['description']} x{i['quantity']:g}" for i in q["items"]))
        phone = q["client_phone"]
    if body.booking_id:
        b = await db.bookings.find_one({"id": body.booking_id}, {"_id": 0})
        if not b:
            err(404, "Booking not found", "not_found")
        fin = (await finance_for([b]))[b["id"]]
        asg = await db.assignments.find({"booking_id": b["id"]}, {"_id": 0}).to_list(100)
        services = [f"• {i['description']} x{i['quantity']:g}" for i in b.get("items", [])]
        if asg:
            services.append("Team: " + ", ".join(f"{a['role']}" for a in asg))
        v.update(client_name=b["client_name"], event_type=b["event_type"], event_date=fdate(b["event_date"]), venue=b.get("venue") or "venue to be confirmed",
                 start_time=ftime(b["start_time"]), end_time=ftime(b["end_time"]), total=fmt_money(fin["total"], s),
                 received=fmt_money(fin["received"], s), balance=fmt_money(fin["balance"], s), services="\n".join(services) or "-")
        phone = b["client_phone"]
        if body.payment_id:
            p = await db.client_payments.find_one({"id": body.payment_id, "booking_id": b["id"]}, {"_id": 0})
            if not p:
                err(404, "Payment not found", "not_found")
            # cumulative as of this transaction (inclusive), so older receipts stay accurate
            pays = await db.client_payments.find({"booking_id": b["id"], "voided": {"$ne": True}}, {"_id": 0}).to_list(1000)
            upto = [x for x in pays if (x["date"], x["created_at"]) <= (p["date"], p["created_at"])]
            rec = money(sum(x["amount"] for x in upto))
            v.update(amount=fmt_money(p["amount"], s), mode=p["mode"], payment_date=fdate(p["date"]),
                     received=fmt_money(rec, s), balance=fmt_money(fin["total"] - rec, s))
        if body.kind == "delivery":
            f: Dict[str, Any] = {"booking_id": b["id"]}
            if body.deliverable_ids:
                f["id"] = {"$in": body.deliverable_ids}
            dl = await db.deliverables.find(f, {"_id": 0}).to_list(100)
            lines = [(l['label'] if l['label'].strip().lower() == d['type'].lower() else f"{d['type']} - {l['label']}") + f": {l['url']}" + (f" (valid till {fdate(l['expiry_date'])})" if l.get("expiry_date") else "")
                     for d in dl for l in d.get("links", [])]
            if not lines:
                err(422, "Add at least one delivery link first", "no_links")
            v["links"] = "\n".join(lines)
    if body.assignment_id:
        a = await db.assignments.find_one({"id": body.assignment_id}, {"_id": 0})
        if not a:
            err(404, "Assignment not found", "not_found")
        v.update(member_name=a["member_name"], role=a["role"], instructions=a.get("instructions") or "-",
                 reporting_time=ftime(a.get("reporting_time") or (await db.bookings.find_one({"id": a["booking_id"]}))["start_time"]))
        phone = a["member_phone"]
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 10 and s.get("default_country_code"):
        digits = re.sub(r"\D", "", s["default_country_code"]) + digits
    return {"text": tpl.format_map(SafeDict(v)), "phone": digits}


class MessageLog(BaseModel):
    kind: str
    status: str  # opened | confirmed_sent | share_sheet
    booking_id: Optional[str] = None
    quotation_id: Optional[str] = None
    assignment_id: Optional[str] = None
    recipient: Optional[str] = ""


@api.post("/messages/log")
async def log_message(body: MessageLog, user: dict = Depends(active_user)):
    label = {"opened": "WhatsApp opened (not confirmed)", "confirmed_sent": "WhatsApp sent (confirmed by user)",
             "share_sheet": "Shared via share sheet"}.get(body.status, body.status)
    cid = None
    if body.booking_id:
        b = await db.bookings.find_one({"id": body.booking_id}, {"_id": 0, "client_id": 1})
        cid = (b or {}).get("client_id")
    if body.quotation_id:
        q = await db.quotations.find_one({"id": body.quotation_id}, {"_id": 0, "client_id": 1})
        cid = (q or {}).get("client_id")
        if body.status == "confirmed_sent":
            s = await get_settings()
            qq = await db.quotations.find_one({"id": body.quotation_id}, {"_id": 0})
            if qq and qq["status"] == s["quote_draft_status"]:
                await db.quotations.update_one({"id": body.quotation_id}, {"$set": {"status": s["quote_sent_status"], "sent_at": now_iso()}})
    await log_activity(user, f"{body.kind.replace('_', ' ').title()} message", f"{label} → {body.recipient}", booking_id=body.booking_id,
                       quotation_id=body.quotation_id, client_id=cid, entity_type="message")
    return {"ok": True}


# ------------------------------------------------------------------ dashboard, reminders, reports
@api.get("/dashboard")
async def dashboard(user: dict = Depends(active_user)):
    s = await get_settings()
    owner = user["role"] == "owner"
    today = date.today().isoformat()
    week = (date.today() + timedelta(days=14)).isoformat()
    inactive = s["inactive_booking_statuses"]
    up = await db.bookings.find({"event_date": {"$gte": today, "$lte": week}, "status": {"$nin": inactive}}, {"_id": 0}).sort(
        [("event_date", 1), ("start_time", 1)]).to_list(200)
    up = await enrich_bookings(up, owner)
    lead0 = s["lead_statuses"][:2]
    out = {"today": [b for b in up if b["event_date"] == today], "upcoming": [b for b in up if b["event_date"] > today][:10],
           "new_clients": await db.clients.find({"status": {"$in": lead0}, "archived": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).to_list(10),
           "missing_team": [b for b in up if not b["team"]],
           "incomplete_prep": [b for b in up if b["prep_total"] and b["prep_done"] < b["prep_total"]],
           "confirmed_upcoming": await db.bookings.count_documents({"event_date": {"$gte": today}, "status": {"$in": s["capacity_statuses"]}}),
           "capacity_today": await capacity_state(today, s)}
    avail = []
    for m in await db.team_members.find({"active": True}, {"_id": 0, "default_rates": 0}).to_list(500):
        busy = await member_conflicts(m["id"], today, "00:00", "23:59", s)
        avail.append({"id": m["id"], "name": m["name"], "roles": m["roles"], "busy": bool(busy)})
    out["team_today"] = avail
    past = await db.bookings.find({"event_date": {"$lt": today}, "status": {"$nin": inactive}}, {"_id": 0, "id": 1, "client_name": 1, "event_type": 1, "event_date": 1}).to_list(2000)
    dls = await db.deliverables.find({"booking_id": {"$in": [b["id"] for b in past]}}, {"_id": 0, "booking_id": 1, "stage": 1}).to_list(5000)
    out["pending_delivery"] = [b for b in past if not any(d["booking_id"] == b["id"] for d in dls) or
                               any(d["booking_id"] == b["id"] and d["stage"] != s["deliverable_final_stage"] for d in dls)][:10]
    if owner:
        out["quotes_awaiting"] = await db.quotations.find({"status": s["quote_sent_status"], "booking_id": None}, {"_id": 0, "revisions": 0}).sort("created_at", -1).to_list(10)
        allb = await db.bookings.find({"status": {"$nin": inactive}}, {"_id": 0}).to_list(5000)
        fin = await finance_for(allb)
        month = today[:7]
        pays = await db.client_payments.find({"voided": {"$ne": True}, "date": {"$regex": f"^{month}"}}, {"_id": 0, "amount": 1}).to_list(10000)
        out["money"] = {"received_this_month": money(sum(p["amount"] for p in pays)),
                        "client_pending": money(sum(f["balance"] for f in fin.values())),
                        "team_due": money(sum(f["team_pending"] for f in fin.values())),
                        "received_total": money(sum(f["received"] for f in fin.values()))}
    return out


@api.get("/reminders")
async def reminders(user: dict = Depends(active_user)):
    s = await get_settings()
    r = s["reminders"]
    owner = user["role"] == "owner"
    today = date.today()
    out = []
    if not r.get("enabled"):
        return {"enabled": False, "notify_time": r["notify_time"], "items": []}
    inactive = s["inactive_booking_statuses"]
    horizon = (today + timedelta(days=max(int(r["missing_team_days_before"]), int(r["event_days_before"]), int(r["payment_due_days_before"]), int(r["prep_days_before"])))).isoformat()
    up = await enrich_bookings(await db.bookings.find({"event_date": {"$gte": today.isoformat(), "$lte": horizon}, "status": {"$nin": inactive}}, {"_id": 0}).to_list(500), owner)

    def add(kind, title, body, when: date, **ref):
        out.append({"id": f"{kind}-{ref.get('booking_id') or ref.get('quotation_id')}", "kind": kind, "title": title, "body": body,
                    "trigger_date": max(when, today).isoformat(), **ref})
    for b in up:
        d = date.fromisoformat(b["event_date"])
        days = (d - today).days
        label = f"{b['client_name']} · {b['event_type']} on {fdate(b['event_date'])}"
        if days <= int(r["event_days_before"]):
            add("event", "Upcoming event", f"{label} at {ftime(b['start_time'])}, {b.get('venue') or ''}", d - timedelta(days=int(r["event_days_before"])), booking_id=b["id"])
        if days <= int(r["missing_team_days_before"]) and not b["team"]:
            add("missing_team", "No team assigned", label, d - timedelta(days=int(r["missing_team_days_before"])), booking_id=b["id"])
        if days <= int(r["prep_days_before"]) and b["prep_done"] < b["prep_total"]:
            add("prep", "Preparation incomplete", f"{label}: {b['prep_done']}/{b['prep_total']} done", d - timedelta(days=int(r["prep_days_before"])), booking_id=b["id"])
        if owner and days <= int(r["payment_due_days_before"]) and b["finance"]["balance"] > 0:
            add("client_payment", "Client payment due", f"{label}: balance {fmt_money(b['finance']['balance'], s)}", d - timedelta(days=int(r["payment_due_days_before"])), booking_id=b["id"])
    past = await db.bookings.find({"event_date": {"$lt": today.isoformat()}, "status": {"$nin": inactive}}, {"_id": 0}).to_list(2000)
    if past:
        fin = await finance_for(past) if owner else {}
        dls = await db.deliverables.find({"booking_id": {"$in": [b["id"] for b in past]}}, {"_id": 0}).to_list(5000)
        for b in past:
            d = date.fromisoformat(b["event_date"])
            label = f"{b['client_name']} · {b['event_type']} ({fdate(b['event_date'])})"
            if owner and fin[b["id"]]["team_pending"] > 0 and (today - d).days >= int(r["team_payment_after_days"]):
                add("team_payment", "Team payment pending", f"{label}: {fmt_money(fin[b['id']]['team_pending'], s)} due to team", d + timedelta(days=int(r["team_payment_after_days"])), booking_id=b["id"])
            if owner and fin[b["id"]]["balance"] > 0:
                add("client_payment", "Client balance pending", f"{label}: {fmt_money(fin[b['id']]['balance'], s)}", today, booking_id=b["id"])
            mine = [x for x in dls if x["booking_id"] == b["id"]]
            for x in mine:
                if x["stage"] != s["deliverable_final_stage"] and x.get("due_date") and x["due_date"] <= (today + timedelta(days=2)).isoformat():
                    add("delivery", f"{x['type']} due", f"{label}: stage '{x['stage']}', due {fdate(x['due_date'])}", date.fromisoformat(x["due_date"]) - timedelta(days=2), booking_id=b["id"])
            deadline = d + timedelta(days=int(r["delivery_deadline_days"]))
            if (not mine or any(x["stage"] != s["deliverable_final_stage"] for x in mine)) and (deadline - today).days <= 3:
                add("delivery", "Delivery deadline", f"{label}: deliver by {fdate(deadline.isoformat())}", deadline - timedelta(days=3), booking_id=b["id"])
    if owner:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(r["quote_followup_days"]))).isoformat()
        for q in await db.quotations.find({"status": s["quote_sent_status"], "booking_id": None, "updated_at": {"$lte": cutoff}}, {"_id": 0, "revisions": 0}).to_list(200):
            add("quote_followup", "Follow up quotation", f"{q['number']} · {q['client_name']} ({fmt_money(q['total'], s)})", today, quotation_id=q["id"])
    out.sort(key=lambda x: x["trigger_date"])
    return {"enabled": True, "notify_time": r["notify_time"], "items": out}


@api.get("/reports")
async def reports(start: str, end: str, event_type: str = "", user: dict = Depends(owner_user)):
    check_date(start, "From", True)
    check_date(end, "To", True)
    if start > end:
        err(422, "'From' date must be before 'To' date", "validation")
    s = await get_settings()
    f: Dict[str, Any] = {"event_date": {"$gte": start, "$lte": end}}
    if event_type:
        f["event_type"] = event_type
    bks = await db.bookings.find(f, {"_id": 0}).sort("event_date", 1).to_list(5000)
    fin = await finance_for(bks)
    inactive = s["inactive_booking_statuses"]
    active = [b for b in bks if b["status"] not in inactive]

    def group(key):
        g: Dict[str, int] = {}
        for b in bks:
            g[key(b)] = g.get(key(b), 0) + 1
        return [{"label": k, "count": v} for k, v in sorted(g.items())]
    af = [fin[b["id"]] for b in active]
    quotes = await db.quotations.find({"created_at": {"$gte": start, "$lte": end + "T23:59:59"}}, {"_id": 0, "total": 1, "status": 1}).to_list(5000)
    pays = await db.client_payments.find({"voided": {"$ne": True}, "date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1}).to_list(10000)
    tpays = await db.team_payments.find({"voided": {"$ne": True}, "date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1}).to_list(10000)
    exps = await db.expenses.find({"date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1, "category": 1}).to_list(10000)
    exp_cat: Dict[str, float] = {}
    for e in exps:
        exp_cat[e["category"]] = money(exp_cat.get(e["category"], 0) + e["amount"])
    asg = await db.assignments.find({"booking_id": {"$in": [b["id"] for b in active]}}, {"_id": 0}).to_list(10000)
    tps_all = await db.team_payments.find({"assignment_id": {"$in": [a["id"] for a in asg]}, "voided": {"$ne": True}}, {"_id": 0}).to_list(10000)
    team: Dict[str, dict] = {}
    for a in asg:
        t = team.setdefault(a["member_id"], {"name": a["member_name"], "assignments": 0, "payable": 0.0, "paid": 0.0})
        t["assignments"] += 1
        t["payable"] = money(t["payable"] + a["rate"])
        t["paid"] = money(t["paid"] + sum(p["amount"] for p in tps_all if p["assignment_id"] == a["id"]))
    for t in team.values():
        t["pending"] = money(t["payable"] - t["paid"])
    clients: Dict[str, dict] = {}
    for b in active:
        c = clients.setdefault(b["client_id"], {"name": b["client_name"], "bookings": 0, "contracted": 0.0, "received": 0.0})
        c["bookings"] += 1
        c["contracted"] = money(c["contracted"] + fin[b["id"]]["total"])
        c["received"] = money(c["received"] + fin[b["id"]]["received"])
    for c in clients.values():
        c["balance"] = money(c["contracted"] - c["received"])
    return {
        "range": {"start": start, "end": end},
        "bookings": {"total": len(bks), "active": len(active), "cancelled": len(bks) - len(active),
                     "by_month": group(lambda b: b["event_date"][:7]), "by_event_type": group(lambda b: b["event_type"]),
                     "by_status": group(lambda b: b["status"]), "by_day": group(lambda b: b["event_date"]),
                     "list": [{"date": b["event_date"], "client": b["client_name"], "event_type": b["event_type"], "status": b["status"],
                               "total": fin[b["id"]]["total"], "received": fin[b["id"]]["received"], "profit": fin[b["id"]]["estimated_profit"]} for b in bks]},
        "accrual": {"quotation_total": money(sum(q["total"] for q in quotes)), "quotation_count": len(quotes),
                    "contract_total": money(sum(x["total"] for x in af)), "client_received": money(sum(x["received"] for x in af)),
                    "client_pending": money(sum(x["balance"] for x in af)), "team_payable": money(sum(x["team_cost"] for x in af)),
                    "team_paid": money(sum(x["team_paid"] for x in af)), "team_pending": money(sum(x["team_pending"] for x in af)),
                    "expenses": money(sum(x["expenses"] for x in af)), "estimated_profit": money(sum(x["estimated_profit"] for x in af))},
        "cash": {"money_in": money(sum(p["amount"] for p in pays)), "team_paid_out": money(sum(p["amount"] for p in tpays)),
                 "expenses_out": money(sum(e["amount"] for e in exps)),
                 "net": money(sum(p["amount"] for p in pays) - sum(p["amount"] for p in tpays) - sum(e["amount"] for e in exps)),
                 "expenses_by_category": [{"label": k, "amount": v} for k, v in exp_cat.items()]},
        "team": sorted(team.values(), key=lambda t: -t["payable"]),
        "clients": sorted(clients.values(), key=lambda c: -c["contracted"]),
    }


@api.get("/backup")
async def backup(user: dict = Depends(owner_user)):
    out = {"exported_at": now_iso(), "app": "ShutterFlow", "settings": await get_settings()}
    for c in ("clients", "quotations", "bookings", "assignments", "team_members", "client_payments", "team_payments", "expenses", "deliverables", "activities"):
        out[c] = await db[c].find({}, {"_id": 0}).to_list(100000)
    await log_activity(user, "Backup exported", entity_type="backup")
    return out


@api.get("/users")
async def list_users(user: dict = Depends(owner_user)):
    return await db.users.find({}, {"_id": 0}).to_list(500)


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(HTTPException)
async def http_exc(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"detail": detail})


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


async def ensure_indexes():
    for coll, models in INDEXES.items():
        for m in models:
            try:
                await db[coll].create_indexes([m])
            except Exception as exc:  # never block boot on an index
                logger.error("ensure_indexes(%s.%s): %s", coll, m.document["name"], exc)


async def purge_expired_sessions():
    """Postgres has no TTL index, so expired sessions are deleted here (hourly)."""
    t = db.user_sessions.table
    while True:
        try:
            await db.execute(f"DELETE FROM {t} WHERE (doc->'expires_at'->>'__dt__')::timestamptz < now()")
        except Exception as exc:
            logger.error("purge_expired_sessions: %s", exc)
        await asyncio.sleep(3600)


@app.on_event("startup")
async def startup():
    await db.connect()
    for coll in INDEXES.keys() | {"users", "user_sessions", "clients", "quotations", "bookings", "assignments", "team_members",
                                   "client_payments", "team_payments", "expenses", "deliverables", "activities", "settings", "counters"}:
        await db[coll].ensure_table()
    app.state.index_task = asyncio.create_task(ensure_indexes())
    app.state.purge_task = asyncio.create_task(purge_expired_sessions())


@app.on_event("shutdown")
async def shutdown():
    for name in ("index_task", "purge_task"):
        task = getattr(app.state, name)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await db.close()
