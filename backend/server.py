"""ShutterFlow API — photography business management backend.

All business configuration lives in the single `settings` document (editable
from the app). Monetary values are stored as floats rounded to 2 decimals.
Dates are stored as "YYYY-MM-DD" strings, times as "HH:MM" (studio local time).
"""
import asyncio
import copy
import time
import logging
import os
import re
import secrets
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

import pg
from pg import ReturnDocument

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

db = pg.db  # Supabase Postgres (schema "shutterflow"), see pg.py
logger = logging.getLogger("shutterflow")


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
    "sub_events": {
        "Wedding": ["Roka", "Engagement / Ring Ceremony", "Haldi", "Mehendi", "Sangeet", "Cocktail Party", "Baraat", "Wedding Ceremony",
                    "Reception", "Vidaai", "Nikah", "Sakharpuda", "Kelvan"],
        "Pre-Wedding": ["Outdoor Shoot", "Studio Shoot", "Save the Date Video"],
        "Engagement": ["Ring Ceremony", "Cocktail Party", "Sangeet"],
        "Birthday": ["Cake Cutting", "Party / Dinner", "Photoshoot"],
        "Corporate": ["Conference", "Product Launch", "Award Function", "Team Outing"],
        "Maternity": ["Indoor Shoot", "Outdoor Shoot", "Godh Bharai"],
        "Baby Shoot": ["Newborn", "Naamkaran", "Mundan", "Cake Smash"]},
    "photographer_roles": ["Candid Photographer", "Traditional Photographer"],  # older setting, no longer used (see crew_roles)
    "crew_roles": ["Candid Photographer", "Traditional Photographer", "Cinematographer", "Traditional Videographer", "Drone Operator"],
    "crew_rates": {"Candid Photographer": 7500, "Traditional Photographer": 7500, "Cinematographer": 7500, "Traditional Videographer": 7500, "Drone Operator": 7500},
    "addon_services": ["Photo Editing", "Album", "Live Streaming", "Frame"],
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
        "team_assignment": "Hi {member_name},\nYou are assigned for {client_name}'s {event_type}:\n{schedule}\nInstructions: {instructions}\n- {studio_name}",
    },
}
SETTING_LIST_KEYS = ["capacity_statuses", "booking_statuses", "inactive_booking_statuses", "lead_statuses", "event_types",
                     "team_roles", "payment_modes", "quote_statuses", "deliverable_types", "deliverable_stages",
                     "expense_categories", "staff_emails", "photographer_roles", "crew_roles", "addon_services"]

app = FastAPI()
api = APIRouter(prefix="/api")
OLD_TEAM_TEMPLATE = "Hi {member_name},\nYou are assigned as {role} for {client_name}'s {event_type}.\nDate: {event_date}\nReporting: {reporting_time}\nEvent: {start_time} - {end_time}\nVenue: {venue}\nInstructions: {instructions}\n- {studio_name}"
capacity_lock = asyncio.Lock()  # single-process server: serialises capacity & assignment checks with the write
assign_lock = capacity_lock  # one scheduling lock: reschedules and new assignments can't interleave
payment_lock = asyncio.Lock()  # balance check + insert of a payment happen atomically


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


_SETTINGS_CACHE: Dict[str, Any] = {"at": 0.0, "v": None}
_SESSION_CACHE: Dict[str, Any] = {}
CACHE_SECONDS = 20  # short cache: the database is remote, every query is a network round trip


async def get_settings() -> Dict[str, Any]:
    if _SETTINGS_CACHE["v"] is not None and time.monotonic() - _SETTINGS_CACHE["at"] < CACHE_SECONDS:
        return copy.deepcopy(_SETTINGS_CACHE["v"])
    doc = await db.settings.find_one({"key": "main"}, {"_id": 0})
    merged = {**DEFAULT_SETTINGS, **((doc or {}).get("data") or {})}
    merged["templates"] = {**DEFAULT_SETTINGS["templates"], **(merged.get("templates") or {})}
    merged["reminders"] = {**DEFAULT_SETTINGS["reminders"], **(merged.get("reminders") or {})}
    # the roles used to split an event's photographers (candid, traditional) can always be assigned to team members
    merged["team_roles"] = list(dict.fromkeys([*merged["team_roles"], *merged["crew_roles"], *merged["photographer_roles"]]))
    rates = merged.get("crew_rates") or {}  # tentative rate per crew member, per role (a role without a rate gets the usual 7500)
    merged["crew_rates"] = {r: float(rates.get(r, 7500)) for r in merged["crew_roles"]}
    _SETTINGS_CACHE.update(at=time.monotonic(), v=merged)
    return copy.deepcopy(merged)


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
    hit = _SESSION_CACHE.get(token)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return dict(hit[1])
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
    _SESSION_CACHE[token] = (time.monotonic(), dict(user))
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
    access_token: str  # Supabase access token obtained after "Continue with Google"


@api.post("/auth/session")
async def auth_session(body: SessionIn):
    """Verify the Google sign-in through Supabase Auth, then open an app session.

    The app sends the access token it got from Supabase (Google provider). We ask Supabase who
    that token belongs to; no JWT secret is needed on our side, only SUPABASE_URL + SUPABASE_ANON_KEY.
    """
    supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "")
    if not supabase_url or not anon_key:
        err(500, "Sign-in is not configured on the server (SUPABASE_URL / SUPABASE_ANON_KEY missing).", "config")
    try:
        async with httpx.AsyncClient(timeout=15) as hc:
            r = await hc.get(f"{supabase_url}/auth/v1/user",
                             headers={"Authorization": f"Bearer {body.access_token}", "apikey": anon_key})
    except httpx.HTTPError:
        err(502, "Sign-in service unreachable. Please retry.", "network")
    if r.status_code != 200:
        err(401, "Sign-in failed or expired. Please try again.", "auth")
    data = r.json()
    email = (data.get("email") or "").lower()
    if not email:
        err(401, "Your Google account did not share an email address.", "auth")
    meta = data.get("user_metadata") or {}
    name = meta.get("full_name") or meta.get("name") or email.split("@")[0]
    picture = meta.get("avatar_url") or meta.get("picture")
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    role = await resolve_role(email, existing)
    if existing:
        await db.users.update_one({"email": email}, {"$set": {"name": name, "picture": picture, "role": role}})
        user_id = existing["user_id"]
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        await db.users.insert_one({"user_id": user_id, "email": email, "name": name, "picture": picture,
                                   "role": role, "created_at": now_iso()})
    token = secrets.token_urlsafe(32)  # our own app session token (stored in user_sessions)
    await db.user_sessions.delete_many({"expires_at": {"$lt": datetime.now(timezone.utc)}})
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
            _SESSION_CACHE.clear()
    return user


@api.post("/auth/logout")
async def auth_logout(request: Request):
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        await db.user_sessions.delete_one({"session_token": auth[7:]})
        _SESSION_CACHE.pop(auth[7:], None)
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
    se = s.get("sub_events")
    if not isinstance(se, dict) or not all(isinstance(k, str) and isinstance(v, list) and all(isinstance(x, str) for x in v) for k, v in se.items()):
        err(422, "sub_events must list the sub-event names for each event type", "validation")
    s["sub_events"] = {k.strip(): [x.strip() for x in v if x.strip()] for k, v in se.items() if k.strip()}
    if not s["crew_roles"]:
        err(422, "crew_roles cannot be empty", "validation")
    try:
        s["crew_rates"] = {str(k): money(float(v)) for k, v in (s.get("crew_rates") or {}).items()}
    except (TypeError, ValueError):
        err(422, "Crew rates must be numbers", "validation")
    if any(v < 0 for v in s["crew_rates"].values()):
        err(422, "Crew rates cannot be negative", "validation")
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
    _SETTINGS_CACHE["v"] = None
    _SESSION_CACHE.clear()
    await log_activity(user, "Settings updated", ", ".join(body.keys()), entity_type="settings")
    return s


# ------------------------------------------------------------------ events (sub-events of a client)
class RoleCount(BaseModel):
    role: str
    count: int


