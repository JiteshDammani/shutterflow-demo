# ShutterFlow backend regression tests on Supabase Postgres: auth gating, clients, quotations, capacity, team, payments, messages, deliverables, reports
import os
import random
import uuid
from datetime import date

import pytest
import functools
import requests as _rq


class _R:  # requests wrapper with generous default timeout (remote DB ~0.5s/query)
    def __getattr__(self, m):
        return functools.partial(getattr(_rq, m), timeout=60)


requests = _R()

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/") + "/api"
OWNER = {"Authorization": "Bearer tok_own_74d03eeac06e2a64", "Content-Type": "application/json"}
STAFF = {"Authorization": "Bearer tok_stf_ddad3ab590de0565", "Content-Type": "application/json"}
TODAY = date.today().isoformat()
RUN = uuid.uuid4().hex[:6]
STATE = {}
PENDING = {"Authorization": "Bearer tok_pen_c9bbb920a1d9ce11", "Content-Type": "application/json"}


def ph():
    return "9" + "".join(random.choice("0123456789") for _ in range(9))


def free_date():
    for _ in range(50):
        d = f"20{random.randint(32, 39)}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}"
        r = requests.get(f"{BASE_URL}/capacity", params={"event_date": d}, headers=OWNER)
        if r.status_code == 200 and r.json().get("count", 0) == 0:
            return d
    raise RuntimeError("no free date")


def code(r):
    try:
        return r.json()["detail"]["code"]
    except Exception:
        return None


def mk_client(name="C"):
    r = requests.post(f"{BASE_URL}/clients", headers=OWNER, json={"name": f"TEST_{name}_{RUN}", "phone": ph()})
    assert r.status_code == 200, r.text
    return r.json()


def mk_booking(cid, d, st="10:00", et="14:00", total=0, confirm=False, status=None):
    body = {"client_id": cid, "event_type": "Wedding", "event_date": d, "start_time": st, "end_time": et,
            "total_amount": total, "confirm_capacity": confirm, "venue": "TEST venue"}
    if status:
        body["status"] = status
    return requests.post(f"{BASE_URL}/bookings", headers=OWNER, json=body)


@pytest.fixture(scope="module", autouse=True)
def settings_guard():
    yield
    requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"daily_capacity": 3, "staff_emails": ["staff.test@shutterflow.app"]})
    requests.get(f"{BASE_URL}/auth/me", headers=PENDING)  # re-resolve pending role


# --- auth / role gating
class TestAuth:
    def test_me(self):
        assert requests.get(f"{BASE_URL}/auth/me", headers=OWNER).json()["role"] == "owner"
        assert requests.get(f"{BASE_URL}/auth/me", headers=STAFF).json()["role"] == "staff"

    def test_no_token_401(self):
        assert requests.get(f"{BASE_URL}/bookings").status_code == 401

    def test_staff_forbidden(self):
        for m, p in [("get", "/quotations"), ("get", "/reports"), ("put", "/settings"), ("get", "/backup"),
                     ("post", "/bookings/x/payments"), ("post", "/assignments/x/payments"), ("post", "/bookings/x/expenses")]:
            r = getattr(requests, m)(f"{BASE_URL}{p}", headers=STAFF, json={})
            assert r.status_code == 403, f"{m} {p} -> {r.status_code}"

    def test_staff_settings_hides_staff_emails(self):
        r = requests.get(f"{BASE_URL}/settings", headers=STAFF)
        assert r.status_code == 200 and "staff_emails" not in r.json()


