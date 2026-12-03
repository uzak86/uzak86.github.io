"""de011 runnable accuracy test v1 (Snowflake + dbt build-along, course chapter 4: an event-dated revenue
mart that reads the chapter-3 snapshot). Runs the chapter-4 dbt project on DuckDB (stand-in for Snowflake;
same model, snapshot and test SQL; NOT a Snowflake execution). Same data as chapter 3 (day 1 + day 2
orders, then the 2 Nov status-updates file).
  pass A  build -> load the 2 Nov updates -> build -> a third build with no changes
  pass M  mutant: the refund is dated by the ORDER date instead of the snapshot's valid-from -> October is
          rewritten; shows the checks would catch that mistake
  pass N  the limit: the snapshot starts only AFTER the refunds -> the event mart cannot book them
Exit 0 only if every check passes. Usage: python de011_course_ch4_test_v1.py [--negative]
--negative: pass A skips its first build (the snapshot starts after the change) - must exit 1."""
from __future__ import annotations
import json, shutil, subprocess, sys, tempfile
from decimal import Decimal
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DBT = str(Path(sys.executable).parent / "dbt")
DAY1 = ROOT / "data/orders.csv"
DAY2 = ROOT / "data/orders_2026-11-01.csv"
UPD = ROOT / "data/order_updates_2026-11-02.csv"
MART = "dbt_dev.fct_daily_revenue_events"
checks: list[tuple[str, bool, str]] = []
D = Decimal

def check(name: str, ok: bool, detail: str) -> None:
    checks.append((name, bool(ok), detail))

class Env:
    def __init__(self, label: str, mutate: bool = False) -> None:
        self.work = Path(tempfile.mkdtemp(prefix=f"de011_{label}_"))
        self.proj = self.work / "shop_analytics"
        shutil.copytree(ROOT / "shop_analytics", self.proj, ignore=shutil.ignore_patterns("target", "logs"))
        if mutate:
            m = self.proj / "models/marts/fct_daily_revenue_events.sql"
            s = m.read_text()
            old = "cast(versions.dbt_valid_from as date) as revenue_date"
            assert s.count(old) == 1
            m.write_text(s.replace(old, "cast(versions.ordered_at as date) as revenue_date"))
        self.db = self.work / "shop.duckdb"
        con = duckdb.connect(str(self.db)); con.execute("create schema raw")
        con.execute(f"create table raw.customers as select * from read_csv('{ROOT/'data'/'customers.csv'}', all_varchar=true, header=true)")
        con.execute(f"create table raw.orders as select * from read_csv('{DAY1}', all_varchar=true, header=true)")
        con.execute(f"insert into raw.orders select * from read_csv('{DAY2}', all_varchar=true, header=true)")
        con.execute("create table raw.order_updates (order_id varchar, status varchar, updated_at varchar)")
        con.close()
        (self.work / "profiles.yml").write_text(f"shop_analytics:\n  target: dev\n  outputs:\n    dev:\n      type: duckdb\n      path: {self.db}\n      schema: dbt_dev\n      threads: 1\n")

    def load_updates(self) -> None:
        con = duckdb.connect(str(self.db))
        con.execute(f"insert into raw.order_updates select * from read_csv('{UPD}', all_varchar=true, header=true)")
        con.close()

    def dbt(self, cmd: str, *extra: str) -> dict:
        r = subprocess.run([DBT, cmd, "--project-dir", str(self.proj), "--profiles-dir", str(self.work), *extra], capture_output=True, text=True)
        rr = self.proj / "target/run_results.json"
        res = json.loads(rr.read_text()) if rr.exists() else {"results": []}
        by = {x["unique_id"].split(".")[2]: (x["status"], x.get("failures")) for x in res["results"]}
        summary = [l for l in r.stdout.splitlines() if "PASS=" in l]
        return {"by": by, "rc": r.returncode, "summary": summary[-1].split("  ", 1)[-1].strip() if summary else "", "log": r.stdout}

    def q(self, sql: str):
        con = duckdb.connect(str(self.db), read_only=True)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def mart(self) -> list:
        return self.q(f"select revenue_date, sales_gbp, refunds_gbp, net_revenue_gbp from {MART} order by 1")

    def three_ways(self) -> tuple:
        self.dbt("compile", "--select", "october_revenue_three_ways")
        sql = (self.proj / "target/compiled/shop_analytics/analyses/october_revenue_three_ways.sql").read_text()
        return self.q(sql)[0]

def october(rows: list) -> Decimal:
    return sum((r[3] for r in rows if str(r[0]).startswith("2026-10")), D("0"))

