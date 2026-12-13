"""Independent summary audit. Uses only the standard library and aggregate CSVs.

Run python crosscheck.py [path/to/data] to print JSON. No disk writes.
"""
import csv
import datetime as dt
import json
import math
import statistics as s
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[1]) if len(sys.argv)>1 else HERE / "data"
if not __debug__: raise RuntimeError("Use Python without -O to run the assertions.")
def read(stem):
    with (DATA / (stem + '.csv')).open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source))


def check(a, b):
    if abs(a - float(b)) > 1e-10 or not math.isfinite(a - float(b)):
        raise ValueError(f'{a} != {b}')


def median_columns(rows):
    return {k: s.median(row[k] for row in rows) for k in rows[0]}


def mean_se(x):
    avg = s.fmean(x)
    v = [z - avg for z in x]
    # Bartlett Newey-West lag 3, as the sum of squares of rolling four-period totals.
    padded = [0.] * 3 + v + [0.] * 3
    se = math.sqrt(sum(sum(padded[i:i + 4]) ** 2 for i in range(len(v) + 3))) / (2 * len(v))
    return avg, se


report = {}
raw = read('portfolio_nav')
days = ['2018-07-31'] + [r['date'] for r in raw]
assert days == sorted(set(days)) and len(days) == 1984
years = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(days[0])).days / 365.25
nav = {k: [1.] + [float(r[k]) for r in raw] for k in raw[0] if k != 'date'}
assert len(nav) == 125
ref = {r['scenario'] + '/' + r['strategy']: r for r in read('portfolio_reference') if r['period'] == 'all'}
rr = {r['scenario']: r for r in read('portfolio_ranges') if r['period'] == 'all'}
met = {}
for k, v in nav.items():
    high = 1.
    mdd = 0.
    for i, a in enumerate(v):
        high = max(high, a)
        if (high - a) / high > mdd:
            mdd = (high - a) / high
            bottom, peak = i, v.index(high)
    assert (days[peak], days[bottom]) == (ref[k]['peak'], ref[k]['trough'])
    if k == 'main/V':
        p, t = peak, bottom
    returns = [b / a - 1 for a, b in zip(v, v[1:])]
    vol = s.stdev(returns) * math.sqrt(252)
    met[k] = dict(annual=math.expm1(math.log(v[-1]) / years), mdd=mdd, vol=vol,
                  sharpe=252 * s.fmean(returns) / vol, net_multiple=v[-1])
    for field, value in met[k].items():
        check(value, ref[k][field])
fixed = {r['strategy']: r for r in read('fixed_window')}
for branch, r in fixed.items():
    v = nav['main/' + branch]
    net = v[t] / v[p] - 1
    check(net, r['net'])
    check(net, float(r['gross']) - float(r['fees']))
    check(net + met['main/V']['mdd'], r['net_minus_V'])
    met['main/' + branch]['fixed_net'] = net
assert {k for k in nav if k.startswith('main/')} == {'main/' + k for k in fixed}
report['peak_trough_V'] = [days[p], days[t]]
report['main'] = {k: met['main/' + k] for k in ['V', 'L', 'A']}
for family in ['R', 'U']:
    paths = [k for k in nav if k.startswith('main/' + family + '_fn_')]
    assert len({tuple(nav[k]) for k in paths}) == len(paths) == 6
    for k in paths:
        assert nav[k] == nav[k.replace('_fn_', '_ofdi_')]
    report['main'][family + '_median'] = median_columns([met[k] for k in paths])
    report['main'][family + '_better_than_L'] = {
        'annual': sum(met[k]['annual'] > met['main/L']['annual'] for k in paths),
        'mdd': sum(met[k]['mdd'] < met['main/L']['mdd'] for k in paths)}
report['main']['R_fixed_improvement'] = met['main/V']['mdd'] + report['main']['R_median']['fixed_net']
report['sensitivity'] = {}
for conf, r in rr.items():
    paths = [k for k in nav if k.startswith(conf + '/R_')]
    base = met[conf + '/V']
    annual = [met[k]['annual'] - base['annual'] for k in paths]
    dd = [base['mdd'] - met[k]['mdd'] for k in paths]
    sizes = [x for x in read('target_counts') if x['config'] == conf]
    assert len(sizes) == 98
    stats = dict(annual_gain_median=s.median(annual), mdd_reduction_median=s.median(dd),
                 higher_return=sum(a > 0 for a in annual), better_mdd=sum(x > 0 for x in dd))
    for field, value in stats.items():
        check(value, r[field])
    stats['reduced_target_months'] = sum(x['actual'] != x['requested'] for x in sizes)
    report['sensitivity'][conf] = stats
boot = [r for r in read('bootstrap_reference') if r['period'] == 'all' and r['strategy'].startswith('R_fn_')]
assert len(boot) == 6 and all(r['months'] == '99' and r['draws'] == '2000' for r in boot)
report['bootstrap_review'] = dict(across_zero=sum(float(r['low']) < 0 < float(r['high']) for r in boot),
                                  negative_medians=sum(float(r['median']) < 0 for r in boot))