# --- clients
class TestClients:
    def test_duplicate_and_force(self):
        p = ph()
        r1 = requests.post(f"{BASE_URL}/clients", headers=OWNER, json={"name": f"TEST_Dup_{RUN}", "phone": p})
        assert r1.status_code == 200
        r2 = requests.post(f"{BASE_URL}/clients", headers=OWNER, json={"name": f"TEST_Dup2_{RUN}", "phone": "+91 " + p})
        assert r2.status_code == 409 and code(r2) == "duplicate_client"
        r3 = requests.post(f"{BASE_URL}/clients", headers=OWNER, json={"name": f"TEST_Dup2_{RUN}", "phone": p, "force_new": True})
        assert r3.status_code == 200
        g = requests.get(f"{BASE_URL}/clients/{r1.json()['id']}", headers=OWNER)
        assert g.status_code == 200 and g.json()["client"]["name"].startswith("TEST_Dup") if "client" in g.json() else g.json()["name"].startswith("TEST_Dup")
        STATE["dup_get_keys"] = list(g.json().keys())


# --- quotations
class TestQuotations:
    def test_create_with_new_client_totals(self):
        d = free_date()
        r = requests.post(f"{BASE_URL}/quotations", headers=OWNER, json={
            "new_client": {"name": f"TEST_Q_{RUN}", "phone": ph()}, "event_type": "Wedding", "event_date": d,
            "start_time": "10:00", "end_time": "18:00", "items": [{"description": "Photo", "quantity": 2, "rate": 25000},
                                                                  {"description": "Video", "quantity": 1, "rate": 50000}],
            "discount": 10, "discount_type": "percent"})
        assert r.status_code == 200, r.text
        q = r.json()
        assert q["number"].startswith(f"SF-Q-{date.today().year}-")
        assert q["subtotal"] == 100000 and q["discount_value"] == 10000
        assert q["total"] == round(90000 * (1 + q["tax_percent"] / 100), 2)
        STATE["q"] = q

    def test_revision_on_sent_edit(self):
        q = STATE["q"]
        assert requests.post(f"{BASE_URL}/quotations/{q['id']}/status", headers=OWNER, json={"status": "Sent"}).status_code == 200
        body = {"client_id": q["client_id"], "event_type": "Wedding", "event_date": q["event_date"], "start_time": "10:00",
                "end_time": "18:00", "items": [{"description": "Photo", "quantity": 3, "rate": 25000}], "discount": 5000}
        r = requests.put(f"{BASE_URL}/quotations/{q['id']}", headers=OWNER, json=body)
        assert r.status_code == 200, r.text
        g = requests.get(f"{BASE_URL}/quotations/{q['id']}", headers=OWNER).json()
        assert g["revision"] == 2 and len(g["revisions"]) == 1 and g["subtotal"] == 75000 and g["discount_value"] == 5000

    def test_convert_requires_accept_and_once(self):
        q = STATE["q"]
        r0 = requests.post(f"{BASE_URL}/quotations/{q['id']}/convert", headers=OWNER, json={})
        assert r0.status_code == 409 and code(r0) == "not_accepted"
        assert requests.post(f"{BASE_URL}/quotations/{q['id']}/status", headers=OWNER, json={"status": "Accepted"}).status_code == 200
        r = requests.post(f"{BASE_URL}/quotations/{q['id']}/convert", headers=OWNER, json={})
        assert r.status_code == 200, r.text
        assert r.json()["quotation_id"] == q["id"] and r.json()["total_amount"] == 70000
        r2 = requests.post(f"{BASE_URL}/quotations/{q['id']}/convert", headers=OWNER, json={"confirm_capacity": True})
        assert r2.status_code == 409


