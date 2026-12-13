"""Optional local replay. Reads licensed intermediate tables, emits only aggregate checks."""
import argparse
from pathlib import Path
from itertools import product

import duckdb
import numpy as np

from reproduce import require, rows, verify_inputs

EVENTS = ["_".join(t) for t in product(("m1", "d0", "p1"), ("f0", "native"))]
SCENARIOS = [s + "_" + e for s in ("fn", "ofdi") for e in EVENTS]
FILES = {
    "component": "v2_step3_refresh_20261213/expanded/balanced.parquet",
    "patch": "v2_step3_refresh_20261213/expanded/original_filing_overlay.csv",
    "cal": "v2_step2_20261211/daily_universe/data/csi300_calendar.parquet",
    "d": "v2_step2_20261211/daily_universe/data/daily_universe_observed_flags.parquet",
}


def ranks(x):
    """Average tied ranks for every column, indexed from zero."""
    out = np.empty(x.shape, float)
    for j, col in enumerate(x.T):
        _, idx, n = np.unique(col, return_inverse=True, return_counts=True)
        out[:, j] = (n.cumsum() - (n + 1) / 2)[idx]
    return out


def estimate(x):
    """First four columns are controls, followed by FN, OFDI, GPR and six event inputs."""
    n = len(x)
    require(x.shape == (n, 13) and n > 5 and np.isfinite(x).all(), "Components")
    rank = ranks(x[:, 4:])
    raw = np.column_stack([(rank[:, s] + rank[:, 2] + rank[:, 3 + e]) / (3 * (n - 1))
                           for s in range(2) for e in range(6)])
    controls = x[:, :4]
    low, high = np.quantile(controls, (0.01, 0.99), axis=0)
    clipped = np.clip(controls, low, high)
    z = (clipped - clipped.mean(0)) / clipped.std(0)
    design = np.column_stack((np.ones(n), z))
    beta, _, rank_n, _ = np.linalg.lstsq(design, raw, rcond=None)
    require(rank_n == 5, "Control rank")
    residual = raw - design @ beta
    residual[abs(residual) < 1e-12] = 0
    require(np.max(np.abs(design.T @ residual)) < 1e-7, "Orthogonality")
    return np.column_stack((raw, residual))


def verify_local(root):
    verify_inputs()
    db = duckdb.connect()
    db.execute("set threads=2")
    for name, relative in FILES.items():
        path = root / relative
        require(path.is_file(), "Missing authorized input " + relative)
        if path.suffix == ".csv":
            db.read_csv(str(path), all_varchar=True).create_view(name)
        else:
            db.from_parquet(str(path)).create_view(name)
    # No next-period outcomes enter this sample or its percentile groups.
    db.execute("""
        create temp table x as
        select b.stock_code,b.formation_date::date as fd,b.log_mcap,b.log_pb,b.volatility60,b.momentum_12_2_ratio,
        coalesce(p.verified_fraction::double,b.fn_value) as fn,
        coalesce(p.verified_fraction::double,b.ofdi_value) as ofdi,b.gpr_value,
        b.m1_f0_value,b.m1_native_value,b.d0_f0_value,b.d0_native_value,b.p1_f0_value,b.p1_native_value
        from component b left join patch p
        on b.stock_code=p.stock_code and b.formation_date=p.formation_date::date
        where b.latest_event_gate<=b.formation_date and b.signal_earliest_session_proxy>b.formation_date;
        create temp table calendar_months as
        select date_trunc('month',trade_date) as mm, max(trade_date) as fd,
        lead(min(trade_date)) over(order by mm) as first_day,
        lead(min(trade_date),2) over(order by mm) as last_day
        from cal group by 1;
        create temp table daily_window as
        select x.stock_code,x.fd,c.trade_date,m.first_day,m.last_day
        from x join calendar_months m using(fd)
        join cal c on c.trade_date between m.first_day and m.last_day;
        create temp table y as
        select w.stock_code,w.fd,product(1+d.Dretwd order by w.trade_date)
              filter(where w.trade_date>w.first_day)-1 as y
        from daily_window w left join d using(stock_code,trade_date)
        group by 1,2
        having bool_and(coalesce(d.Filling=0 and
              (w.trade_date not in (w.first_day,w.last_day) or d.Dnshrtrd>0) and
              (w.trade_date=w.first_day or (isfinite(d.Dretwd) and d.Dretwd>=-1))
              and not d.data_quarantine_post_D_fill and not d.after_snapshot_D_status_date,false))
    """)
    counts = db.execute("select count(*),count(distinct (stock_code,fd)),count(distinct fd) from x").fetchall()[0]
    require(counts == (72175, 72175, 100), "Input scope")
    expected = {(r["entry_month"], r["factor"], r["scenario"]): r
                for r in rows("factor_months.csv") if r["outcome"] == "strict"}
    months = db.sql("select fd, first_day from calendar_months where fd in (select fd from x) and last_day is not null order by fd").fetchall()
    maxgap = 0.0
    checked = 0
    for fd, enter in months:
        data = db.execute("""
            select x.* exclude(stock_code,fd), y.y from x left join y using(stock_code,fd)
            where fd=? order by stock_code""", [fd]).fetchall()
        panel = np.array(data, float)
        scores = estimate(panel[:, :-1])
        groups = np.minimum(5, 1 + np.floor(5 * (ranks(scores) / (len(panel) - 1))))
        observed = np.isfinite(panel[:, -1])
        outcome = panel[observed, -1]
        checked += len(outcome)
        all_ranks = ranks(np.column_stack((scores[observed], outcome)))
        corr = np.corrcoef(all_ranks.T)[-1, :-1]
        for j in range(24):
            key = (enter.replace(day=1).isoformat(), "raw" if j < 12 else "orth", SCENARIOS[j % 12])
            row = expected.pop(key)
            require(int(row["n"]) == len(outcome) and int(row["total"]) == len(scores), str(key))
            maxgap = max(maxgap, abs(corr[j] - float(row["rank_ic"])))
            for q in range(1, 6):
                which = groups[:, j] == q
                require(int(row[f"assigned{q}"]) == which.sum(), str(key))
                require(int(row[f"n{q}"]) == which[observed].sum(), str(key))
                mean = np.mean(outcome[which[observed]])
                maxgap = max(maxgap, abs(mean - float(row[f"q{q}"])))
    require(maxgap < 1e-10 and checked == 69069 and not expected, f"Reconstruction gap {maxgap}")
    print(f"PASS: {checked} observed stock-months, {len(months)*24} strict tests, max gap {maxgap:.2g}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", type=Path)
    verify_local(parser.parse_args().outputs)