class EventIn(BaseModel):
    id: Optional[str] = None
    event_type: str
    sub_event: str  # picked from Settings > sub_events, or typed by hand ("Other")
    event_date: str
    start_time: str
    end_time: str
    venue: Optional[str] = ""
    notes: Optional[str] = ""
    photographers_needed: int = 0  # per event: Haldi may need 2, Sangeet 5
    roles: Optional[List[RoleCount]] = None  # None = keep what is stored (the split is normally made in the quotation)


EVENT_FIELDS = ("event_type", "sub_event", "event_date", "start_time", "end_time", "venue", "notes", "photographers_needed", "roles")


def ev_label(e: dict) -> str:
    return e.get("sub_event") or e.get("event_type") or "Event"


def check_crew(roles: List[Any], s: dict, label: str) -> tuple:
    """Crew of one event: how many of each role (candid, traditional, cinematographer, videographer, drone ...). Returns (list, total)."""
    out: Dict[str, int] = {}
    for r in roles:
        r = r if isinstance(r, dict) else r.model_dump()
        name, cnt = (r.get("role") or "").strip(), int(r.get("count") or 0)
        if name not in s["crew_roles"] and name not in s["photographer_roles"]:
            err(422, f"{label}: '{name}' is not a crew role (see Settings)", "validation")
        if cnt < 0 or cnt > 50:
            err(422, f"{label}: {name} count must be between 0 and 50", "validation")
        if cnt:
            out[name] = out.get(name, 0) + cnt
    return [{"role": k, "count": v} for k, v in out.items()], sum(out.values())


def clean_event(e: EventIn, s: dict, old: Optional[dict] = None) -> dict:
    """Validate one event and return the fields that are stored."""
    et, sub = (e.event_type or "").strip(), (e.sub_event or "").strip()
    if not et:
        err(422, "Choose the event type", "validation")
    if not sub and not (old is not None and not (old.get("sub_event") or "").strip()):  # events from before sub-events may stay unnamed
        err(422, "Choose the event, or type its name under Other", "validation")
    if len(sub) > 80:
        err(422, "Event name is too long (max 80 characters)", "validation")
    check_date(e.event_date, f"{sub}: date", required=True)
    check_time(e.start_time, f"{sub}: start time", True)
    check_time(e.end_time, f"{sub}: end time", True)
    if mins(e.end_time) <= mins(e.start_time):
        err(422, f"{sub}: end time must be after start time", "validation")
    if e.roles is not None:
        roles, needed = check_crew(e.roles, s, sub)
    elif old is not None and old.get("roles"):
        roles, needed = old["roles"], sum(r["count"] for r in old["roles"])  # no crew sent: keep what is stored
    else:
        roles, needed = [], e.photographers_needed  # older apps send only a total
    if not 0 <= needed <= 200:
        err(422, f"{sub}: crew count must be between 0 and 200", "validation")
    return {"event_type": et, "sub_event": sub, "event_date": e.event_date, "start_time": e.start_time, "end_time": e.end_time,
            "venue": (e.venue or "").strip(), "notes": (e.notes or "").strip(), "photographers_needed": needed, "roles": roles}


def find_overlaps(events: List[dict]) -> List[str]:
    out = []
    timed = [e for e in events if e.get("start_time") and e.get("end_time")]
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            if a["event_date"] == b["event_date"] and mins(a["start_time"]) < mins(b["end_time"]) and mins(b["start_time"]) < mins(a["end_time"]):
                out.append(f"{ev_label(a)} ({a['start_time']}-{a['end_time']}) overlaps {ev_label(b)} "
                           f"({b['start_time']}-{b['end_time']}) on {fdate(a['event_date'])}")
    return out


def overlap_guard(events: List[dict], confirmed: bool):
    overlaps = find_overlaps(events)
    if overlaps and not confirmed:
        err(409, "Some events overlap in time: " + "; ".join(overlaps) + ". Continue anyway?", "event_overlap", overlaps=overlaps)


def summarize_events(events: List[dict]) -> dict:
    """Booking / client summary fields (kept so lists, search and the calendar keep working): first day + all types and venues."""
    evs = sorted(events, key=lambda e: (e["event_date"], e.get("start_time") or "99:99"))
    first = evs[0]
    day = [e for e in evs if e["event_date"] == first["event_date"]]
    starts = [e["start_time"] for e in day if e.get("start_time")]
    ends = [e["end_time"] for e in day if e.get("end_time")]
    types: List[str] = []
    venues: List[str] = []
    for e in evs:
        if e.get("event_type") and e["event_type"] not in types:
            types.append(e["event_type"])
        if e.get("venue") and e["venue"] not in venues:
            venues.append(e["venue"])
    return {"event_type": " + ".join(types), "event_date": first["event_date"],
            "start_time": min(starts, key=mins) if starts else "", "end_time": max(ends, key=mins) if ends else "",
            "venue": " / ".join(venues)}


async def client_events(client_id: str, unbooked: bool = False) -> List[dict]:
    f: Dict[str, Any] = {"client_id": client_id}
    if unbooked:
        f["booking_id"] = None
    return await db.client_events.find(f, {"_id": 0}).sort([("event_date", 1), ("start_time", 1)]).to_list(500)


async def booking_events_of(bid: str) -> List[dict]:
    return await db.client_events.find({"booking_id": bid}, {"_id": 0}).sort([("event_date", 1), ("start_time", 1)]).to_list(500)


def new_event_doc(client_id: str, booking_id: Optional[str], fields: dict) -> dict:
    return {"id": new_id("evt"), "client_id": client_id, "booking_id": booking_id,
            **{k: fields.get(k) for k in EVENT_FIELDS}, "created_at": now_iso()}


def legacy_event_fields(src: dict) -> dict:
    """One event built from the old single-event fields of a client / booking / quotation."""
    return {"event_type": (src.get("event_type") or "").strip(), "sub_event": "", "event_date": src.get("event_date") or "",
            "start_time": src.get("start_time") or "", "end_time": src.get("end_time") or "", "venue": src.get("venue") or "",
            "notes": "", "photographers_needed": 0, "roles": []}


async def write_events(client_id: str, booking_id: Optional[str], old: List[dict], final: List[dict]):
    """Persist `final` (dicts that carry an id already exist) and delete events of `old` that are missing from it."""
    keep = {e["id"] for e in final if e.get("id")}
    for e in old:
        if e["id"] not in keep:
            if await db.assignments.find_one({"event_id": e["id"]}, {"_id": 0, "id": 1}):
                err(409, f"{ev_label(e)} has team assigned. Remove those assignments first.", "has_assignments")
            await db.client_events.delete_one({"id": e["id"]})
    for e in final:
        fields = {k: e.get(k) for k in EVENT_FIELDS}
        if e.get("id"):
            await db.client_events.update_one({"id": e["id"]}, {"$set": {**fields, "client_id": client_id, "booking_id": booking_id}})
            await db.assignments.update_many({"event_id": e["id"]}, {"$set": {"event_date": fields["event_date"]}})
        else:
            await db.client_events.insert_one(new_event_doc(client_id, booking_id, fields))


async def backfill_events():
    """Idempotent upgrade for data created before multi-event support: every booking / client gets one event row."""
    evs = await db.client_events.find({}, {"_id": 0, "client_id": 1, "booking_id": 1}).to_list(100000)
    booked = {e["booking_id"] for e in evs if e.get("booking_id")}
    have = {e["client_id"] for e in evs}
    for b in await db.bookings.find({}, {"_id": 0}).to_list(100000):
        if b["id"] not in booked:
            await db.client_events.insert_one(new_event_doc(b["client_id"], b["id"], legacy_event_fields(b)))
            have.add(b["client_id"])
    for c in await db.clients.find({}, {"_id": 0}).to_list(100000):
        if c["id"] not in have and c.get("event_date"):
            await db.client_events.insert_one(new_event_doc(c["id"], None, legacy_event_fields(c)))
    by_booking: Dict[str, List[dict]] = {}
    for e in await db.client_events.find({"booking_id": {"$ne": None}}, {"_id": 0, "id": 1, "booking_id": 1, "event_date": 1}).to_list(100000):
        by_booking.setdefault(e["booking_id"], []).append(e)
    for b in await db.bookings.find({}, {"_id": 0, "id": 1, "end_date": 1, "event_date": 1}).to_list(100000):
        if not b.get("end_date"):  # last day of the booking: it is "past" only after its last event
            last = max([e["event_date"] for e in by_booking.get(b["id"], [])] or [b["event_date"]])
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"end_date": last}})
    for a in await db.assignments.find({"event_id": None}, {"_id": 0}).to_list(100000):
        mine = by_booking.get(a["booking_id"], [])
        if len(mine) == 1:  # assignments made before events existed belong to the booking's only event
            await db.assignments.update_one({"id": a["id"]}, {"$set": {"event_id": mine[0]["id"]}})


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
    events: Optional[List[EventIn]] = None  # the client's events (sub-events), each with its own date, time and photographer count
    confirm_overlap: bool = False

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if not v.strip():
            raise ValueError("Name is required")
        return v.strip()