# --- capacity
class TestCapacity:
    def test_capacity_flow(self):
        assert requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"daily_capacity": 3}).status_code == 200
        d = free_date()
        c = mk_client("Cap")
        assert mk_booking(c["id"], d).status_code == 200
        r2 = mk_booking(c["id"], d)
        assert r2.status_code == 409 and code(r2) == "capacity_warning"
        assert mk_booking(c["id"], d, confirm=True).status_code == 200
        assert mk_booking(c["id"], d, confirm=True).status_code == 200
        r4 = mk_booking(c["id"], d, confirm=True)
        assert r4.status_code == 409 and code(r4) == "capacity_full"
        # tentative (non-counted) status allowed even when full
        rt = mk_booking(c["id"], d, confirm=True, status="Tentative")
        assert rt.status_code == 200, rt.text
        assert requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"daily_capacity": 5}).status_code == 200
        b4 = mk_booking(c["id"], d, confirm=True)
        assert b4.status_code == 200
        assert mk_booking(c["id"], d, confirm=True).status_code == 200
        r6 = mk_booking(c["id"], d, confirm=True)
        assert r6.status_code == 409 and code(r6) == "capacity_full"
        # cancel one -> frees a slot
        b = b4.json()
        body = {k: b[k] for k in ("client_id", "event_type", "event_date", "start_time", "end_time", "total_amount")}
        rc = requests.put(f"{BASE_URL}/bookings/{b['id']}", headers=OWNER, json={**body, "status": "Cancelled"})
        assert rc.status_code == 200, rc.text
        assert mk_booking(c["id"], d, confirm=True).status_code == 200
        requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"daily_capacity": 3})

    def test_bad_capacity_setting(self):
        assert requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"daily_capacity": 0}).status_code == 422


# --- team + assignments
class TestTeam:
    def test_assignment_flow(self):
        m = requests.post(f"{BASE_URL}/team", headers=OWNER, json={"name": f"TEST_M_{RUN}", "phone": ph(),
                          "roles": ["Photographer", "Drone Operator"], "default_rates": {"Photographer": 8000, "Drone Operator": 5000}})
        assert m.status_code == 200, m.text
        mid = m.json()["id"]
        STATE["mid"] = mid
        c = mk_client("Team")
        d = free_date()
        b1 = mk_booking(c["id"], d, "08:00", "12:00", total=100000).json()
        b2 = mk_booking(c["id"], d, "10:00", "14:00", confirm=True).json()
        b3 = mk_booking(c["id"], d, "18:00", "22:00", confirm=True).json()
        STATE["b1"] = b1
        a = requests.post(f"{BASE_URL}/bookings/{b1['id']}/assignments", headers=OWNER, json={"member_id": mid, "role": "Photographer"})
        assert a.status_code == 200, a.text
        assert a.json()["rate"] == 8000
        STATE["aid"] = a.json()["id"]
        av = requests.get(f"{BASE_URL}/bookings/{b2['id']}/availability", headers=OWNER).json()
        st = next(x["status"] for x in av if x["member"]["id"] == mid)
        assert st == "conflict"
        rc = requests.post(f"{BASE_URL}/bookings/{b2['id']}/assignments", headers=OWNER, json={"member_id": mid, "role": "Photographer"})
        assert rc.status_code == 409 and code(rc) == "assignment_conflict"
        ok = requests.post(f"{BASE_URL}/bookings/{b3['id']}/assignments", headers=OWNER, json={"member_id": mid, "role": "Drone Operator"})
        assert ok.status_code == 200, ok.text
        assert ok.json()["rate"] == 5000
        # reschedule b3 into conflict with b1
        body = {k: b3[k] for k in ("client_id", "event_type", "event_date", "total_amount")}
        rr = requests.put(f"{BASE_URL}/bookings/{b3['id']}", headers=OWNER, json={**body, "start_time": "09:00", "end_time": "11:00", "confirm_capacity": True})
        assert rr.status_code == 409 and code(rr) == "assignment_conflict"
        # cancel b1 -> member freed for b2
        body1 = {k: b1[k] for k in ("client_id", "event_type", "event_date", "start_time", "end_time")}
        STATE["b1_body"] = body1
        requests.put(f"{BASE_URL}/bookings/{b1['id']}", headers=OWNER, json={**body1, "total_amount": 100000, "status": "Cancelled"})
        av2 = requests.get(f"{BASE_URL}/bookings/{b2['id']}/availability", headers=OWNER).json()
        st2 = next(x["status"] for x in av2 if x["member"]["id"] == mid)
        assert st2 != "conflict", st2
        # restore b1 to Confirmed for payment tests
        r = requests.put(f"{BASE_URL}/bookings/{b1['id']}", headers=OWNER, json={**body1, "total_amount": 100000, "status": "Confirmed", "confirm_capacity": True})
        assert r.status_code == 200, r.text

    def test_staff_bookings_no_finance(self):
        r = requests.get(f"{BASE_URL}/bookings/{STATE['b1']['id']}", headers=STAFF)
        assert r.status_code == 200
        txt = r.text
        assert "total_amount" not in r.json()["booking"] and "finance" not in r.json()["booking"] and "payments" not in r.json(), list(r.json().keys())
        lst = requests.get(f"{BASE_URL}/bookings", headers=STAFF, params={"start": STATE["b1"]["event_date"], "end": STATE["b1"]["event_date"]}).json()
        assert lst and all("total_amount" not in b and "finance" not in b for b in lst)
        assert all("rate" not in i for b in lst for i in b.get("items", []))


