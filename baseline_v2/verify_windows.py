"""Reconcile both fixed-window return differences to daily NAV and accounting components."""
from statistics import mean, median
from math import isclose
from reproduce import rows, verify_inputs, require
def check(a, b):
    require(isclose(a, b, abs_tol=1e-10,rel_tol=0), f"Difference {a} vs {b}")
def main():
    verify_inputs()
    nav = {r['date']:r for r in rows('portfolio_nav.csv')}
    def path(d1,d2,k):
        col = 'main/'+k
        return float(nav[d2][col])/float(nav[d1][col])-1
    pieces = ['only_value_reversed','only_filter','shared','fee_saving']
    material = list(rows('window_attribution.csv'))
    require(len(material)==14,'Expected two windows')
    for file in ('portfolio_reference.csv','baseline_portfolios.csv'):
        ref, = [r for r in rows(file) if r['strategy']=='V' and r['period']=='all' and r['scenario']=='main']
        a,b = ref['peak'], ref['trough']
        records = [r for r in material if (r['peak'],r['trough'])==(a,b)]
        require({r['strategy'] for r in records}=={k.split('/')[1] for k in nav[a] if k.startswith('main/R_fn_')}|{'L'}, 'Missing branch')
        for r in records:
            require(sum(a<d<=b for d in nav)==int(r['days']),'Window days')
            v,f = path(a,b,'V'),path(a,b,r['strategy'])
            check(v,float(r['value_return']))
            check(f,float(r['filter_return']))
            check(f-v,float(r['advantage']))
            check(f-v,sum(float(r[p]) for p in pieces))
        paired = [r for r in records if r['strategy']!='L']
        net = [float(r['advantage']) for r in paired]
        print(a,b,'R-V mean and median, percentage points:',round(100*mean(net),5),round(100*median(net),5))
    print('PASS: 14 bridges to portfolio returns. Security-level decomposition requires the authorized replay.')
if __name__=='__main__':
    main()
