"""de010 synthetic data, course chapter 3: the shop's new STATUS UPDATES export for 2 Nov 2026 (seeded, reproducible).
Reads chapter 1's orders.csv and writes data/order_updates_2026-11-02.csv with three text columns
(order_id, status, updated_at):
  1. 8 October orders that were 'completed' are refunded on 2 Nov 2026 (one row each, status 'refunded',
     updated_at between 09:00 and 18:00 on 2 Nov)
  2. the export writes one of those rows twice (byte-identical), as the orders export did in chapter 2
No real people or companies."""
from __future__ import annotations
import csv, random
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
rng = random.Random(20261102)

def main() -> None:
    day1 = list(csv.DictReader(open(DATA / "orders.csv")))
    pool = sorted({r["order_id"] for r in day1
                   if r["status"] == "completed" and "2026-10-05" <= r["order_ts"] < "2026-10-29"})
    chosen = sorted(rng.sample(pool, 8))
    t0 = datetime(2026, 11, 2, 9, 0, 0)
    times = sorted(rng.sample(range(0, 9 * 3600), 8))
    rows = [{"order_id": oid, "status": "refunded", "updated_at": (t0 + timedelta(seconds=s)).strftime("%Y-%m-%d %H:%M:%S")}
            for oid, s in zip(chosen, times)]
    rows.append(dict(rows[3]))  # the same row written twice by the export
    with open(DATA / "order_updates_2026-11-02.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["order_id", "status", "updated_at"]); w.writeheader(); w.writerows(rows)
    print(f"refunds={len(chosen)} rows={len(rows)}")

if __name__ == "__main__":
    main()
