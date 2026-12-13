"""Recompute the quality-value comparisons from aggregate daily NAVs only.

Run with Python, NumPy and pandas. The input already includes trading costs.
All differences are in decimal units. A positive mdd_reduction means that
the left strategy in a pair lost less from peak to trough than the right one.
"""
from pathlib import Path
from itertools import product
import argparse
import math

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
BASE = pd.Timestamp("2018-07-31")
SPLIT = pd.Timestamp("2022-01-01")
CONFIGS = ("main", "hold20", "hold30", "filter20", "filter40",
           "cost10bp", "cost30bp", "terminal_zero")
BRANCHES = tuple("_".join(x) for x in product(
    ("fn", "ofdi"), ("d0", "m1", "p1"), ("f0", "native")))
PAIRS = ("D-C", "B-A", "C-A", "D-B")
CONTROLS = ("E-A", "F-E", "C-F", "C-E", "G-C", "D-G")
PERIODS = ("all", "pre2022", "from2022")
DIFFERENCES = ("annual_gain", "mdd_reduction", "vol_change", "sharpe_gain")
SEED, DRAWS, BLOCK = 20261203, 2000, 6


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pair_plan(config):
    """Each comparison aligns the income source, timing and fill convention."""
    for pair in PAIRS + (CONTROLS if config == "main" else ()):
        sides = pair.split("-")
        varying = any(side in ("B", "D") for side in sides)
        for branch in BRANCHES if varying else ("single",):
            yield (pair, branch, *(s + "_" + branch if s in ("B", "D") else s for s in sides))


def read_nav(path):
    table = pd.read_csv(path, encoding="utf-8-sig", float_precision="round_trip")
    dates = pd.DatetimeIndex(pd.to_datetime(table.pop("date"), format="%Y-%m-%d"))
    expected = {f"{config}/{s}" for config in CONFIGS
                for _, _, left, right in pair_plan(config) for s in (left, right)}
    require(set(table.columns) == expected,
            f"Unexpected or missing columns: {sorted(set(table.columns) ^ expected)}")
    require(len(dates) == 1983 and dates.is_unique and dates.is_monotonic_increasing
            and dates[0] == pd.Timestamp("2018-08-01") and dates[-1] == pd.Timestamp("2026-10-08"),
            "Expected 1,983 ordered trading days, 2018-08-01 through 2026-10-08")
    require(len(dates.to_period("M").unique()) == 99, "Incomplete monthly coverage")
    values = table.to_numpy(dtype=float)
    require(np.isfinite(values).all() and (values > 0).all(), "Invalid daily NAV")
    table.index = dates
    # Keep the first paid trading day. Subperiods use the previous close.
    table.loc[BASE] = 1.0
    return table.sort_index()


def windows(nav):
    cut = nav.index.searchsorted(SPLIT)
    return {"all": nav, "pre2022": nav.iloc[:cut], "from2022": nav.iloc[cut-1:]}


def measures(dates, nav):
    ret = nav[1:] / nav[:-1] - 1
    multiple = nav[-1] / nav[0]
    std = ret.std(ddof=1)
    loss = 1 - nav / np.maximum.accumulate(nav)
    valley = int(loss.argmax())
    peak = int(nav[:valley+1].argmax())
    recovery = np.flatnonzero(nav[valley:] >= nav[peak] - 1e-12)
    return dict(start=dates[1].date(), end=dates[-1].date(), sessions=len(ret),
                net_multiple=multiple, annual=multiple**(365.25/(dates[-1]-dates[0]).days) - 1,
                vol=std*math.sqrt(252), sharpe=ret.mean()/std*math.sqrt(252) if std else np.nan,
                mdd=loss[valley], peak=dates[peak].date(), trough=dates[valley].date(),
                recovered=dates[valley + recovery[0]].date() if len(recovery) else "")


