# Race check: concurrent double-convert of one accepted quotation should create only one booking
import os, random
from concurrent.futures import ThreadPoolExecutor
import requests

U = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {"Authorization": "Bearer test_owner_token"}
d = f"2038-{random.randint(1,12):02d}-{random.randint(1,28):02d}"
q = requests.post(f"{U}/quotations", headers=H, json={"new_client": {"name": "TEST_Race", "phone": "98" + str(random.randint(10**7, 10**8 - 1))},
                  "event_type": "Wedding", "event_date": d, "start_time": "10:00", "end_time": "12:00",
                  "items": [{"description": "Photo", "quantity": 1, "rate": 1000}]}).json()
requests.post(f"{U}/quotations/{q['id']}/status", headers=H, json={"status": "Accepted"})
with ThreadPoolExecutor(4) as ex:
    rs = list(ex.map(lambda _: requests.post(f"{U}/quotations/{q['id']}/convert", headers=H, json={"confirm_capacity": True}), range(4)))
codes = [r.status_code for r in rs]
ids = {r.json()["id"] for r in rs if r.status_code == 200}
print("codes", codes, "bookings created", len(ids))
for bid in ids:
    b = requests.get(f"{U}/bookings/{bid}", headers=H).json()["booking"]
    body = {k: b[k] for k in ("client_id", "event_type", "event_date", "start_time", "end_time", "total_amount")}
    requests.put(f"{U}/bookings/{bid}", headers=H, json={**body, "status": "Cancelled"})