# --- client payments + team payments + expenses + finance
class TestMoney:
    def test_client_payments(self):
        bid = STATE["b1"]["id"]
        u = f"{BASE_URL}/bookings/{bid}/payments"
        p1 = requests.post(u, headers=OWNER, json={"amount": 20000, "date": TODAY, "mode": "UPI"})
        assert p1.status_code == 200, p1.text
        STATE["p1"] = p1.json()["payment"]["id"]
        f = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()["booking"]["finance"]
        assert f["balance"] == 80000 and f["payment_status"] == "Partially Paid"
        p2 = requests.post(u, headers=OWNER, json={"amount": 40000, "date": TODAY, "mode": "Cash"})
        STATE["p2"] = p2.json()["payment"]["id"]
        f = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()["booking"]["finance"]
        assert f["received"] == 60000 and f["balance"] == 40000
        assert requests.post(u, headers=OWNER, json={"amount": 40001, "date": TODAY, "mode": "Cash"}).status_code == 422
        assert requests.post(u, headers=OWNER, json={"amount": 0, "date": TODAY, "mode": "Cash"}).status_code == 422
        assert requests.post(u, headers=OWNER, json={"amount": -5, "date": TODAY, "mode": "Cash"}).status_code == 422

    def test_receipt_message(self):
        bid = STATE["b1"]["id"]
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "payment_receipt", "booking_id": bid, "payment_id": STATE["p2"]})
        assert r.status_code == 200, r.text
        t = r.json()["text"]
        assert "40,000" in t and "60,000" in t, t
        assert r.json()["phone"].startswith("91") and len(r.json()["phone"]) == 12
        r1 = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "payment_receipt", "booking_id": bid, "payment_id": STATE["p1"]})
        assert "20,000" in r1.json()["text"] and "80,000" in r1.json()["text"], r1.json()["text"]

    def test_void(self):
        bid = STATE["b1"]["id"]
        assert requests.post(f"{BASE_URL}/payments/{STATE['p2']}/void", headers=OWNER, json={"reason": ""}).status_code == 422
        r = requests.post(f"{BASE_URL}/payments/{STATE['p2']}/void", headers=OWNER, json={"reason": "TEST wrong entry"})
        assert r.status_code == 200, r.text
        f = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()["booking"]["finance"]
        assert f["received"] == 20000 and f["balance"] == 80000

    def test_team_pay_expense_finance(self):
        aid = STATE["aid"]
        assert requests.post(f"{BASE_URL}/assignments/{aid}/payments", headers=OWNER, json={"amount": 5000, "date": TODAY, "mode": "UPI"}).status_code == 200
        assert requests.post(f"{BASE_URL}/assignments/{aid}/payments", headers=OWNER, json={"amount": 3001, "date": TODAY, "mode": "UPI"}).status_code == 422
        bid = STATE["b1"]["id"]
        e = requests.post(f"{BASE_URL}/bookings/{bid}/expenses", headers=OWNER, json={"category": "Travel", "amount": 2000, "date": TODAY})
        assert e.status_code == 200, e.text
        f = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()["booking"]["finance"]
        assert f["team_cost"] == 8000 and f["team_paid"] == 5000 and f["expenses"] == 2000
        assert f["estimated_profit"] == 100000 - 8000 - 2000
        assert f["net_cash"] == 20000 - 5000 - 2000