def compare(nav):
    results, differences, summaries = [], [], []
    for period, frame in windows(nav).items():
        for config in CONFIGS:
            # Count distinct observed pairs separately from named branches.
            by_key, identities = {}, {}
            for name in sorted(n for n in frame if n.startswith(config+"/")):
                strategy = name.split("/")[1]
                path = frame[name].to_numpy(dtype=float)
                item = measures(frame.index, path)
                by_key[strategy] = item
                identities[strategy] = (path/path[0]).tobytes()
                results.append(dict(config=config, strategy=strategy, period=period, **item))
            groups, paths = {}, {}
            for pair, branch, key, reference in pair_plan(config):
                left, right = by_key[key], by_key[reference]
                item = dict(config=config, period=period, pair=pair, branch=branch,
                            strategy=key, reference=reference,
                            annual_gain=left["annual"]-right["annual"],
                            mdd_reduction=right["mdd"]-left["mdd"],
                            vol_change=left["vol"]-right["vol"],
                            sharpe_gain=left["sharpe"]-right["sharpe"])
                differences.append(item)
                groups.setdefault(pair, []).append(item)
                paths.setdefault(pair, set()).add((identities[key], identities[reference]))
            for pair, group in groups.items():
                dd = np.array([r["mdd_reduction"] for r in group]) > 0
                gain = np.array([r["annual_gain"] for r in group]) > 0
                line = dict(config=config, period=period, pair=pair, branches=len(group),
                            unique_pairs=len(paths[pair]), better_mdd=dd.sum(),
                            higher_return=gain.sum(), both=(dd & gain).sum())
                for col in DIFFERENCES:
                    a = [r[col] for r in group]
                    for stat in ("min", "median", "max"):
                        line[f"{col}_{stat}"] = getattr(np, stat)(a)
                summaries.append(line)
    return pd.DataFrame(results), pd.DataFrame(differences), pd.DataFrame(summaries)


def block_indices(dates, rng):
    """Sample contiguous calendar months, wrapping at the sample boundary."""
    periods = dates.to_period("M")
    edges = np.flatnonzero(periods[1:] != periods[:-1]) + 1
    chunks = np.split(np.arange(len(dates), dtype=np.int32), edges)
    n = len(chunks)
    starts = rng.integers(0, n, size=(DRAWS, math.ceil(n/BLOCK)))
    plans = ((starts[:, :, None] + np.arange(BLOCK)) % n).reshape(DRAWS, -1)[:, :n]
    rows = [np.concatenate([chunks[i] for i in plan]) for plan in plans]
    # -1 points to the neutral multiplier at the end of the return vector.
    idx = np.full((DRAWS, max(map(len, rows))), -1, dtype=np.int32)
    for j, row in enumerate(rows):
        idx[j, :len(row)] = row
    return n, idx


def replay(growth, idx, year_power):
    gross = np.r_[growth, 1.]
    loss = np.empty(len(idx))
    terminal = np.empty(len(idx))
    # Batching avoids materializing several 2,000 x 2,000 matrices at once.
    for i in range(0, len(idx), 128):
        ix = slice(i, i+128)
        paths = gross[idx[ix]]
        np.cumprod(paths, axis=1, out=paths)
        terminal[ix] = paths[:, -1]
        peaks = np.maximum(paths, 1.)
        np.maximum.accumulate(peaks, axis=1, out=peaks)
        paths /= peaks
        loss[ix] = 1 - paths.min(axis=1)
    # Each sampled sequence covers the same number of months. Use the fixed
    # original calendar length for both sides instead of counting sampled days.
    return loss, terminal**year_power - 1


def bootstrap(nav):
    rng = np.random.default_rng(SEED)
    result = []
    parts = windows(nav)
    for period in ("all", "from2022"):
        frame = parts[period]
        power = 365.25 / (frame.index[-1]-frame.index[0]).days
        months, idx = block_indices(frame.index[1:], rng)
        by_key, cache = {}, {}
        for name in sorted(n for n in frame if n.startswith("main/")):
            series = frame[name].to_numpy(dtype=float)
            changes = series[1:]/series[:-1]
            identity = changes.tobytes()
            if identity not in cache:
                cache[identity] = replay(changes, idx, power)
            by_key[name.split("/")[1]] = cache[identity]
        for pair, branch, key, reference in pair_plan("main"):
            loss, annual = by_key[key]
            loss_ref, annual_ref = by_key[reference]
            reduction, gain = loss_ref-loss, annual-annual_ref
            values = dict(config="main", period=period, pair=pair, branch=branch,
                          strategy=key, reference=reference, months=months, draws=DRAWS)
            for label, draws in (("mdd", reduction), ("annual", gain)):
                limits = np.percentile(draws, [2.5, 50, 97.5])
                for tag, value in zip(("low", "median", "high"), limits):
                    values[f"{label}_{tag}"] = value
            values.update(p_smaller_dd=(reduction > 0).mean(), p_higher_net=(gain > 0).mean())
            result.append(values)
    return pd.DataFrame(result)


def run(source, destination):
    nav = read_nav(source)
    outputs = dict(zip(("metrics", "comparisons", "summary"), compare(nav)))
    outputs["bootstrap"] = bootstrap(nav)
    destination.mkdir(exist_ok=True, parents=True)
    for name, table in outputs.items():
        require(len(table) > 0, name)
        table.to_csv(destination/(name+".csv"), index=False, encoding="utf-8", lineterminator="\n")
        print(name, len(table))
    return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"build",
                        help="Output directory for the four aggregate tables")
    args = parser.parse_args()
    run(ROOT/"data"/"nav.csv", args.out)
