# Cleanup for iteration_3 test data: void TEST_ race/UI payments, cancel bookings of pytest/race/UI TEST_ clients created today, archive those clients
import os
import re
from datetime import date

import requests

U = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {"Authorization": "Bearer tok_own_74d03eeac06e2a64"}
T = 90
today = date.today().isoformat()
PAT = re.compile(r"^TEST_[A-Za-z0-9]+_[0-9a-f]{6}$|^TEST_RaceCap$|^TEST_UI_Client$")
bookings = [b for b in requests.get(f"{U}/bookings", headers=H, timeout=T).json()
            if PAT.match(b["client_name"]) and b.get("created_at", "").startswith(today)]
nv = nc = 0
for b in bookings:
    det = requests.get(f"{U}/bookings/{b['id']}", headers=H, timeout=T).json()
    for p in det.get("payments", []):
        if not p.get("voided") and (p.get("notes") or "").startswith("TEST_"):
            nv += requests.post(f"{U}/payments/{p['id']}/void", headers=H, json={"reason": "TEST cleanup"}, timeout=T).status_code == 200
    if b["status"] != "Cancelled":
        body = {k: b[k] for k in ("client_id", "event_type", "event_date", "start_time", "end_time", "venue", "notes", "total_amount")}
        nc += requests.put(f"{U}/bookings/{b['id']}", headers=H, json={**body, "status": "Cancelled"}, timeout=T).status_code == 200
print("payments voided", nv, "bookings cancelled", nc, "of", len(bookings))
na = 0
for cl in requests.get(f"{U}/clients", headers=H, params={"q": "TEST_"}, timeout=T).json():
    if PAT.match(cl["name"]) and cl.get("created_at", "").startswith(today) and cl.get("created_by") == "owner.test@shutterflow.app":
        na += requests.post(f"{U}/clients/{cl['id']}/archive", headers=H, json={}, timeout=T).status_code == 200
print("clients archived", na)
