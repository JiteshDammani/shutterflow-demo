# Race checks on Postgres: concurrent bookings vs daily capacity, concurrent client payments vs overpayment guard
import os
import random
from concurrent.futures import ThreadPoolExecutor

import requests

U = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {"Authorization": "Bearer tok_own_74d03eeac06e2a64"}
T = 90


def ph():
    return "9" + "".join(random.choice("0123456789") for _ in range(9))


c = requests.post(f"{U}/clients", headers=H, json={"name": "TEST_RaceCap", "phone": ph()}, timeout=T).json()
for _ in range(30):
    d = f"2037-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}"
    if requests.get(f"{U}/capacity", params={"event_date": d}, headers=H, timeout=T).json()["count"] == 0:
        break
body = {"client_id": c["id"], "event_type": "Wedding", "event_date": d, "start_time": "10:00", "end_time": "12:00",
        "total_amount": 10000, "confirm_capacity": True}
with ThreadPoolExecutor(5) as ex:
    rs = list(ex.map(lambda _: requests.post(f"{U}/bookings", headers=H, json=body, timeout=T), range(5)))
codes = sorted(r.status_code for r in rs)
cap = requests.get(f"{U}/capacity", params={"event_date": d}, headers=H, timeout=T).json()
print("capacity race codes", codes, "count", cap["count"], "limit", cap["limit"], "date", d)
bid = next(r.json()["id"] for r in rs if r.status_code == 200)
with ThreadPoolExecutor(3) as ex:
    ps = list(ex.map(lambda _: requests.post(f"{U}/bookings/{bid}/payments", headers=H,
                                             json={"amount": 6000, "date": "2026-11-29", "mode": "Cash", "notes": "TEST_race"}, timeout=T), range(3)))
pc = sorted(p.status_code for p in ps)
fin = requests.get(f"{U}/bookings/{bid}", headers=H, timeout=T).json()["booking"]["finance"]
print("payment race codes", pc, "received", fin["received"], "total", fin["total"], "balance", fin["balance"])
print("created booking ids", [r.json()["id"] for r in rs if r.status_code == 200], "client", c["id"])