# --- messages
class TestMessages:
    def test_kinds(self):
        bid = STATE["b1"]["id"]
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "quotation", "quotation_id": STATE["q"]["id"]})
        assert r.status_code == 200 and STATE["q"]["number"] in r.json()["text"]
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "booking_confirmation", "booking_id": bid})
        assert r.status_code == 200 and "{" not in r.json()["text"], r.json()["text"]
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "team_assignment", "assignment_id": STATE["aid"]})
        assert r.status_code == 200 and f"TEST_M_{RUN}" in r.json()["text"]
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "delivery", "booking_id": bid})
        assert r.status_code == 422 and code(r) == "no_links"
        r = requests.post(f"{BASE_URL}/messages/render", headers=STAFF, json={"kind": "payment_receipt", "booking_id": bid, "payment_id": STATE["p1"]})
        assert r.status_code == 403


# --- deliverables + links
class TestDeliverables:
    def test_links(self):
        bid = STATE["b1"]["id"]
        d = requests.post(f"{BASE_URL}/bookings/{bid}/deliverables", headers=OWNER, json={"type": "Edited Photos", "stage": "Photo Editing"})
        assert d.status_code == 200, d.text
        did = d.json()["id"]
        bad = requests.post(f"{BASE_URL}/deliverables/{did}/links", headers=OWNER, json={"label": "Drive", "url": "drive.google.com/x"})
        assert bad.status_code == 422 and code(bad) == "invalid_url"
        l = requests.post(f"{BASE_URL}/deliverables/{did}/links", headers=OWNER, json={"label": "Drive", "url": "https://drive.google.com/a"})
        assert l.status_code == 200, l.text
        lid = l.json()["id"]
        u = requests.put(f"{BASE_URL}/deliverables/{did}/links/{lid}", headers=OWNER, json={"label": "Drive", "url": "https://drive.google.com/b"})
        assert u.status_code == 200
        b = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()
        dl = next(x for x in b["deliverables"] if x["id"] == did)
        assert dl["links"][0]["url"].endswith("/b") and dl["link_history"][0]["url"].endswith("/a")
        r = requests.post(f"{BASE_URL}/messages/render", headers=OWNER, json={"kind": "delivery", "booking_id": bid})
        assert r.status_code == 200 and "https://drive.google.com/b" in r.json()["text"]


# --- dashboard/reminders/reports/backup
class TestOverview:
    def test_endpoints(self):
        for p, h in [("/dashboard", OWNER), ("/dashboard", STAFF), ("/reminders", OWNER), ("/backup", OWNER)]:
            r = requests.get(f"{BASE_URL}{p}", headers=h)
            assert r.status_code == 200, f"{p} {r.status_code} {r.text[:200]}"
        r = requests.get(f"{BASE_URL}/reports", headers=OWNER, params={"start": "2030-01-01", "end": "2039-12-31"})
        assert r.status_code == 200, r.text
        sd = requests.get(f"{BASE_URL}/dashboard", headers=STAFF).text
        assert "received" not in sd and "revenue" not in sd.lower(), sd[:300]


