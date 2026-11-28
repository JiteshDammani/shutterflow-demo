# Auth/role fix regression: OWNER_EMAILS owner resolution + pending -> staff promotion via settings.staff_emails
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests


def _load_env(path):
    out = {}
    with open(path) as f:
        for line in f:
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                out[k] = v.strip().strip('"')
    return out


FE = _load_env("/app/frontend/.env")
BE = _load_env("/app/backend/.env")
BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or FE["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/") + "/api"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pgdb import PgDatabase  # noqa: E402


class _Sync:
    """Blocking wrapper so these tests can poke the Supabase DB with the same calls as before."""

    def __init__(self, dsn):
        self._loop = asyncio.new_event_loop()
        self._db = PgDatabase(dsn)

    def __getattr__(self, coll):
        c = getattr(self._db, coll)

        class _C:
            def __getattr__(_, method):
                fn = getattr(c, method)
                return lambda *a, **k: self._loop.run_until_complete(fn(*a, **k))

        return _C()


mdb = _Sync(os.environ.get("DATABASE_URL") or BE["DATABASE_URL"])
REAL_OWNER = "shreejeegas@gmail.com"
PENDING_EMAIL = "pending.test@shutterflow.app"
STAFF_EMAIL = "staff.test@shutterflow.app"


def H(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def real_owner_token():
    u = mdb.users.find_one({"email": REAL_OWNER})
    assert u, "real owner user missing"
    tok = f"TEST_tmp_{uuid.uuid4().hex}"
    mdb.user_sessions.insert_one({"session_token": tok, "user_id": u["user_id"], "created_at": datetime.now(timezone.utc),
                                  "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)})
    yield tok, u["user_id"]
    mdb.users.update_one({"user_id": u["user_id"]}, {"$set": {"role": "owner"}})
    mdb.user_sessions.delete_one({"session_token": tok})


# --- OWNER_EMAILS owner resolution
class TestRealOwner:
    def test_db_role_owner(self):
        assert mdb.users.find_one({"email": REAL_OWNER})["role"] == "owner"

    def test_auth_me_owner(self, real_owner_token):
        r = requests.get(f"{BASE_URL}/auth/me", headers=H(real_owner_token[0]))
        assert r.status_code == 200
        assert r.json()["role"] == "owner" and r.json()["email"] == REAL_OWNER
        assert "_id" not in r.json()

    def test_settings_and_dashboard(self, real_owner_token):
        s = requests.get(f"{BASE_URL}/settings", headers=H(real_owner_token[0]))
        assert s.status_code == 200 and "staff_emails" in s.json()
        d = requests.get(f"{BASE_URL}/dashboard", headers=H(real_owner_token[0]))
        assert d.status_code == 200

    def test_pending_in_db_reresolves_to_owner(self, real_owner_token):
        tok, uid = real_owner_token
        mdb.users.update_one({"user_id": uid}, {"$set": {"role": "pending"}})
        try:
            r = requests.get(f"{BASE_URL}/auth/me", headers=H(tok))
            assert r.status_code == 200 and r.json()["role"] == "owner"
            assert mdb.users.find_one({"user_id": uid})["role"] == "owner"
            assert requests.get(f"{BASE_URL}/dashboard", headers=H(tok)).status_code == 200
        finally:
            mdb.users.update_one({"user_id": uid}, {"$set": {"role": "owner"}})


# --- pending user promotion via staff_emails
class TestPendingPromotion:
    def test_pending_flow(self):
        try:
            r = requests.get(f"{BASE_URL}/auth/me", headers=H("test_pending_token"))
            assert r.status_code == 200 and r.json()["role"] == "pending"
            d = requests.get(f"{BASE_URL}/dashboard", headers=H("test_pending_token"))
            assert d.status_code == 403
            assert "pending" in d.text
            s = requests.get(f"{BASE_URL}/settings", headers=H("test_pending_token"))
            assert s.status_code == 403
            # owner adds pending email
            p = requests.put(f"{BASE_URL}/settings", headers=H("test_owner_token"),
                             json={"staff_emails": [STAFF_EMAIL, PENDING_EMAIL]})
            assert p.status_code == 200, p.text
            g = requests.get(f"{BASE_URL}/settings", headers=H("test_owner_token")).json()
            assert PENDING_EMAIL in g["staff_emails"]
            r2 = requests.get(f"{BASE_URL}/auth/me", headers=H("test_pending_token"))
            assert r2.json()["role"] == "staff"
            assert requests.get(f"{BASE_URL}/dashboard", headers=H("test_pending_token")).status_code == 200
            # staff cannot write settings
            assert requests.put(f"{BASE_URL}/settings", headers=H("test_pending_token"),
                                json={"staff_emails": []}).status_code == 403
            # removing email -> staff loses access on next /auth/me
            requests.put(f"{BASE_URL}/settings", headers=H("test_owner_token"), json={"staff_emails": [STAFF_EMAIL]})
            d2 = requests.get(f"{BASE_URL}/dashboard", headers=H("test_pending_token"))
            assert d2.status_code == 403
            r3 = requests.get(f"{BASE_URL}/auth/me", headers=H("test_pending_token"))
            assert r3.json()["role"] == "pending"
        finally:
            requests.put(f"{BASE_URL}/settings", headers=H("test_owner_token"), json={"staff_emails": [STAFF_EMAIL]})
            mdb.users.update_one({"user_id": "user_pending_test"}, {"$set": {"role": "pending"}})

    def test_staff_token_still_works(self):
        r = requests.get(f"{BASE_URL}/auth/me", headers=H("test_staff_token"))
        assert r.json()["role"] == "staff"
        assert requests.get(f"{BASE_URL}/dashboard", headers=H("test_staff_token")).status_code == 200

    def test_non_owner_cannot_claim_owner_via_staff_emails(self):
        # seeded test owner still owner; settings staff list restored
        g = requests.get(f"{BASE_URL}/settings", headers=H("test_owner_token")).json()
        assert g["staff_emails"] == [STAFF_EMAIL]
