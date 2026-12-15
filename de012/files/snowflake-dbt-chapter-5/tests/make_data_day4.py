"""de012 synthetic data, course chapter 5: the shop's orders export for 3 Nov 2026 (seeded, reproducible).
Reads the earlier files and writes data/orders_2026-11-03.csv with the same five text columns
(order_id, customer_id, order_ts, status, amount_gbp):
  1. 150 new orders placed on 2 Nov 2026 (O05164-O05313), statuses completed / refunded / cancelled
  2. of those, 3 rows carry a status value the shop has never sent before: "Chargeback"
No real people or companies."""
from __future__ import annotations
import csv, random
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
rng = random.Random(20261103)
NEW_STATUS = "Chargeback"

def main() -> None:
    customers = [r["customer_id"] for r in csv.DictReader(open(DATA / "customers.csv"))]
    fields = list(next(csv.DictReader(open(DATA / "orders.csv"))))
    t0 = datetime(2026, 11, 2)
    new = []
    for i in range(150):
        new.append({"order_id": f"O{5164 + i:05d}", "customer_id": rng.choice(customers),
                    "order_ts": (t0 + timedelta(seconds=rng.randrange(0, 86400))).strftime("%Y-%m-%d %H:%M:%S"),
                    "status": rng.choices(["completed", "refunded", "cancelled"], weights=[85, 8, 7])[0],
                    "amount_gbp": f"{rng.randrange(500, 25000) / 100:.2f}"})
    for idx in sorted(rng.sample(range(len(new)), 3)):
        new[idx]["status"] = NEW_STATUS
    rows = sorted(new, key=lambda r: r["order_ts"])
    with open(DATA / "orders_2026-11-03.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    cb = [r for r in rows if r["status"] == NEW_STATUS]
    print(f"rows={len(rows)} chargeback={len(cb)} chargeback_gbp={sum(float(r['amount_gbp']) for r in cb):.2f}")

if __name__ == "__main__":
    main()
