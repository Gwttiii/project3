"""Optional six-month circular block bootstrap, recomputed from aggregate NAVs."""
from collections import defaultdict
from math import ceil

import numpy as np

from reproduce import ROOT, SPLIT, compare, load_nav, verify_inputs, write


def bootstrap():
    verify_inputs()
    dates, series = load_nav()
    rng = np.random.default_rng(20261203)
    names = ["A", "L"] + [n.split("/")[1] for n in series if n.startswith("main/R_")]
    draws = 2000
    result = []
    for period in ("all", "from2022"):
        groups = defaultdict(list)
        for i, d in enumerate(dates[1:]):
            if period == "all" or d >= SPLIT:
                groups[d.year, d.month].append(i)
        blocks = list(groups.values())
        n = len(blocks)
        offsets = rng.integers(0, n, size=(draws, ceil(n / 6)))
        plans = ((offsets[:, :, None] + np.arange(6)) % n).reshape(draws, -1)[:, :n]
        # Draw months jointly across strategies. Preserve trading-day order inside a month.
        paths = [np.concatenate([blocks[j] for j in plan]) for plan in plans]
        entries = np.full((draws, max(map(len, paths))), -1, dtype=np.int32)
        for i, path in enumerate(paths):
            entries[i, :len(path)] = path

        def evaluate(key):
            nav = np.array(series["main/" + key])
            multipliers = np.append(nav[1:] / nav[:-1], 1.0)
            values = np.cumprod(multipliers[entries], axis=1)
            peaks = np.maximum.accumulate(np.maximum(values, 1.0), axis=1)
            return 1 - (values / peaks).min(axis=1), values[:, -1]

        dd_v, wealth_v = evaluate("V")
        for key in names:
            dd, wealth = evaluate(key)
            diff = dd_v - dd
            low, middle, high = np.percentile(diff, [2.5, 50, 97.5])
            result.append(dict(period=period, strategy=key, months=n, draws=draws,
                               low=low, median=middle, high=high,
                               p_smaller_dd=(diff > 0).mean(), p_higher_net=(wealth > wealth_v).mean()))
    compare(result, "bootstrap_reference.csv", ["period", "strategy"])
    (ROOT / "build").mkdir(exist_ok=True)
    write(ROOT / "build", "bootstrap.csv", result)
    print(f"PASS: {len(result)} paired bootstrap summaries, {draws} draws each")


if __name__ == "__main__":
    bootstrap()
