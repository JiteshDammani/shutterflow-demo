# Cleanup for ShutterFlow test data created today by owner.test (cancels TEST_ bookings, archives TEST_ clients, deactivates TEST_ members)
import os
from datetime import date
import requests

U = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {"Authorization": "Bearer test_owner_token"}
today = date.today().isoformat()
n = 0
for b in requests.get(f"{U}/bookings", headers=H).json():
    if b["client_name"].startswith("TEST_") and b.get("created_at", "").startswith(today) and b["status"] != "Cancelled":
        body = {k: b[k] for k in ("client_id", "event_type", "event_date", "start_time", "end_time", "venue", "notes", "total_amount")}
        r = requests.put(f"{U}/bookings/{b['id']}", headers=H, json={**body, "status": "Cancelled"})
        n += r.status_code == 200
print("bookings cancelled", n)
c = 0
for cl in requests.get(f"{U}/clients", headers=H, params={"q": "TEST_"}).json():
    if cl["name"].startswith("TEST_") and cl.get("created_at", "").startswith(today) and cl.get("created_by") == "owner.test@shutterflow.app":
        c += requests.post(f"{U}/clients/{cl['id']}/archive", headers=H, json={}).status_code == 200
print("clients archived", c)
m = 0
for mem in requests.get(f"{U}/team", headers=H).json():
    if mem["name"].startswith("TEST_M_") and mem.get("created_at", "").startswith(today):
        body = {k: mem[k] for k in ("name", "phone", "roles", "default_rates", "notes")}
        m += requests.put(f"{U}/team/{mem['id']}", headers=H, json={**body, "active": False}).status_code == 200
print("members deactivated", m)