# --- extra coverage for Postgres migration
class TestPendingAndStaffEmails:
    def test_pending_403(self):
        me = requests.get(f"{BASE_URL}/auth/me", headers=PENDING)
        assert me.status_code == 200 and me.json()["role"] == "pending", me.text
        r = requests.get(f"{BASE_URL}/bookings", headers=PENDING)
        assert r.status_code == 403 and code(r) == "pending"

    def test_staff_email_promotes_immediately(self):
        r = requests.put(f"{BASE_URL}/settings", headers=OWNER,
                         json={"staff_emails": ["staff.test@shutterflow.app", "pending.test@shutterflow.app"]})
        assert r.status_code == 200, r.text
        me = requests.get(f"{BASE_URL}/auth/me", headers=PENDING).json()
        assert me["role"] == "staff", me
        assert requests.get(f"{BASE_URL}/bookings", headers=PENDING, params={"start": "2099-01-01", "end": "2099-01-02"}).status_code == 200
        r = requests.put(f"{BASE_URL}/settings", headers=OWNER, json={"staff_emails": ["staff.test@shutterflow.app"]})
        assert r.status_code == 200
        assert requests.get(f"{BASE_URL}/auth/me", headers=PENDING).json()["role"] == "pending"
        assert requests.get(f"{BASE_URL}/bookings", headers=PENDING).status_code == 403


class TestClientsExtra:
    def test_search_and_archive(self):
        c = mk_client("Srch")
        STATE["srch"] = c
        lst = requests.get(f"{BASE_URL}/clients", headers=OWNER, params={"q": f"srch_{RUN}"}).json()
        assert [x["id"] for x in lst] == [c["id"]]
        lst = requests.get(f"{BASE_URL}/clients", headers=OWNER, params={"q": c["phone"][-6:]}).json()
        assert c["id"] in [x["id"] for x in lst]
        assert requests.post(f"{BASE_URL}/clients/{c['id']}/archive", headers=OWNER, json={"archived": True}).status_code == 200
        act = requests.get(f"{BASE_URL}/clients", headers=OWNER, params={"q": f"srch_{RUN}"}).json()
        arc = requests.get(f"{BASE_URL}/clients", headers=OWNER, params={"q": f"srch_{RUN}", "archived": True}).json()
        assert act == [] and [x["id"] for x in arc] == [c["id"]]
        # special regex chars are escaped
        assert requests.get(f"{BASE_URL}/clients", headers=OWNER, params={"q": "a(b[c*"}).status_code == 200


class TestQuotationsExtra:
    def test_numbering_duplicate_delete(self):
        d = free_date()
        body = {"new_client": {"name": f"TEST_QN_{RUN}", "phone": ph()}, "event_type": "Wedding", "event_date": d,
                "start_time": "10:00", "end_time": "12:00", "items": [{"description": "Photo", "quantity": 1, "rate": 1000}]}
        q1 = requests.post(f"{BASE_URL}/quotations", headers=OWNER, json=body).json()
        q2 = requests.post(f"{BASE_URL}/quotations", headers=OWNER, json={**body, "new_client": None, "client_id": q1["client_id"]})
        assert q2.status_code == 200, q2.text
        q2 = q2.json()
        n1, n2 = int(q1["number"].split("-")[-1]), int(q2["number"].split("-")[-1])
        assert n2 == n1 + 1, (q1["number"], q2["number"])
        dup = requests.post(f"{BASE_URL}/quotations/{q1['id']}/duplicate", headers=OWNER, json={})
        assert dup.status_code == 200 and dup.json()["id"] != q1["id"] and dup.json()["duplicated_from"] in (q1["id"], q1["number"])
        assert requests.delete(f"{BASE_URL}/quotations/{dup.json()['id']}", headers=OWNER).status_code == 200
        assert requests.get(f"{BASE_URL}/quotations/{dup.json()['id']}", headers=OWNER).status_code == 404
        requests.post(f"{BASE_URL}/quotations/{q2['id']}/status", headers=OWNER, json={"status": "Sent"})
        r = requests.delete(f"{BASE_URL}/quotations/{q2['id']}", headers=OWNER)
        assert r.status_code == 409 and code(r) == "locked"
        lst = requests.get(f"{BASE_URL}/quotations", headers=OWNER, params={"q": f"TEST_QN_{RUN}"}).json()
        assert {q1["id"], q2["id"]} <= {x["id"] for x in lst}

    def test_concurrent_convert(self):
        from concurrent.futures import ThreadPoolExecutor
        d = free_date()
        q = requests.post(f"{BASE_URL}/quotations", headers=OWNER, json={"new_client": {"name": f"TEST_Race_{RUN}", "phone": ph()},
                          "event_type": "Wedding", "event_date": d, "start_time": "10:00", "end_time": "12:00",
                          "items": [{"description": "Photo", "quantity": 1, "rate": 1000}]}).json()
        requests.post(f"{BASE_URL}/quotations/{q['id']}/status", headers=OWNER, json={"status": "Accepted"})
        with ThreadPoolExecutor(4) as ex:
            rs = list(ex.map(lambda _: requests.post(f"{BASE_URL}/quotations/{q['id']}/convert", headers=OWNER, json={"confirm_capacity": True}), range(4)))
        codes = sorted(r.status_code for r in rs)
        assert codes == [200, 409, 409, 409], codes
        bl = requests.get(f"{BASE_URL}/bookings", headers=OWNER, params={"start": d, "end": d}).json()
        assert len([b for b in bl if b.get("quotation_id") == q["id"]]) == 1