assert len({day[:7] for day in days[1:]}) == 99
baseline = {r['strategy']: r for r in read('baseline_portfolios') if r['scenario'] == 'main' and r['period'] == 'all'}
baseline_r = [row for k,row in baseline.items() if k.startswith('R_')]
report['baseline_from_metrics'] = dict(
    mdd_reduction_median=float(baseline['V']['mdd']) - s.median(float(r['mdd']) for r in baseline_r),
    annual_gain_median=s.median(float(r['annual']) for r in baseline_r) - float(baseline['V']['annual']))
baseline_ref = next(r for r in read('baseline_ranges') if r['period']=='all' and r['scenario']=='main')
for k, x in report['baseline_from_metrics'].items():
    check(x, baseline_ref[k])
common = [r for r in read('event_summary') if r['factor']=='orth' and r['sample']=='common']
worse = [r for r in common if r['direction']=='恶化']
assert len({r['event_id'] for r in common}) == len(common) == 9 and len(worse)==5
report['events_from_summaries'] = dict(available=len(common), worsening=len(worse),
    positive_worsening_median=sum(float(r['spread_med'])>0 for r in worse))
report['strict'] = {}
group_risks = []
monthly = [r for r in read('factor_months') if r['outcome'] == 'strict']
branches = sorted({r['scenario'] for r in monthly})
assert len(branches) == 12
span = {'full': (2018, 2026), 'early': (2018, 2020), 'second': (2021, 2022),
        'third': (2023, 2024), 'last': (2025, 2026)}
for period, (lo, hi) in span.items():
    by_factor = {}
    series = {}
    for factor in ['raw', 'orth']:
        stats = []
        for branch in branches:
            group = sorted([r for r in monthly if r['factor'] == factor and r['scenario'] == branch
                           and lo <= int(r['entry_month'][:4]) <= hi], key=lambda x: x['entry_month'])
            assert len({r['entry_month'] for r in group}) == len(group)
            ic = [float(r['rank_ic']) for r in group]
            spread = [float(r['q1']) - float(r['q5']) for r in group]
            series[factor, branch] = (ic, [r['entry_month'] for r in group])
            a, se = mean_se(ic)
            b, se2 = mean_se(spread)
            if period == 'full' and factor == 'orth':
                risk = {}
                penalty = s.fmean(2 - int(r['n1'])/int(r['assigned1']) - int(r['n5'])/int(r['assigned5'])
                                  for r in group)
                risk['low_minus_high_missing_favorable_30pp'] = b + .30 * penalty
                for j in [1, 5]:
                    ret = [float(r[f'q{j}']) for r in group]
                    risk[f'vol{j}'] = s.stdev(ret) * math.sqrt(12)
                    wealth = top = 1.
                    dd = 0.
                    for change in ret:
                        wealth *= 1 + change
                        top = max(top, wealth)
                        dd = max(dd, 1 - wealth/top)
                    risk[f'dd{j}'] = dd
                group_risks.append(risk)
            stats.append(dict(ic_mean_median=a, low_high_mean_median=b, cumulative_ic_median=sum(ic),
                              ic_ci_above=int(a > 1.96 * se), spread_ci_below=int(b < -1.96 * se2),
                              months=len(group), n=sum(int(r['n']) for r in group),
                              **{f'q{i}_geo_median': math.expm1(12 * s.fmean(math.log1p(float(r[f'q{i}'])) for r in group))
                                 for i in range(1, 6)}))
        medians = median_columns(stats)
        summary = next(r for r in read('factor_ranges') if r['outcome'] == 'strict'
                       and r['factor'] == factor and r['period'] == period)
        for key in medians:
            if key in ['ic_ci_above', 'spread_ci_below']:
                medians[key] = sum(x[key] for x in stats)
            check(medians[key], summary[key])
        by_factor[factor] = medians
    paired = []
    for branch in branches:
        a, dates = series['orth', branch]
        b, other = series['raw', branch]
        assert dates == other
        paired.append(mean_se([u - v for u, v in zip(a, b)]))
    by_factor['paired_delta_ic_median'] = s.median(x for x, _ in paired)
    by_factor['paired_delta_ci_above_zero'] = sum(x > 1.96 * se for x, se in paired)
    report['strict'][period] = by_factor
report['strict_full_orth_monthly_group_risk'] = dict(
    medians=median_columns(group_risks),
    low_smaller_dd=sum(x['dd1'] < x['dd5'] for x in group_risks),
    low_smaller_vol=sum(x['vol1'] < x['vol5'] for x in group_risks),
    negative_even_if_missing_favorable=sum(x['low_minus_high_missing_favorable_30pp']<0 for x in group_risks))
print(json.dumps(report, ensure_ascii=False, indent=2))
