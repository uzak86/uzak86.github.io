"""de012 runnable accuracy test v2 (v2: exact summary counts asserted in checks 07, 08, 12) (Snowflake + dbt build-along, course chapter 5: a bad file arrives).
Runs the chapter-5 dbt project on DuckDB (stand-in for Snowflake; same models, snapshot and tests;
NOT a Snowflake execution). Starting point = the end of chapter 4 (day 1 + day 2 orders, then the 2 Nov
status updates, built twice). Then the 3 Nov orders file arrives with 3 rows of a new status, "Chargeback".
  pass B  `dbt build`: the accepted_values test on stg_shop__orders fails -> every downstream node is skipped
          -> the tables (fct_orders, fct_daily_revenue, the snapshot, fct_daily_revenue_events) are unchanged
  pass R  `dbt run` then `dbt test`: before the test fails, fct_orders (incremental) is updated WITH the 3 rows
          and fct_daily_revenue is rebuilt with the 2 Nov row; the snapshot and the event mart are unchanged;
          the revenue reconciliation test still passes
  pass W  the same accepted_values test at severity warn: `dbt build` finishes (exit 0, WARN=1) and the
          tables take the 3 rows -> warn is not a gate
Exit 0 only if every check passes. Usage: python de012_course_ch5_test_v2.py [--negative]
--negative: pass B runs with the test at severity warn - must exit 1."""
from __future__ import annotations
import json, re, shutil, subprocess, sys, tempfile
from decimal import Decimal
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DBT = str(Path(sys.executable).parent / "dbt")
DAY1 = ROOT / "data/orders.csv"
DAY2 = ROOT / "data/orders_2026-11-01.csv"
UPD = ROOT / "data/order_updates_2026-11-02.csv"
DAY4 = ROOT / "data/orders_2026-11-03.csv"
TEST_PREFIX = "accepted_values_stg_shop__orders_order_status"
TABLES = ["dbt_dev.fct_orders", "dbt_dev.fct_daily_revenue", "dbt_dev.orders_snapshot", "dbt_dev.fct_daily_revenue_events"]
DOWNSTREAM = ["fct_orders", "fct_daily_revenue", "int_orders__status_applied", "orders_snapshot", "fct_daily_revenue_events"]
checks: list[tuple[str, bool, str]] = []
D = Decimal

def check(name: str, ok: bool, detail: str) -> None:
    checks.append((name, bool(ok), detail))

class Env:
    def __init__(self, label: str, warn: bool = False) -> None:
        self.work = Path(tempfile.mkdtemp(prefix=f"de012_{label}_"))
        self.proj = self.work / "shop_analytics"
        shutil.copytree(ROOT / "shop_analytics", self.proj, ignore=shutil.ignore_patterns("target", "logs"))
        if warn:
            y = self.proj / "models/staging/_shop__models.yml"
            s = y.read_text()
            old = "                values: ['completed', 'refunded', 'cancelled']\n  - name: stg_shop__order_updates"
            assert s.count(old) == 1
            y.write_text(s.replace(old, "                values: ['completed', 'refunded', 'cancelled']\n              config:\n                severity: warn\n  - name: stg_shop__order_updates"))
        self.db = self.work / "shop.duckdb"
        con = duckdb.connect(str(self.db)); con.execute("create schema raw")
        con.execute(f"create table raw.customers as select * from read_csv('{ROOT/'data'/'customers.csv'}', all_varchar=true, header=true)")
        con.execute(f"create table raw.orders as select * from read_csv('{DAY1}', all_varchar=true, header=true)")
        con.execute(f"insert into raw.orders select * from read_csv('{DAY2}', all_varchar=true, header=true)")
        con.execute("create table raw.order_updates (order_id varchar, status varchar, updated_at varchar)")
        con.close()
        (self.work / "profiles.yml").write_text(f"shop_analytics:\n  target: dev\n  outputs:\n    dev:\n      type: duckdb\n      path: {self.db}\n      schema: dbt_dev\n      threads: 1\n")

    def load(self, path: Path, table: str) -> None:
        con = duckdb.connect(str(self.db))
        con.execute(f"insert into raw.{table} select * from read_csv('{path}', all_varchar=true, header=true)")
        con.close()

    def dbt(self, cmd: str, *extra: str) -> dict:
        r = subprocess.run([DBT, cmd, "--project-dir", str(self.proj), "--profiles-dir", str(self.work), *extra], capture_output=True, text=True)
        rr = self.proj / "target/run_results.json"
        res = json.loads(rr.read_text()) if rr.exists() else {"results": []}
        by = {x["unique_id"].split(".")[2]: (x["status"], x.get("failures")) for x in res["results"]}
        for k in list(by):  # dbt shortens long generic-test names with a hash suffix
            if k.startswith(TEST_PREFIX):
                by["ORDER_STATUS_TEST"] = by[k]
        summary = [l for l in r.stdout.splitlines() if "PASS=" in l]
        return {"by": by, "rc": r.returncode, "summary": summary[-1].split("  ", 1)[-1].strip() if summary else "", "log": r.stdout}

    def q(self, sql: str):
        con = duckdb.connect(str(self.db), read_only=True)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def state(self) -> dict:
        return {t: self.q(f"select * from {t} order by all") for t in TABLES}

    def chapter4_end(self) -> tuple[dict, dict]:
        b1 = self.dbt("build"); self.load(UPD, "order_updates"); b2 = self.dbt("build")
        return b1, b2

