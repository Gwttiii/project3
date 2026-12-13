"""Aggregate target-list profiles and out-of-ranking-window growth. Inputs contain no security rows."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
BASE=Path(__file__).resolve().parent
def run(folder,destination):
    def get(stem):return pd.read_csv(folder/(stem+'.csv'),float_precision='round_trip')
    cov,prof,nxt,trading,m=map(get,['coverage','profiles','next_year','trading','metrics'])
    c=cov.query("config=='main'").sort_values('formation_date')
    assert len(c)==98 and c.actual.min()==15 and c.complete.sum()==49678 and (c.actual<25).sum()==7
    assert prof.groupby('strategy').size().eq(98).all()
    assert nxt.groupby('strategy').size().eq(78).all()
    assert (nxt.formation_date<'2025-01-01').all()
    assert not prof.duplicated(['formation_date','strategy']).any()
    assert not nxt.duplicated(['formation_date','strategy']).any()
    assert (prof.n==prof.formation_date.map(c.set_index('formation_date').actual)).all()
    assert (nxt.n==nxt.formation_date.map(c.set_index('formation_date').actual)).all()
    g=prof.groupby('strategy').median(numeric_only=True)
    g['next_growth']=nxt.groupby('strategy').median_sales_growth.median()
    g['next_total']=nxt.groupby('strategy').n.sum()
    g['next_observed']=nxt.groupby('strategy')['observed'].sum()
    g=g.join(trading.query("config=='main'").set_index('strategy').drop(columns='config'))
    assert g.notna().all().all()
    v=m.query("config=='main' and period=='all'").set_index('strategy')
    g=g.join(v[['annual','vol','sharpe','mdd','net_multiple']])
    assert len(g)==29 and np.isfinite(g.to_numpy()).all()
    summary=g.groupby(g.index.str[0]).median()
    summary.index.name='group'
    destination.mkdir(exist_ok=True,parents=True)
    for frame,name in [(g,'strategy_profiles'),(summary,'group_profiles')]:
        frame.to_csv(destination/(name+'.csv'),lineterminator='\n')
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=BASE/'build')
    a=p.parse_args()
    print(run(BASE/'data',a.out)[['annual','mdd','roe','rev_yoy','next_growth']].round(5).to_string())