class TestDeliverableFinal:
    def test_final_stage_sets_delivered(self):
        bid = STATE["b1"]["id"]
        d = requests.post(f"{BASE_URL}/bookings/{bid}/deliverables", headers=OWNER, json={"type": "Album", "stage": "Album Design"}).json()
        r = requests.put(f"{BASE_URL}/deliverables/{d['id']}", headers=OWNER, json={"type": "Album", "stage": "Final Delivery"})
        assert r.status_code == 200, r.text
        assert r.json()["delivered_date"] == TODAY and len(r.json()["stage_history"]) >= 1
        b = requests.get(f"{BASE_URL}/bookings/{bid}", headers=OWNER).json()
        assert next(x for x in b["deliverables"] if x["id"] == d["id"])["delivered_date"] == TODAY


class TestReportsBackup:
    def test_reports_and_backup_shape(self):
        r = requests.get(f"{BASE_URL}/reports", headers=OWNER, params={"start": TODAY, "end": TODAY}).json()
        assert isinstance(r, dict) and r
        bk = requests.get(f"{BASE_URL}/backup", headers=OWNER)
        assert bk.status_code == 200
        j = bk.json()
        assert any(k in j for k in ("bookings", "data", "collections")), list(j)[:20]
        STATE["backup_keys"] = list(j)
        rem = requests.get(f"{BASE_URL}/reminders", headers=OWNER).json()
        assert isinstance(rem, (list, dict))


class TestPersistence:
    def test_rows_in_postgres(self):
        import asyncio, asyncpg
        dsn = os.environ.get("DATABASE_URL")
        if not dsn:
            pytest.skip("DATABASE_URL not in env")
        bid = STATE["b1"]["id"]

        async def go():
            c = await asyncpg.connect(dsn, ssl="require", statement_cache_size=0)
            try:
                b = await c.fetchrow("select total_amount, status from shutterflow.bookings where id=$1", bid)
                p = await c.fetch("select amount, voided from shutterflow.client_payments where booking_id=$1 order by created_at", bid)
                cl = await c.fetchrow("select archived from shutterflow.clients where id=$1", STATE["srch"]["id"])
                return b, p, cl
            finally:
                await c.close()
        b, p, cl = asyncio.run(go())
        assert float(b["total_amount"]) == 100000 and b["status"] == "Confirmed"
        assert [(float(x["amount"]), bool(x["voided"])) for x in p] == [(20000, False), (40000, True)]
        assert cl["archived"] is True