CLIENT_EXCLUDE = {"force_new", "events", "confirm_overlap"}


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
    events = [clean_event(e, s) for e in (c.events or [])]
    overlap_guard(events, c.confirm_overlap)
    doc = c.model_dump(exclude=CLIENT_EXCLUDE)
    if events:
        doc.update(summarize_events(events))
    doc.update({"id": new_id("cli"), "phone_key": phone_key(c.phone), "status": c.status or (s["lead_statuses"] or [""])[0],
                "archived": False, "created_at": now_iso(), "created_by": user["email"]})
    await db.clients.insert_one(doc)
    if events:
        for f in events:
            await db.client_events.insert_one(new_event_doc(doc["id"], None, f))
    elif doc.get("event_date"):  # old-style single event
        await db.client_events.insert_one(new_event_doc(doc["id"], None, legacy_event_fields(doc)))
    doc.pop("_id", None)
    doc["events"] = await client_events(doc["id"])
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
    out = {"client": c, "events": await client_events(cid), "bookings": bookings,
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
    s = await get_settings()
    old = await db.clients.find_one({"id": cid}, {"_id": 0})
    if not old:
        err(404, "Client not found", "not_found")
    if not c.force_new and phone_key(c.phone) != old["phone_key"]:
        dups = await db.clients.find({"phone_key": phone_key(c.phone), "id": {"$ne": cid}, "archived": {"$ne": True}}, {"_id": 0}).to_list(5)
        if dups:
            err(409, "Another client already uses this number.", "duplicate_client", matches=dups)
    old_events = await client_events(cid)
    booked = [e for e in old_events if e.get("booking_id")]
    unbooked_old = [e for e in old_events if not e.get("booking_id")]
    final_unbooked = unbooked_old
    if c.events is not None:
        by_id = {e["id"]: e for e in old_events}
        final_unbooked = []
        for ei in c.events:
            cur = by_id.get(ei.id) if ei.id else None
            if ei.id and not cur:
                err(404, "Event not found for this client", "not_found")
            new = clean_event(ei, s, cur)
            if cur and cur.get("booking_id"):  # events inside a booking are changed from the booking, not from here
                if any(new[k] != cur.get(k) for k in EVENT_FIELDS[:-1]):
                    err(409, f"{ev_label(cur)} is part of a booking. Change it from the booking.", "event_booked")
                continue
            if not cur and booked:
                err(409, "This client already has a booking. Add new events from the booking.", "client_booked")
            final_unbooked.append({**cur, **new} if cur else new)
        overlap_guard(booked + final_unbooked, c.confirm_overlap)
    upd = c.model_dump(exclude=CLIENT_EXCLUDE)
    if booked or final_unbooked:
        upd.update(summarize_events(booked + final_unbooked))
    upd["phone_key"] = phone_key(c.phone)
    upd["status"] = c.status or old.get("status", "")
    await db.clients.update_one({"id": cid}, {"$set": upd})
    if c.events is not None:
        await write_events(cid, None, unbooked_old, final_unbooked)
    elif not old_events and upd.get("event_date"):
        await db.client_events.insert_one(new_event_doc(cid, None, legacy_event_fields(upd)))
    await log_activity(user, "Client updated", c.name, client_id=cid, entity_type="client")
    out = await db.clients.find_one({"id": cid}, {"_id": 0})
    out["events"] = await client_events(cid)
    return out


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


class QuoteEventIn(BaseModel):
    event_id: str
    roles: List[RoleCount] = []  # the crew of the event: how many of each role


class QuoteIn(BaseModel):
    client_id: Optional[str] = None
    new_client: Optional[ClientIn] = None
    event_type: Optional[str] = ""  # only used for old-style clients that have no events yet
    event_date: Optional[str] = ""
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
    events: Optional[List[QuoteEventIn]] = None  # crew per event; None = leave as is
    services: Optional[List[str]] = None  # add-on services by name (Photo Editing, Album ...), no prices
    final_amount: Optional[float] = None  # the one amount typed by the operator; when sent, `items` / discount are not used


def calc_quote(q: QuoteIn, s: dict) -> dict:
    if q.final_amount is not None:  # the operator types one final amount; services are listed by name only
        if q.final_amount <= 0:
            err(422, "Enter the final amount", "validation")
        names = list(dict.fromkeys(n.strip() for n in (q.services or []) if n and n.strip()))
        if any(len(n) > 80 for n in names):
            err(422, "Service name is too long", "validation")
        total = money(q.final_amount)
        return {"items": [{"description": n, "service": n, "kind": "addon", "quantity": 1, "rate": 0, "amount": 0} for n in names],
                "subtotal": total, "discount_value": 0, "tax_percent": 0, "tax": 0, "total": total}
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


async def quote_events_for(cl: dict, q: QuoteIn, s: dict) -> List[dict]:
    """Events a quotation covers: the client's events that are not in a booking yet (old-style clients get one from the quote's fields)."""
    evs = await client_events(cl["id"], unbooked=True)
    if not evs:
        validate_event(q.event_date, q.start_time, q.end_time)
        if not (q.event_type or "").strip():
            err(422, "Event type is required", "validation")
        doc = new_event_doc(cl["id"], None, legacy_event_fields(q.model_dump()))
        await db.client_events.insert_one(doc)
        evs = [doc]
    if q.events:
        by_id = {e["id"]: e for e in evs}
        for qe in q.events:
            ev = by_id.get(qe.event_id)
            if not ev:
                err(422, "A listed event does not belong to this client or is already booked", "validation")
            roles, total = check_crew(qe.roles, s, ev_label(ev))
            if roles != (ev.get("roles") or []):
                ev["roles"], ev["photographers_needed"] = roles, total
                await db.client_events.update_one({"id": ev["id"]}, {"$set": {"roles": roles, "photographers_needed": total}})
    return evs


async def events_of_quote(q: dict) -> List[dict]:
    bid = q.get("booking_id")
    if bid and bid != "__converting__":
        return await booking_events_of(bid)
    return await client_events(q["client_id"], unbooked=True)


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
    calc = calc_quote(q, s)
    if q.client_id:
        cl = await db.clients.find_one({"id": q.client_id}, {"_id": 0})
        if not cl:
            err(404, "Selected client not found", "not_found")
    elif q.new_client:
        nc = q.new_client
        if not nc.events:
            validate_event(q.event_date, q.start_time, q.end_time)
            if not (q.event_type or "").strip():
                err(422, "Event type is required", "validation")
        for k in ("event_type", "event_date", "start_time", "end_time", "venue"):
            if not getattr(nc, k):
                setattr(nc, k, getattr(q, k))
        cl = await create_client_doc(nc, user)
    else:
        err(422, "Select an existing client or enter new client details", "validation")
    evs = await quote_events_for(cl, q, s)
    doc = {"id": new_id("quo"), "number": await next_quote_number(s), "revision": 1, "revisions": [],
           "client_id": cl["id"], "client_name": cl["name"], "client_phone": cl["phone"],
           **q.model_dump(exclude={"client_id", "new_client", "items", "events", "services", "final_amount"}), **calc, **summarize_events(evs),
           "terms": q.terms if q.terms is not None else s["quote_terms"],
           "status": s["quote_draft_status"], "valid_until": (date.today() + timedelta(days=s["quote_validity_days"])).isoformat(),
           "booking_id": None, "created_at": now_iso(), "updated_at": now_iso()}
    await db.quotations.insert_one(doc)
    doc.pop("_id", None)
    doc["events"] = evs
    await log_activity(user, "Quotation created", f"{doc['number']} total {fmt_money(doc['total'], s)}",
                       client_id=cl["id"], quotation_id=doc["id"], entity_type="quotation")
    return doc


@api.get("/quotations/{qid}")
async def get_quote(qid: str, user: dict = Depends(owner_user)):
    q = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not q:
        err(404, "Quotation not found", "not_found")
    q = await quote_with_flags(q, await get_settings())
    q["events"] = await events_of_quote(q)
    return q


@api.put("/quotations/{qid}")
async def update_quote(qid: str, q: QuoteIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    old = await db.quotations.find_one({"id": qid}, {"_id": 0})
    if not old:
        err(404, "Quotation not found", "not_found")
    if old.get("booking_id") or old["status"] == s["quote_accepted_status"]:
        err(409, "Accepted/converted quotations are locked. Duplicate it to make changes.", "locked")
    calc = calc_quote(q, s)
    cl = await db.clients.find_one({"id": old["client_id"]}, {"_id": 0})
    evs = await quote_events_for(cl, q, s)
    upd = {**q.model_dump(exclude={"client_id", "new_client", "items", "events", "services", "final_amount"}), **calc, **summarize_events(evs), "updated_at": now_iso()}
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
    """A booking uses ONE slot on every day it has events, however many events it has that day."""
    evs = await db.client_events.find({"event_date": event_date, "booking_id": {"$ne": None}}, {"_id": 0, "booking_id": 1}).to_list(1000)
    ids = list({e["booking_id"] for e in evs} - {exclude_id})
    others = await db.bookings.find({"id": {"$in": ids}, "status": {"$in": s["capacity_statuses"]}},
                                    {"_id": 0, "id": 1, "client_name": 1, "event_type": 1}).to_list(100) if ids else []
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
        err(409, f"{cap['count']} booking{'s' if cap['count'] > 1 else ''} already on {fdate(cap['date'])}. "
                 f"After this booking {left} slot{'s' if left != 1 else ''} will remain.", "capacity_warning", capacity=cap)


@api.get("/capacity")
async def get_capacity(event_date: str, exclude_id: Optional[str] = None, user: dict = Depends(active_user)):
    check_date(event_date, required=True)
    return await capacity_state(event_date, await get_settings(), exclude_id)


async def finance_for(bookings: List[dict]) -> Dict[str, dict]:
    ids = [b["id"] for b in bookings]
    pays, asg, tps, exps = await asyncio.gather(
        db.client_payments.find({"booking_id": {"$in": ids}, "voided": {"$ne": True}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000),
        db.assignments.find({"booking_id": {"$in": ids}}, {"_id": 0}).to_list(10000),
        db.team_payments.find({"booking_id": {"$in": ids}, "voided": {"$ne": True}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000),
        db.expenses.find({"booking_id": {"$in": ids}}, {"_id": 0, "booking_id": 1, "amount": 1}).to_list(10000))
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

    async def nothing():
        return {}
    asg, fin, evs = await asyncio.gather(db.assignments.find({"booking_id": {"$in": ids}}, {"_id": 0}).to_list(10000),
                                         finance_for(bookings) if owner else nothing(),
                                         db.client_events.find({"booking_id": {"$in": ids}}, {"_id": 0}).sort([("event_date", 1), ("start_time", 1)]).to_list(10000))
    for b in bookings:
        b["events"] = [e for e in evs if e["booking_id"] == b["id"]]
        for e in b["events"]:
            e["team"] = [{"id": a["id"], "member_id": a["member_id"], "member_name": a["member_name"], "role": a["role"]}
                         for a in asg if a["booking_id"] == b["id"] and a.get("event_id") == e["id"]]
        b["unstaffed_events"] = sum(1 for e in b["events"] if not e["team"])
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
    event_type: Optional[str] = ""  # old-style single event; ignored when `events` is sent
    event_date: Optional[str] = ""
    start_time: Optional[str] = ""
    end_time: Optional[str] = ""
    venue: Optional[str] = ""
    notes: Optional[str] = ""
    items: List[LineItem] = []
    total_amount: float = 0
    status: Optional[str] = None
    confirm_capacity: bool = False
    events: Optional[List[EventIn]] = None  # all events of the booking (id = existing event); None = leave events as they are
    confirm_overlap: bool = False


async def reschedule_conflicts(bid: str, old_events: List[dict], final: List[dict], s: dict) -> List[str]:
    """Team conflicts created by moving events of a booking: against other bookings, and between its own events."""
    old_by = {e["id"]: e for e in old_events}
    fin_by = {e["id"]: e for e in final if e.get("id")}
    changed = {i for i, e in fin_by.items() if i in old_by and (e["event_date"], e["start_time"], e["end_time"]) != (
        old_by[i]["event_date"], old_by[i]["start_time"], old_by[i]["end_time"])}
    if not changed:
        return []
    asg = await db.assignments.find({"booking_id": bid}, {"_id": 0}).to_list(500)
    out: List[str] = []
    for a in asg:
        if a.get("event_id") not in changed:
            continue
        e = fin_by[a["event_id"]]
        start = a.get("reporting_time") or e["start_time"]
        for x in await member_conflicts(a["member_id"], e["event_date"], start, e["end_time"], s, exclude_booking=bid):
            out.append(f"{a['member_name']} is busy with {x['client_name']} ({x['start_time']}-{x['end_time']})")
        for o in asg:  # the member's other events in this same booking, at their new times
            oe = fin_by.get(o.get("event_id")) if o["id"] != a["id"] and o["member_id"] == a["member_id"] else None
            if oe and oe["event_date"] == e["event_date"] and mins(start) < mins(oe["end_time"]) and mins(o.get("reporting_time") or oe["start_time"]) < mins(e["end_time"]):
                out.append(f"{a['member_name']} would be double-booked for {ev_label(e)} and {ev_label(oe)}")
    return list(dict.fromkeys(out))


def _legacy_checked(body: BookingIn) -> dict:
    validate_event(body.event_date, body.start_time, body.end_time)
    check_time(body.start_time, "Start time", True)
    check_time(body.end_time, "End time", True)
    if not (body.event_type or "").strip():
        err(422, "Event type is required", "validation")
    return legacy_event_fields(body.model_dump())


async def plan_booking_events(body: BookingIn, cl: dict, s: dict, bid: Optional[str], old_events: List[dict],
                              link_event_ids: Optional[List[str]]) -> List[dict]:
    """The events the booking will have after this save (dicts carrying an id already exist in the database)."""
    if bid is None:
        unbooked = {e["id"]: e for e in await client_events(cl["id"], unbooked=True)}
        if link_event_ids is not None:  # quotation conversion: the client's current events
            rows = [unbooked[i] for i in link_event_ids if i in unbooked]
            if not rows:
                err(422, "There are no events to book", "validation")
            return rows
        if body.events:
            out = []
            for ei in body.events:
                cur = unbooked.get(ei.id) if ei.id else None
                if ei.id and not cur:
                    err(404, "Event not found for this client", "not_found")
                out.append({**cur, **clean_event(ei, s, cur)} if cur else clean_event(ei, s))
            return out
        return [_legacy_checked(body)]  # old-style single-event booking
    if body.events is not None:
        if not body.events:
            err(422, "A booking needs at least one event", "validation")
        by_id = {e["id"]: e for e in old_events}
        out = []
        for ei in body.events:
            cur = by_id.get(ei.id) if ei.id else None
            if ei.id and not cur:
                err(404, "Event not found in this booking", "not_found")
            out.append({**cur, **clean_event(ei, s, cur)} if cur else clean_event(ei, s))
        return out
    if len(old_events) == 1 and body.event_date:  # older screens edit the single event through the booking fields
        return [{**old_events[0], **_legacy_checked(body), "sub_event": old_events[0].get("sub_event", ""),
                 "photographers_needed": old_events[0].get("photographers_needed", 0), "roles": old_events[0].get("roles") or []}]
    return old_events


async def save_booking(body: BookingIn, user: dict, s: dict, bid: Optional[str] = None, quotation: Optional[dict] = None,
                       link_event_ids: Optional[List[str]] = None) -> dict:
    status = body.status or s["default_booking_status"]
    if status not in s["booking_statuses"]:
        err(422, "Unknown booking status", "validation")
    if body.total_amount < 0:
        err(422, "Amount cannot be negative", "validation")
    cl = await db.clients.find_one({"id": body.client_id}, {"_id": 0})
    if not cl:
        err(404, "Client not found", "not_found")
    async with capacity_lock:
        old = await db.bookings.find_one({"id": bid}, {"_id": 0}) if bid else None
        if bid and not old:
            err(404, "Booking not found", "not_found")
        old_events = await booking_events_of(bid) if bid else []
        final = await plan_booking_events(body, cl, s, bid, old_events, link_event_ids)
        summ = summarize_events(final)
        # one slot per booking per day: only days that are new for this booking need a capacity check
        counted_before = bool(old) and old["status"] in s["capacity_statuses"]
        days = {e["event_date"] for e in final}
        for d in sorted(days if not counted_before else days - {e["event_date"] for e in old_events}):
            capacity_guard(await capacity_state(d, s, exclude_id=bid), status, s, body.confirm_capacity)
        overlap_guard(final, body.confirm_overlap)
        if old and status not in s["inactive_booking_statuses"]:
            conf = await reschedule_conflicts(bid, old_events, final, s)
            if conf:
                err(409, "Rescheduling creates team conflicts: " + "; ".join(conf) + ". Reassign those members first.", "assignment_conflict")
        items = [{**i.model_dump(), "amount": money(i.quantity * i.rate)} for i in body.items]
        data = {**body.model_dump(exclude={"confirm_capacity", "confirm_overlap", "items", "events"}), **summ, "end_date": max(e["event_date"] for e in final),
                "items": items, "status": status,
                "client_name": cl["name"], "client_phone": cl["phone"], "total_amount": money(body.total_amount), "updated_at": now_iso()}
        if old:
            if old.get("total_amount") != data["total_amount"]:
                paid = (await finance_for([old]))[bid]["received"]
                if data["total_amount"] < paid and not s["allow_overpayment"]:
                    err(422, f"Total cannot be below the amount already received ({fmt_money(paid, s)})", "validation")
            await write_events(cl["id"], bid, old_events, final)
            await db.bookings.update_one({"id": bid}, {"$set": data})
            changes = [f"{k}: {old.get(k)} → {data[k]}" for k in ("event_date", "start_time", "end_time", "status", "total_amount", "venue") if old.get(k) != data[k]]
            sig = lambda evs: sorted((e.get("id") or "new", *[str(e.get(k)) for k in EVENT_FIELDS[:-1]]) for e in evs)
            if sig(old_events) != sig(final):
                changes.append("events changed")
            await log_activity(user, "Booking updated", "; ".join(changes), booking_id=bid, client_id=cl["id"], entity_type="booking")
        else:
            bid = new_id("bkg")
            data.update({"id": bid, "quotation_id": quotation["id"] if quotation else None,
                         "quote_number": quotation["number"] if quotation else None,
                         "checklist": [{"id": new_id("chk"), **c, "done": False} for c in s["checklist_items"]],
                         "prep_notes": "", "created_at": now_iso()})
            await db.bookings.insert_one(data)
            await write_events(cl["id"], bid, [], final)
            await log_activity(user, "Booking created",
                               f"{summ['event_type']} on {summ['event_date']} ({status})" + (f", {len(final)} events" if len(final) > 1 else ""),
                               booking_id=bid, client_id=cl["id"], entity_type="booking")
            if s["lead_statuses"] and "Booked" in s["lead_statuses"]:
                await db.clients.update_one({"id": cl["id"]}, {"$set": {"status": "Booked"}})
    out = await db.bookings.find_one({"id": bid}, {"_id": 0})
    out["events"] = await booking_events_of(bid)
    return out


async def change_booking_events(bid: str, user: dict, build, confirm_capacity: bool, confirm_overlap: bool, action: str, detail: str) -> dict:
    """Add / change / remove events of an existing booking. `build(old_events)` returns the new list of events."""
    s = await get_settings()
    async with capacity_lock:
        b = await db.bookings.find_one({"id": bid}, {"_id": 0})
        if not b:
            err(404, "Booking not found", "not_found")
        if b["status"] in s["inactive_booking_statuses"]:
            err(409, "Cannot change events of a cancelled booking", "inactive")
        old = await booking_events_of(bid)
        final = build(old)
        if not final:
            err(422, "A booking needs at least one event", "validation")
        summ = summarize_events(final)
        for d in sorted({e["event_date"] for e in final} - {e["event_date"] for e in old}):
            capacity_guard(await capacity_state(d, s, exclude_id=bid), b["status"], s, confirm_capacity)
        overlap_guard(final, confirm_overlap)
        conf = await reschedule_conflicts(bid, old, final, s)
        if conf:
            err(409, "Rescheduling creates team conflicts: " + "; ".join(conf) + ". Reassign those members first.", "assignment_conflict")
        await write_events(b["client_id"], bid, old, final)
        await db.bookings.update_one({"id": bid}, {"$set": {**summ, "end_date": max(e["event_date"] for e in final), "updated_at": now_iso()}})
        await db.clients.update_one({"id": b["client_id"]}, {"$set": summ})
        await log_activity(user, action, detail, booking_id=bid, client_id=b["client_id"], entity_type="booking")
    return await get_booking(bid, user)


class EventChange(EventIn):
    confirm_capacity: bool = False
    confirm_overlap: bool = False


@api.post("/bookings/{bid}/events")
async def add_booking_event(bid: str, body: EventChange, user: dict = Depends(owner_user)):
    fields = clean_event(body, await get_settings())
    return await change_booking_events(bid, user, lambda old: [*old, fields], body.confirm_capacity, body.confirm_overlap,
                                       "Event added", f"{fields['sub_event']} on {fields['event_date']}")


@api.put("/events/{eid}")
async def update_event(eid: str, body: EventChange, user: dict = Depends(active_user)):
    s = await get_settings()
    ev = await db.client_events.find_one({"id": eid}, {"_id": 0})
    if not ev:
        err(404, "Event not found", "not_found")
    fields = clean_event(body, s, ev)
    if ev.get("booking_id"):
        if user["role"] != "owner":
            err(403, "Only the studio owner can change events of a booking.", "forbidden")
        return await change_booking_events(ev["booking_id"], user, lambda old: [{**e, **fields} if e["id"] == eid else e for e in old],
                                           body.confirm_capacity, body.confirm_overlap, "Event updated", f"{fields['sub_event']} on {fields['event_date']}")
    others = [e for e in await client_events(ev["client_id"]) if e["id"] != eid]
    overlap_guard([*others, {**ev, **fields}], body.confirm_overlap)
    await db.client_events.update_one({"id": eid}, {"$set": fields})
    alls = [*others, {**ev, **fields}]
    await db.clients.update_one({"id": ev["client_id"]}, {"$set": summarize_events(alls)})
    await log_activity(user, "Event updated", f"{fields['sub_event']} on {fields['event_date']}", client_id=ev["client_id"], entity_type="client")
    return await db.client_events.find_one({"id": eid}, {"_id": 0})


@api.delete("/events/{eid}")
async def delete_event(eid: str, user: dict = Depends(active_user)):
    ev = await db.client_events.find_one({"id": eid}, {"_id": 0})
    if not ev:
        err(404, "Event not found", "not_found")
    if ev.get("booking_id"):
        if user["role"] != "owner":
            err(403, "Only the studio owner can remove events of a booking.", "forbidden")
        await change_booking_events(ev["booking_id"], user, lambda old: [e for e in old if e["id"] != eid], False, True,
                                    "Event removed", ev_label(ev))
        return {"ok": True}
    await db.client_events.delete_one({"id": eid})
    rest = await client_events(ev["client_id"])
    if rest:
        await db.clients.update_one({"id": ev["client_id"]}, {"$set": summarize_events(rest)})
    await log_activity(user, "Event removed", ev_label(ev), client_id=ev["client_id"], entity_type="client")
    return {"ok": True}


@api.get("/bookings")
async def list_bookings(start: Optional[str] = None, end: Optional[str] = None, status: str = "", event_type: str = "",
                        q: str = "", user: dict = Depends(active_user)):
    f: Dict[str, Any] = {}
    if start or end or event_type:  # a multi-event booking matches when ANY of its events matches
        ef: Dict[str, Any] = {"booking_id": {"$ne": None}}
        if start or end:
            ef["event_date"] = {k: v for k, v in (("$gte", start), ("$lte", end)) if v}
        if event_type:
            ef["event_type"] = event_type
        f["id"] = {"$in": list({e["booking_id"] for e in await db.client_events.find(ef, {"_id": 0, "booking_id": 1}).to_list(20000)})}
    if status:
        f["status"] = status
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
    confirm_overlap: bool = False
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
    evs = await events_of_quote(q)
    if not evs:
        err(422, "This client has no events to book", "validation")
    for e in evs:
        if not e.get("start_time") or not e.get("end_time"):
            err(422, f"Add start and end time to '{ev_label(e)}' before converting (needed for team scheduling)", "validation")
    summ = summarize_events(evs)
    bk = BookingIn(client_id=q["client_id"], event_type=summ["event_type"], event_date=summ["event_date"], start_time=summ["start_time"],
                   end_time=summ["end_time"], venue=summ["venue"], notes=q.get("details", ""),
                   items=[LineItem(**{k: i[k] for k in ("description", "service", "kind", "quantity", "rate")}) for i in q["items"]],
                   total_amount=q["total"], status=body.status, confirm_capacity=body.confirm_capacity, confirm_overlap=body.confirm_overlap)
    claim = await db.quotations.find_one_and_update({"id": qid, "booking_id": None}, {"$set": {"booking_id": "__converting__"}})
    if not claim:
        err(409, "Already converted to a booking", "locked")
    try:
        b = await save_booking(bk, user, s, quotation=q, link_event_ids=[e["id"] for e in evs])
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
    asg, tps, dls, acts, pays, exps = await asyncio.gather(
        db.assignments.find({"booking_id": bid}, {"_id": 0}).to_list(100),
        db.team_payments.find({"booking_id": bid}, {"_id": 0}).sort("date", 1).to_list(1000),
        db.deliverables.find({"booking_id": bid}, {"_id": 0}).sort("created_at", 1).to_list(100),
        db.activities.find({"booking_id": bid}, {"_id": 0}).sort("at", -1).to_list(200),
        db.client_payments.find({"booking_id": bid}, {"_id": 0}).sort([("date", 1), ("created_at", 1)]).to_list(1000),
        db.expenses.find({"booking_id": bid}, {"_id": 0}).sort("date", 1).to_list(1000))
    for a in asg:
        paid = money(sum(p["amount"] for p in tps if p["assignment_id"] == a["id"] and not p.get("voided")))
        a.update({"paid": paid, "pending": money(a["rate"] - paid),
                  "payment_status": "Fully Paid" if paid >= a["rate"] and a["rate"] > 0 else ("Partially Paid" if paid > 0 else "Unpaid")})
        a["payments"] = [p for p in tps if p["assignment_id"] == a["id"]]
        if not owner:
            for k in ("rate", "paid", "pending", "payments", "payment_status"):
                a.pop(k, None)
    out = {"booking": b, "assignments": asg,
           "deliverables": dls, "activities": visible_activities(acts, owner)}
    if owner:
        out["payments"], out["expenses"] = pays, exps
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


async def _nothing():
    return None


async def busy_slots(event_date: str, s: dict, member_id: Optional[str] = None, exclude_booking: Optional[str] = None,
                     exclude_assignment: Optional[str] = None) -> List[dict]:
    """All active-booking assignment slots on a date. A slot is the assigned EVENT's time (3 queries regardless of team size)."""
    f: Dict[str, Any] = {"event_date": event_date}
    if member_id:
        f["member_id"] = member_id
    asg = [a for a in await db.assignments.find(f, {"_id": 0}).to_list(5000) if a["booking_id"] != exclude_booking and a["id"] != exclude_assignment]
    if not asg:
        return []
    ev_ids = list({a["event_id"] for a in asg if a.get("event_id")})
    bks, evs = await asyncio.gather(
        db.bookings.find({"id": {"$in": list({a["booking_id"] for a in asg})}}, {"_id": 0}).to_list(5000),
        db.client_events.find({"id": {"$in": ev_ids}}, {"_id": 0}).to_list(5000) if ev_ids else _nothing())
    bks = {b["id"]: b for b in bks}
    evs = {e["id"]: e for e in evs or []}
    out = []
    for a in asg:
        b, e = bks.get(a["booking_id"]), evs.get(a.get("event_id"))
        if b and b["status"] not in s["inactive_booking_statuses"]:
            out.append({"member_id": a["member_id"], "booking_id": b["id"], "event_id": a.get("event_id"), "client_name": b["client_name"],
                        "event_name": ev_label(e) if e else "", "start_time": a.get("reporting_time") or (e or b)["start_time"],
                        "end_time": (e or b)["end_time"], "role": a["role"]})
    return out


def overlapping(slots: List[dict], mid: str, start: str, end: str, s: dict) -> List[dict]:
    buf = int(s["assignment_buffer_minutes"])
    return [{k: v for k, v in x.items() if k != "member_id"} for x in slots
            if x["member_id"] == mid and mins(start) < mins(x["end_time"]) + buf and mins(x["start_time"]) < mins(end) + buf]


async def member_conflicts(mid: str, event_date: str, start: str, end: str, s: dict, exclude_booking: Optional[str] = None,
                           exclude_assignment: Optional[str] = None) -> List[dict]:
    return overlapping(await busy_slots(event_date, s, mid, exclude_booking, exclude_assignment), mid, start, end, s)


def pick_event(events: List[dict], b: dict, event_id: Optional[str]) -> dict:
    """The event an assignment is for (the booking's only event when none is named)."""
    if event_id:
        e = next((x for x in events if x["id"] == event_id), None)
        if not e:
            err(404, "Event not found in this booking", "not_found")
        return e
    if len(events) == 1:
        return events[0]
    if not events:  # booking without event rows: fall back to the booking's own time
        return {"id": None, "sub_event": "", "event_type": b["event_type"], "event_date": b["event_date"], "start_time": b["start_time"], "end_time": b["end_time"]}
    err(422, "Choose which event this person is assigned to", "validation")


@api.get("/bookings/{bid}/availability")
async def availability(bid: str, event_id: Optional[str] = None, user: dict = Depends(active_user)):
    """Who is free for ONE event of the booking (the first event when none is named)."""
    s = await get_settings()
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    events = await booking_events_of(bid)
    e = pick_event(events, b, event_id) if event_id or len(events) <= 1 else events[0]
    out = []
    members, slots = await asyncio.gather(db.team_members.find({"active": True}, {"_id": 0}).sort("name", 1).to_list(1000), busy_slots(e["event_date"], s))
    here_ids = {x["member_id"] for x in slots if x["event_id"] == e["id"] and x["booking_id"] == bid}
    slots = [x for x in slots if not (x["event_id"] == e["id"] and x["booking_id"] == bid)]
    for m in members:
        conf = overlapping(slots, m["id"], e["start_time"], e["end_time"], s)
        same_day = any(x["member_id"] == m["id"] for x in slots)
        status = "assigned" if m["id"] in here_ids else ("conflict" if conf else ("booked_same_day" if same_day else "available"))
        if user["role"] != "owner":
            m.pop("default_rates", None)
        out.append({"member": m, "status": status, "conflicts": conf})
    return out


@api.get("/team-availability")
async def team_availability(event_date: str, start: Optional[str] = None, end: Optional[str] = None, user: dict = Depends(active_user)):
    s = await get_settings()
    check_date(event_date, required=True)
    out = []
    members, slots = await asyncio.gather(db.team_members.find({"active": True}, {"_id": 0, "default_rates": 0}).sort("name", 1).to_list(1000),
                                          busy_slots(event_date, s))
    for m in members:
        busy = overlapping(slots, m["id"], start or "00:00", end or "23:59", s)
        out.append({"member": m, "status": "busy" if busy else "available", "bookings": busy})
    return out


class AssignIn(BaseModel):
    member_id: str
    role: str
    event_id: Optional[str] = None  # which event of the booking; optional when the booking has just one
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
    ev = pick_event(await booking_events_of(bid), b, body.event_id)
    check_time(body.reporting_time, "Reporting time")
    if body.reporting_time and mins(body.reporting_time) >= mins(ev["end_time"]):
        err(422, "Reporting time must be before the event end time", "validation")
    rate = body.rate if body.rate is not None else float(m.get("default_rates", {}).get(body.role, 0))
    if rate < 0:
        err(422, "Rate cannot be negative", "validation")
    async with assign_lock:
        if await db.assignments.find_one({"booking_id": bid, "member_id": m["id"], "event_id": ev["id"]}):
            err(409, f"{m['name']} is already assigned to this event", "duplicate")
        # conflicts include this member's other events of the same booking
        conf = await member_conflicts(m["id"], ev["event_date"], body.reporting_time or ev["start_time"], ev["end_time"], s)
        if conf:
            c = conf[0]
            what = f"{c['client_name']}" + (f" - {c['event_name']}" if c.get("event_name") else "")
            err(409, f"{m['name']} is already booked for {what} ({c['start_time']}-{c['end_time']}) on {ev['event_date']}.",
                "assignment_conflict", conflicts=conf)
        doc = {"id": new_id("asg"), "booking_id": bid, "event_id": ev["id"], "member_id": m["id"], "member_name": m["name"], "member_phone": m["phone"],
               "role": body.role, "rate": money(rate), "reporting_time": body.reporting_time or "", "instructions": body.instructions,
               "notes": body.notes, "event_date": ev["event_date"], "created_at": now_iso()}
        await db.assignments.insert_one(doc)
    doc.pop("_id", None)
    await log_activity(user, "Team assigned", f"{m['name']} as {body.role} for {ev_label(ev)} @ {fmt_money(rate, s)}", booking_id=bid,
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
    await payment_lock.acquire()
    try:
        paid = money(sum(p["amount"] for p in await db.team_payments.find({"assignment_id": aid, "voided": {"$ne": True}}).to_list(1000)))
    finally:
        payment_lock.release()
    if body.rate < paid and not s["allow_team_overpayment"]:
        err(422, f"Rate cannot be below the amount already paid ({fmt_money(paid, s)})", "validation")
    ev = await db.client_events.find_one({"id": a.get("event_id")}, {"_id": 0}) if a.get("event_id") else None
    ev = ev or {"event_date": b["event_date"], "end_time": b["end_time"], "start_time": b["start_time"]}
    async with assign_lock:
        if body.reporting_time:
            conf = await member_conflicts(a["member_id"], ev["event_date"], body.reporting_time, ev["end_time"], s, exclude_assignment=aid)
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
    if await db.team_payments.count_documents({"assignment_id": aid}):
        err(409, "Payments (including voided ones) are recorded for this assignment, so it is kept for the ledger. Set its rate to what was paid instead.", "has_payments")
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
        err(422, "Choose a payment mode (list is in Settings)", "validation")


@api.post("/bookings/{bid}/payments")
async def add_payment(bid: str, p: PaymentIn, user: dict = Depends(owner_user)):
    s = await get_settings()
    await validate_payment(p, s)
    b = await db.bookings.find_one({"id": bid}, {"_id": 0})
    if not b:
        err(404, "Booking not found", "not_found")
    async with payment_lock:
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
    async with payment_lock:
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


def svc_line(i: dict) -> str:
    return f"• {i['description']}" + ("" if i.get("kind") == "addon" else f" x{i['quantity']:g}")


def events_text(events: List[dict]) -> str:
    """One line per event: name, date, time, venue and photographers with their roles."""
    lines = []
    for e in events:
        roles = ", ".join(f"{r['count']} {r['role']}" for r in e.get("roles") or [])
        n = e.get("photographers_needed") or 0
        team = f" - Crew: {roles}" if roles else (f" - {n} crew" if n else "")
        venue = f", {e['venue']}" if e.get("venue") else ""
        lines.append(f"• {ev_label(e)}: {fdate(e['event_date'])}, {ftime(e.get('start_time'))} - {ftime(e.get('end_time'))}{venue}{team}")
    return "\n".join(lines)


def event_dates_text(events: List[dict]) -> str:
    days = sorted({e["event_date"] for e in events})
    return fdate(days[0]) if len(days) == 1 else f"{fdate(days[0])} to {fdate(days[-1])}"


@api.post("/messages/render")
async def render_message(body: MessageIn, user: dict = Depends(active_user)):
    s = await get_settings()
    tpl = s["templates"].get(body.kind)
    if tpl is None:
        err(422, "Unknown message template", "validation")
    if body.kind == "team_assignment" and tpl == OLD_TEAM_TEMPLATE:
        tpl = DEFAULT_SETTINGS["templates"]["team_assignment"]  # the stock wording is replaced by the one that lists every event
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
                 services="\n".join(svc_line(i) for i in q["items"]))
        phone = q["client_phone"]
        evs = await events_of_quote(q)
        if evs:
            v["events"] = events_text(evs)
            if len(evs) > 1:  # several events: show the whole date range and list every event
                v["event_date"] = event_dates_text(evs)
                if "{events}" not in tpl:
                    tpl += "\n\nEvents:\n{events}"
    if body.booking_id:
        b = await db.bookings.find_one({"id": body.booking_id}, {"_id": 0})
        if not b:
            err(404, "Booking not found", "not_found")
        fin = (await finance_for([b]))[b["id"]]
        asg = await db.assignments.find({"booking_id": b["id"]}, {"_id": 0}).to_list(100)
        services = [svc_line(i) for i in b.get("items", [])]
        if asg:
            services.append("Team: " + ", ".join(f"{a['role']}" for a in asg))
        v.update(client_name=b["client_name"], event_type=b["event_type"], event_date=fdate(b["event_date"]), venue=b.get("venue") or "venue to be confirmed",
                 start_time=ftime(b["start_time"]), end_time=ftime(b["end_time"]), total=fmt_money(fin["total"], s),
                 received=fmt_money(fin["received"], s), balance=fmt_money(fin["balance"], s), services="\n".join(services) or "-")
        phone = b["client_phone"]
        evs = await booking_events_of(b["id"])
        if evs:
            v["events"] = events_text(evs)
            if len(evs) > 1:
                v["event_date"] = event_dates_text(evs)
                if "{events}" not in tpl and body.kind == "booking_confirmation":
                    tpl += "\n\nEvents:\n{events}"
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
        bk = await db.bookings.find_one({"id": a["booking_id"]}, {"_id": 0})
        evs = {e["id"]: e for e in await booking_events_of(a["booking_id"])}
        mine = await db.assignments.find({"booking_id": a["booking_id"], "member_id": a["member_id"]}, {"_id": 0}).to_list(100)
        mine.sort(key=lambda x: ((evs.get(x.get("event_id")) or bk)["event_date"], (evs.get(x.get("event_id")) or bk)["start_time"] or ""))
        lines = []
        for x in mine:  # everything this person does for the booking goes in ONE message: event, role, reporting and event time
            e = evs.get(x.get("event_id")) or bk
            lines.append(f"• {ev_label(e) if x.get('event_id') in evs else bk['event_type']} - {x['role']}: {fdate(e['event_date'])}, "
                         + (f"report {ftime(x['reporting_time'])}, " if x.get("reporting_time") else "")
                         + f"event {ftime(e['start_time'])} - {ftime(e['end_time'])}" + (f", {e['venue']}" if e.get("venue") else ""))
        e = evs.get(a.get("event_id")) or bk
        v.update(member_name=a["member_name"], role=a["role"], instructions=a.get("instructions") or "-", client_name=bk["client_name"],
                 event_type=bk["event_type"], event_date=fdate(e["event_date"]), start_time=ftime(e["start_time"]), end_time=ftime(e["end_time"]),
                 venue=e.get("venue") or bk.get("venue") or "venue to be confirmed", reporting_time=ftime(a.get("reporting_time") or e["start_time"]),
                 schedule="\n".join(lines))
        if "{schedule}" not in tpl and len(mine) > 1:
            tpl += "\n\nYour schedule:\n{schedule}"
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
    lead0 = s["lead_statuses"][:2]

    async def none():
        return None
    next_day: Dict[str, str] = {}  # booking -> its first event day from today on (a booking can span several days)
    for e in await db.client_events.find({"booking_id": {"$ne": None}, "event_date": {"$gte": today, "$lte": week}}, {"_id": 0, "booking_id": 1, "event_date": 1}).to_list(2000):
        next_day[e["booking_id"]] = min(e["event_date"], next_day.get(e["booking_id"], "9999"))
    up, new_clients, confirmed, cap, members, slots, past, quotes, allb, pays = await asyncio.gather(
        db.bookings.find({"id": {"$in": list(next_day)}, "status": {"$nin": inactive}}, {"_id": 0}).to_list(200) if next_day else none(),
        db.clients.find({"status": {"$in": lead0}, "archived": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).to_list(10),
        db.bookings.count_documents({"end_date": {"$gte": today}, "status": {"$in": s["capacity_statuses"]}}),
        capacity_state(today, s),
        db.team_members.find({"active": True}, {"_id": 0, "default_rates": 0}).to_list(500),
        busy_slots(today, s),
        db.bookings.find({"end_date": {"$lt": today}, "status": {"$nin": inactive}}, {"_id": 0, "id": 1, "client_name": 1, "event_type": 1, "event_date": 1}).to_list(2000),
        db.quotations.find({"status": s["quote_sent_status"], "booking_id": None}, {"_id": 0, "revisions": 0}).sort("created_at", -1).to_list(10) if owner else none(),
        db.bookings.find({"status": {"$nin": inactive}}, {"_id": 0}).to_list(5000) if owner else none(),
        db.client_payments.find({"voided": {"$ne": True}, "date": {"$regex": f"^{today[:7]}"}}, {"_id": 0, "amount": 1}).to_list(10000) if owner else none())
    up, dls, fin = await asyncio.gather(
        enrich_bookings(up or [], owner),
        db.deliverables.find({"booking_id": {"$in": [b["id"] for b in past]}}, {"_id": 0, "booking_id": 1, "stage": 1}).to_list(5000),
        finance_for(allb) if owner and allb else none())
    for b in up:
        b["next_event_date"] = next_day[b["id"]]
    up.sort(key=lambda b: (b["next_event_date"], b["start_time"] or ""))
    out = {"today": [b for b in up if b["next_event_date"] == today], "upcoming": [b for b in up if b["next_event_date"] > today][:10],
           "new_clients": new_clients, "missing_team": [b for b in up if b["unstaffed_events"]],
           "incomplete_prep": [b for b in up if b["prep_total"] and b["prep_done"] < b["prep_total"]],
           "confirmed_upcoming": confirmed, "capacity_today": cap,
           "team_today": [{"id": m["id"], "name": m["name"], "roles": m["roles"], "busy": any(x["member_id"] == m["id"] for x in slots)} for m in members]}
    out["pending_delivery"] = [b for b in past if not any(d["booking_id"] == b["id"] for d in dls) or
                               any(d["booking_id"] == b["id"] and d["stage"] != s["deliverable_final_stage"] for d in dls)][:10]
    if owner:
        fin = fin or {}
        out["quotes_awaiting"] = quotes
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
    first_ev: Dict[str, dict] = {}  # booking -> its next event (from today on, inside the horizon)
    for e in await db.client_events.find({"booking_id": {"$ne": None}, "event_date": {"$gte": today.isoformat(), "$lte": horizon}}, {"_id": 0}).to_list(2000):
        cur = first_ev.get(e["booking_id"])
        if not cur or (e["event_date"], e["start_time"] or "") < (cur["event_date"], cur["start_time"] or ""):
            first_ev[e["booking_id"]] = e
    up = await enrich_bookings(await db.bookings.find({"id": {"$in": list(first_ev)}, "status": {"$nin": inactive}}, {"_id": 0}).to_list(500), owner) if first_ev else []

    def add(kind, title, body, when: date, **ref):
        out.append({"id": f"{kind}-{ref.get('booking_id') or ref.get('quotation_id')}", "kind": kind, "title": title, "body": body,
                    "trigger_date": max(when, today).isoformat(), **ref})
    for b in up:
        nx = first_ev[b["id"]]
        d = date.fromisoformat(nx["event_date"])
        days = (d - today).days
        what = ev_label(nx) if len(b["events"]) > 1 else b["event_type"]
        label = f"{b['client_name']} · {what} on {fdate(nx['event_date'])}"
        if days <= int(r["event_days_before"]):
            add("event", "Upcoming event", f"{label} at {ftime(nx['start_time'])}, {nx.get('venue') or b.get('venue') or ''}", d - timedelta(days=int(r["event_days_before"])), booking_id=b["id"])
        if days <= int(r["missing_team_days_before"]) and b["unstaffed_events"]:
            names = ", ".join(ev_label(e) for e in b["events"] if not e["team"] and e["event_date"] >= today.isoformat())
            add("missing_team", "No team assigned", f"{label}" + (f" (no team for: {names})" if len(b["events"]) > 1 and names else ""), d - timedelta(days=int(r["missing_team_days_before"])), booking_id=b["id"])
        if days <= int(r["prep_days_before"]) and b["prep_done"] < b["prep_total"]:
            add("prep", "Preparation incomplete", f"{label}: {b['prep_done']}/{b['prep_total']} done", d - timedelta(days=int(r["prep_days_before"])), booking_id=b["id"])
        if owner and days <= int(r["payment_due_days_before"]) and b["finance"]["balance"] > 0:
            add("client_payment", "Client payment due", f"{label}: balance {fmt_money(b['finance']['balance'], s)}", d - timedelta(days=int(r["payment_due_days_before"])), booking_id=b["id"])
    past = await db.bookings.find({"end_date": {"$lt": today.isoformat()}, "status": {"$nin": inactive}}, {"_id": 0}).to_list(2000)
    if past:
        fin = await finance_for(past) if owner else {}
        dls = await db.deliverables.find({"booking_id": {"$in": [b["id"] for b in past]}}, {"_id": 0}).to_list(5000)
        for b in past:
            d = date.fromisoformat(b["end_date"])  # after the LAST event of the booking
            label = f"{b['client_name']} · {b['event_type']} ({fdate(b['end_date'])})"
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

    async def no_fin():
        return {}
    fin, quotes, pays, tpays, exps = await asyncio.gather(
        finance_for(bks) if bks else no_fin(),
        db.quotations.find({"created_at": {"$gte": start, "$lte": end + "T23:59:59"}}, {"_id": 0, "total": 1, "status": 1}).to_list(5000),
        db.client_payments.find({"voided": {"$ne": True}, "date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1}).to_list(10000),
        db.team_payments.find({"voided": {"$ne": True}, "date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1}).to_list(10000),
        db.expenses.find({"date": {"$gte": start, "$lte": end}}, {"_id": 0, "amount": 1, "category": 1}).to_list(10000))
    inactive = s["inactive_booking_statuses"]
    active = [b for b in bks if b["status"] not in inactive]

    def group(key):
        g: Dict[str, int] = {}
        for b in bks:
            g[key(b)] = g.get(key(b), 0) + 1
        return [{"label": k, "count": v} for k, v in sorted(g.items())]
    af = [fin[b["id"]] for b in active]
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
    for c in ("clients", "client_events", "quotations", "bookings", "assignments", "team_members", "client_payments", "team_payments", "expenses", "deliverables", "activities"):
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


@app.on_event("startup")
async def startup():
    await pg.connect()
    await backfill_events()


@app.on_event("shutdown")
async def shutdown():
    await pg.close()