def main() -> int:
    negative = "--negative" in sys.argv
    con = duckdb.connect()
    d4 = f"read_csv('{DAY4}', all_varchar=true, header=true)"
    cb = con.execute(f"select count(*), sum(cast(d4.amount_gbp as decimal(10,2))) from {d4} as d4 where d4.status = 'Chargeback'").fetchone()
    tot = con.execute(f"select count(*), count(distinct d4.order_id), min(d4.order_ts), max(d4.order_ts) from {d4} as d4").fetchone()
    comp = con.execute(f"select count(*), sum(cast(d4.amount_gbp as decimal(10,2))) from {d4} as d4 where d4.status = 'completed'").fetchone()
    check("01 input: 3 Nov file = 150 new orders placed on 2 Nov, 3 of them status 'Chargeback' (£464.26); 129 completed (£16,432.54)",
          tot[0] == 150 and tot[1] == 150 and str(tot[2]).startswith("2026-11-02") and str(tot[3]).startswith("2026-11-02")
          and cb == (3, D("464.26")) and comp == (129, D("16432.54")), f"rows {tot}; chargeback {cb}; completed {comp}")

    # pass B: dbt build
    B = Env("B", warn=negative)
    b1, b2 = B.chapter4_end()
    check("02 B chapter-4 end state rebuilt: both builds PASS=30 of 30",
          b1["rc"] == 0 and b2["rc"] == 0 and "PASS=30 WARN=0 ERROR=0 SKIP=0" in b2["summary"], f"{b1['summary']} | {b2['summary']}")
    before = B.state()
    B.load(DAY4, "orders")
    bb = B.dbt("build")
    tst = bb["by"].get("ORDER_STATUS_TEST")
    skipped = {n: bb["by"].get(n, ("absent",))[0] for n in DOWNSTREAM}
    check("03 B `dbt build` after the 3 Nov file: exits non-zero; accepted_values on stg_shop__orders.order_status FAILS (1 unexpected value)",
          bb["rc"] != 0 and tst is not None and tst[0] == "fail" and tst[1] == 1, f"rc {bb['rc']} | {tst} | {bb['summary']}")
    check("04 B every node downstream of stg_shop__orders is SKIPPED (fct_orders, fct_daily_revenue, int_orders__status_applied, orders_snapshot, fct_daily_revenue_events)",
          all(v == "skipped" for v in skipped.values()), f"{skipped}")
    after = B.state()
    check("05 B the four tables are row-for-row identical to before the file arrived (fct_orders 5,163 rows, no 2 Nov orders, no chargeback)",
          after == before and len(after["dbt_dev.fct_orders"]) == 5163
          and B.q("select count(*) from dbt_dev.fct_orders where order_status = 'chargeback' or cast(ordered_at as date) = date '2026-11-02'")[0][0] == 0,
          f"identical {after == before}; fct_orders {len(after['dbt_dev.fct_orders'])}")
    live = B.q("select count(*) from dbt_dev.stg_shop__orders where order_status = 'chargeback'")[0][0]
    check("06 B the staging VIEW already shows the 3 chargeback rows (views read raw live; only tables are protected)",
          live == 3, f"stg_shop__orders chargeback rows {live}")
    m = re.search(r"Done\. PASS=(\d+) WARN=(\d+) ERROR=(\d+) SKIP=(\d+)", bb["log"])
    check("07 B build summary is exactly PASS=12 WARN=0 ERROR=1 SKIP=17 (TOTAL=30)", bool(m) and m.groups() == ("12", "0", "1", "17"),
          m.group(0) if m else "no summary")

    # pass R: dbt run, then dbt test
    R = Env("R")
    R.chapter4_end(); rbefore = R.state(); R.load(DAY4, "orders")
    rr = R.dbt("run")
    fo = R.q("select count(*), count(*) filter (where order_status = 'chargeback'), sum(amount_gbp) filter (where order_status = 'chargeback') from dbt_dev.fct_orders")[0]
    nov2 = R.q("select orders_placed, completed_orders, completed_revenue_gbp, refunded_gbp from dbt_dev.fct_daily_revenue where order_date = date '2026-11-02'")
    check("08 R `dbt run` exits 0 with exactly 7 models succeeding (PASS=7) and the tables now hold the 3 chargeback orders: fct_orders 5,313 rows incl. 3 'chargeback' (£464.26)",
          rr["rc"] == 0 and fo == (5313, 3, D("464.26")) and "PASS=7 WARN=0 ERROR=0 SKIP=0" in str(rr["summary"]), f"rc {rr['rc']} | {rr['summary']} | {fo}")
    check("09 R fct_daily_revenue gains 2 Nov: 150 orders placed, 129 completed, £16,432.54 completed revenue, £963.69 refunded — the 3 chargebacks are counted as orders but in neither revenue column",
          nov2 == [(150, 129, D("16432.54"), D("963.69"))],
          f"{nov2}")
    rt = R.dbt("test")
    t2 = rt["by"].get("ORDER_STATUS_TEST"); rec = rt["by"].get("assert_daily_revenue_reconciles_to_raw")
    check("10 R `dbt test` afterwards: exits non-zero, accepted_values FAILS — after fct_orders was already updated and fct_daily_revenue rebuilt; the revenue reconciliation test still PASSES",
          rt["rc"] != 0 and t2 and t2[0] == "fail" and rec and rec[0] == "pass", f"rc {rt['rc']} | {t2} | reconcile {rec}")
    check("11 R the snapshot and the event mart are unchanged by `dbt run` (run does not run snapshots)",
          R.state()["dbt_dev.orders_snapshot"] == rbefore["dbt_dev.orders_snapshot"]
          and R.state()["dbt_dev.fct_daily_revenue_events"] == rbefore["dbt_dev.fct_daily_revenue_events"], "snapshot/event mart identical")

    # pass W: severity warn
    W = Env("W", warn=True)
    W.chapter4_end(); W.load(DAY4, "orders")
    wb = W.dbt("build")
    wt = wb["by"].get("ORDER_STATUS_TEST")
    wfo = W.q("select count(*) filter (where order_status = 'chargeback') from dbt_dev.fct_orders")[0][0]
    wsn = W.q("select count(*) from dbt_dev.orders_snapshot where order_status = 'chargeback' and dbt_valid_to is null")[0][0]
    wm = re.search(r"Done\. PASS=(\d+) WARN=(\d+) ERROR=(\d+) SKIP=(\d+)", wb["log"])
    check("12 W same test at severity warn: `dbt build` exits 0 with exactly PASS=29 WARN=1 ERROR=0 SKIP=0; fct_orders and the snapshot take the 3 chargeback rows",
          wb["rc"] == 0 and wt and wt[0] == "warn" and bool(wm) and wm.groups() == ("29", "1", "0", "0")
          and wfo == 3 and wsn == 3, f"rc {wb['rc']} | {wt} | {wm.group(0) if wm else ''} | fct_orders cb {wfo} | snapshot cb {wsn}")

    print(f"versions: {subprocess.run([DBT, '--version'], capture_output=True, text=True).stdout.split(chr(10))[1].strip()} | duckdb {duckdb.__version__}")
    ok = 0
    for n, good, det in checks:
        ok += good
        print(f"{'PASS' if good else 'FAIL'} {n}: {det}")
    print(f"{ok}/{len(checks)}")
    return 0 if ok == len(checks) else 1

if __name__ == "__main__":
    sys.exit(main())