def main() -> int:
    negative = "--negative" in sys.argv
    con = duckdb.connect()
    upd = f"read_csv('{UPD}', all_varchar=true, header=true)"
    d1 = f"read_csv('{DAY1}', all_varchar=true, header=true)"
    placed = con.execute(f"select d1.order_id, d1.status, d1.amount_gbp from {d1} as d1 where d1.order_id in (select order_id from {upd})").fetchall()
    refund_sum = sum((D(r[2]) for r in placed), D("0"))
    check("01 inputs as in chapter 3: 8 October orders placed 'completed', refunded on 2 Nov, together £1,199.44",
          len(placed) == 8 and all(r[1] == "completed" for r in placed) and refund_sum == D("1199.44"), f"{len(placed)} orders, £{refund_sum}")

    A = Env("A")
    a1 = None if negative else A.dbt("build")
    before = A.mart() if a1 else []
    if a1:
        check("02 A first build (no refunds yet): PASS=30 of 30; event mart 32 days (1 Oct-1 Nov), sales £561,459.49, refunds £0",
              a1["rc"] == 0 and "PASS=30 WARN=0 ERROR=0 SKIP=0" in a1["summary"] and "TOTAL=30" in a1["summary"]
              and len(before) == 32 and sum(r[1] for r in before) == D("561459.49") and sum(r[2] for r in before) == 0,
              f"{a1['summary']} | days {len(before)} sales {sum(r[1] for r in before)} refunds {sum(r[2] for r in before)}")
    else:
        check("02 A first build (no refunds yet)", False, "skipped (--negative)")
    A.load_updates()
    a2 = A.dbt("build")
    after = A.mart()
    nov2 = [r for r in after if str(r[0]) == "2026-11-02"]
    check("03 A second build: PASS=30 of 30; one new day, 2 Nov: sales £0.00, refunds £1,199.44, net -£1,199.44",
          a2["rc"] == 0 and "PASS=30 WARN=0 ERROR=0 SKIP=0" in a2["summary"] and len(after) == 33
          and nov2 == [(nov2[0][0], D("0.00"), D("1199.44"), D("-1199.44"))] if nov2 else False,
          f"{a2['summary']} | days {len(after)} | 2 Nov {nov2}")
    check("04 A every day from 1 Oct to 1 Nov is identical before and after the refunds (October net stays £542,468.59)",
          bool(before) and after[:32] == before and october(after) == D("542468.59"),
          f"identical {bool(before) and after[:32] == before}; October net {october(after)}")
    ch2, cur, ev, s2, r2, n2 = A.three_ways()
    check("05 A October three ways after the refunds: chapter-2 mart £542,468.59 (never sees refunds), current-status reading £541,269.15 (October rewritten), event-dated £542,468.59 + 2 Nov -£1,199.44",
          (ch2, cur, ev, s2, r2, n2) == (D("542468.59"), D("541269.15"), D("542468.59"), D("0.00"), D("1199.44"), D("-1199.44"))
          and ch2 - cur == refund_sum, f"{ch2} / {cur} / {ev} / 2 Nov {s2} {r2} {n2}")
    tot = A.q(f"select sum(sales_gbp), sum(refunds_gbp), sum(net_revenue_gbp) from {MART}")[0]
    rec = a2["by"].get("assert_revenue_events_reconcile_to_current")
    check("06 A all-time: sales £561,459.49 - refunds £1,199.44 = net £560,260.05; reconciliation test to the snapshot's current completed value passes",
          tot == (D("561459.49"), D("1199.44"), D("560260.05")) and rec and rec[0] == "pass", f"{tot} | reconcile {rec}")
    fs = A.q("""with v as (select order_id, order_status, row_number() over (partition by order_id order by dbt_valid_from) as n
                         from dbt_dev.orders_snapshot)
                select count(*) filter (where n = 1 and order_status = 'refunded'),
                       count(*) filter (where n = 1 and order_status = 'completed'),
                       count(*) filter (where n = 1 and order_status = 'cancelled') from v""")[0]
    check("07 A orders the snapshot first saw already refunded (401) or cancelled (370) add no sale and no refund; 4,392 first-seen completed orders make the sales",
          fs == (401, 4392, 370), f"first seen refunded/completed/cancelled {fs}")
    uniq = a2["by"].get("unique_fct_daily_revenue_events_revenue_date")
    check("08 A revenue_date unique and not null (schema tests pass)", uniq is not None and uniq[0] == "pass"
          and a2["by"].get("not_null_fct_daily_revenue_events_revenue_date", ("",))[0] == "pass", f"{uniq}")
    a3 = A.dbt("build")
    check("09 A third build with no new changes: mart unchanged", a3["rc"] == 0 and A.mart() == after, f"{a3['summary']}")

    M = Env("M", mutate=True); M.dbt("build"); M.load_updates(); m2 = M.dbt("build"); mrows = M.mart()
    check("10 M mutant (refund dated by order date): October net drops to £541,269.15 and there is no 2 Nov row -> checks 03/04 would fail on it",
          october(mrows) == D("541269.15") and not [r for r in mrows if str(r[0]) == "2026-11-02"] and m2["rc"] == 0,
          f"October {october(mrows)}; days {len(mrows)}; build {m2['summary']}")

    N = Env("N"); N.load_updates(); n1 = N.dbt("build"); nrows = N.mart()
    check("11 N snapshot first run AFTER the refunds: the 8 orders are first seen refunded -> no sale and no refund booked; October £541,269.15, no 2 Nov row",
          n1["rc"] == 0 and october(nrows) == D("541269.15") and not [r for r in nrows if str(r[0]) == "2026-11-02"] and sum(r[2] for r in nrows) == 0,
          f"October {october(nrows)}; refunds {sum(r[2] for r in nrows)}; days {len(nrows)}")

    print(f"versions: {subprocess.run([DBT, '--version'], capture_output=True, text=True).stdout.split(chr(10))[1].strip()} | duckdb {duckdb.__version__}")
    ok = 0
    for n, good, det in checks:
        ok += good
        print(f"{'PASS' if good else 'FAIL'} {n}: {det}")
    print(f"{ok}/{len(checks)}")
    return 0 if ok == len(checks) else 1

if __name__ == "__main__":
    sys.exit(main())
