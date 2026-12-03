"""de009 synthetic data, course chapter 2: the NEXT day's orders export (seeded, reproducible).
Reads chapter 1's orders.csv (day 1) and writes data/orders_2026-11-01.csv with the same five text columns:
  1. 160 new orders placed on 1 Nov 2026 (O05004-O05163)
  2. 3 LATE orders placed on the evening of 31 Oct that missed yesterday's export (O05001-O05003, completed),
     each placed BEFORE the newest order already loaded (31 Oct 23:57:26)
  3. the export re-sends the last two hours of yesterday (every day-1 row with order_ts >= 31 Oct 22:00:00),
     byte-identical
No real people or companies."""
from __future__ import annotations
import csv, random
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
rng = random.Random(20261101)

def main() -> None:
    customers = [r["customer_id"] for r in csv.DictReader(open(DATA / "customers.csv"))]
    day1 = list(csv.DictReader(open(DATA / "orders.csv")))
    resent = [r for r in day1 if r["order_ts"] >= "2026-10-31 22:00:00"]
    late_ts = ["2026-10-31 21:47:18", "2026-10-31 22:41:05", "2026-10-31 23:36:52"]
    late = [{"order_id": f"O{5001 + i:05d}", "customer_id": rng.choice(customers), "order_ts": ts,
             "status": "completed", "amount_gbp": f"{rng.randrange(500, 25000) / 100:.2f}"} for i, ts in enumerate(late_ts)]
    t0 = datetime(2026, 11, 1)
    new = []
    for i in range(160):
        new.append({"order_id": f"O{5004 + i:05d}", "customer_id": rng.choice(customers),
                    "order_ts": (t0 + timedelta(seconds=rng.randrange(0, 86400))).strftime("%Y-%m-%d %H:%M:%S"),
                    "status": rng.choices(["completed", "refunded", "cancelled"], weights=[85, 8, 7])[0],
                    "amount_gbp": f"{rng.randrange(500, 25000) / 100:.2f}"})
    rows = resent + late + sorted(new, key=lambda r: r["order_ts"])
    with open(DATA / "orders_2026-11-01.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(day1[0])); w.writeheader(); w.writerows(rows)
    print(f"resent={len(resent)} late={len(late)} new={len(new)} total={len(rows)}")

if __name__ == "__main__":
    main()
