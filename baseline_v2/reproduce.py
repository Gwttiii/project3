"""Recompute aggregate factors and portfolio metrics with Python's standard library."""
import argparse
import csv
import hashlib
import json
import math
import statistics as stats
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
BASE = date(2018, 7, 31)
SPLIT = date(2022, 1, 1)
PERIODS = {"full": ("2018-01","2026-10"), "pre2022": ("2018-01","2021-12"), "from2022": ("2022-01","2026-10"),
           "early": ("2018-01","2020-12"), "second": ("2021-01","2022-12"), "third": ("2023-01","2024-12"), "last": ("2025-01","2026-10"),
           "original_window": ("2020-03","2026-10"), "extension_only": ("2018-01","2020-02")}

def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def write(output, name, values):
    with (output / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(values[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(values)


def verify_inputs():
    manifest = json.loads((DATA / "sha256.json").read_text(encoding="utf-8"))
    require(sorted(manifest) == sorted(p.name for p in DATA.glob("*.csv")), "Manifest file list")
    for name, digest in manifest.items():
        require(hashlib.sha256((DATA / name).read_bytes()).hexdigest() == digest, f"Checksum failed for {name}")


def drawdown(dates, levels):
    """First maximum loss from the running peak, including initial capital."""
    require(len(levels) == len(dates) and len(dates) > 1, "Drawdown dimensions")
    high = peak = trough = 0
    loss = 0.0
    for i, value in enumerate(levels):
        require(math.isfinite(value) and value > 0, "Invalid NAV")
        if value > levels[high]:
            high = i
        dip = 1 - value / levels[high]
        if dip > loss:
            peak, trough, loss = high, i, dip
    recovered = next((dates[i] for i in range(trough, len(dates))
                      if levels[i] >= levels[peak] - 1e-12), "")
    return dict(mdd=loss, peak=dates[peak], trough=dates[trough], recovered=recovered)


def measures(dates, levels):
    require(all(a < b for a, b in zip(dates, dates[1:])), "Date order")
    result = drawdown(dates, levels)
    returns = [b / a - 1 for a, b in zip(levels, levels[1:])]
    scale = math.sqrt(252)
    sd = stats.stdev(returns)
    multiple = levels[-1] / levels[0]
    result.update(start=dates[1], end=dates[-1], sessions=len(returns),
                  net_multiple=multiple, cumulative_return=multiple - 1,
                  annual=multiple ** (365.25 / (dates[-1] - dates[0]).days) - 1,
                  vol=sd * scale, sharpe=stats.fmean(returns) / sd * scale if sd else None)
    return result


def load_nav():
    dates, series = [BASE], {}
    for record in rows("portfolio_nav.csv"):
        dates.append(date.fromisoformat(record.pop("date")))
        for key, text in record.items():
            series.setdefault(key, [1.0]).append(float(text))
    require(len(dates) == 1984 and len(series) == 125, "Portfolio panel dimensions")
    return dates, series


def portfolios():
    dates, series = load_nav()
    cut = next(i for i, dt in enumerate(dates) if dt >= SPLIT)
    out = []
    for key, levels in series.items():
        variant, strategy = key.split("/")
        for name, part in [("all", slice(None)), ("pre2022", slice(None, cut)),
                           ("from2022", slice(cut - 1, None))]:
            out.append(dict(scenario=variant, strategy=strategy, period=name,
                            **measures(dates[part], levels[part])))
    return out


def hac(series):
    """Bartlett-weighted Newey-West standard error of a monthly mean."""
    n = len(series)
    u = [x - stats.fmean(series) for x in series]
    lag = min(3, n - 1)
    variance = sum(x*x for x in u)
    for k in range(1, lag + 1):
        variance += 2 * (1 - k / (lag + 1)) * sum(x*y for x, y in zip(u[k:], u))
    return math.sqrt(max(0, variance)) / n


def factors():
    groups = defaultdict(list)
    for row in rows("factor_months.csv"):
        groups[row["outcome"], row["factor"], row["scenario"]].append(row)
        for name, key in [("assigned", "total"), ("n", "n")]:
            require(sum(int(row[name+str(q)]) for q in range(1, 6)) == int(row[key]), "Group sizes")
    require(len(groups) == 72, "Factor branches")
    out = []
    for (outcome, factor, scenario), values in sorted(groups.items()):
        values.sort(key=lambda row: row["entry_month"])
        count = 99 if outcome == "month" else 98
        require(len({r["entry_month"] for r in values}) == len(values) == count, "Factor months")
        for name, (lo, hi) in PERIODS.items():
            g = [r for r in values if lo <= r["entry_month"][:7] <= hi]
            ic = [float(r["rank_ic"]) for r in g]
            lh = [float(r["q1"]) - float(r["q5"]) for r in g]
            row = dict(outcome=outcome, factor=factor, scenario=scenario, period=name,
                       first=g[0]["entry_month"], last=g[-1]["entry_month"], months=len(g),
                       scheduled=sum(int(r["total"]) for r in g), n=sum(int(r["n"]) for r in g),
                       cumulative_ic=math.fsum(ic), ic_mean=stats.fmean(ic), ic_hac_se=hac(ic),
                       low_high_mean=stats.fmean(lh), low_high_hac_se=hac(lh))
            for q in range(1, 6):
                level = math.prod(1 + float(r[f"q{q}"]) for r in g)
                row[f"q{q}_geo"] = level ** (12 / len(g)) - 1
            out.append(row)
    return out

def compare(values, reference, keys, tol=1e-10):
    index = {tuple(str(r[k]) for k in keys): r for r in values}
    require(len(index) == len(values), "Duplicate results")
    for ref in rows(reference):
        key = tuple(ref[k] for k in keys)
        got = index.pop(key)
        for field, expected in ref.items():
            val = got[field]
            ok = (math.isclose(val, float(expected), rel_tol=0, abs_tol=tol)
                  if isinstance(val, float) else str(val) == expected)
            require(ok, f"{key} {field} {val} != {expected}")
    require(not index, "Unexpected output keys")


def summary(results):
    main = {r["strategy"]: r for r in results if r["scenario"] == "main" and r["period"] == "all"}
    ref = main["V"]
    branches = [r for k, r in main.items() if k.startswith("R_")]
    require(len(branches) == 12, "Expected 12 R definitions")
    return dict(branches=len(branches), smaller_drawdown=sum(r["mdd"] < ref["mdd"] for r in branches),
                higher_return=sum(r["annual"] > ref["annual"] for r in branches),
                better_both=sum(r["mdd"] < ref["mdd"] and r["annual"] > ref["annual"] for r in branches),
                annual_V=ref["annual"], mdd_V=ref["mdd"],
                median_mdd_reduction=stats.median(ref["mdd"]-r["mdd"] for r in branches),
                median_annual_gain=stats.median(r["annual"]-ref["annual"] for r in branches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    verify_inputs()
    p, f = portfolios(), factors()
    compare(p, "portfolio_reference.csv", ["scenario", "strategy", "period"])
    compare(f, "factor_reference.csv", ["outcome", "factor", "scenario", "period"])
    result = summary(p)
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out, "portfolio_metrics.csv", p)
    write(args.out, "factor_metrics.csv", f)
    text = json.dumps(result, indent=2)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    print(f"PASS: {len(p)} portfolio periods and {len(f)} factor periods")
    print(text)


if __name__ == "__main__":
    main()
