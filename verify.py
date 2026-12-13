"""Validate aggregate inputs, rerun paired comparisons and reconcile the drawdown window."""
from pathlib import Path
import hashlib, json
import pandas as pd
import numpy as np
import analyze, describe

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
OUT=ROOT/'build'

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def get(name, folder=DATA):
    return pd.read_csv(folder/(name+'.csv'),float_precision='round_trip')

def main():
    if not __debug__:
        raise RuntimeError('Run without -O.')
    h=json.loads((DATA/'sha256.json').read_text(encoding='utf-8'))
    assert h=={p.name:digest(p) for p in DATA.glob('*.csv')} and len(h)==14
    lock=json.loads((ROOT/'research/inputs.json').read_text(encoding='utf-8'))
    assert digest(ROOT/'research/backtest.py')==lock['engine']
    assert digest(ROOT/'docs/PROTOCOL.md')==lock['protocol']
    analyze.run(DATA/'nav.csv',OUT)
    describe.run(DATA,OUT)
    for file in ['metrics','comparisons','summary','bootstrap','strategy_profiles','group_profiles']:
        pd.testing.assert_frame_equal(get(file),get(file,OUT),check_exact=False,rtol=1e-10,atol=1e-11)
    nav=get('nav').set_index('date')
    assert nav.shape==(1983,211)
    c=nav['main/C']
    end=(1-c/c.cummax()).idxmax()
    start=c.loc[:end].idxmax()
    assert (start,end)==('2022-01-17','2024-02-05')
    table=get('window_compare').set_index('strategy')
    assert len(table)==29 and set(table.index)==set(get("strategy_profiles").strategy)
    for branch,t in table.iterrows():
        s=nav['main/'+branch]
        np.testing.assert_allclose([t.gross-t.fees,s.at[end]/s.at[start]-1], t.net,rtol=0,atol=1e-10)
    np.testing.assert_allclose(get('C_industry').gross_contribution.sum(),table.loc['C','gross'],atol=1e-10,rtol=0)
    z=get('bootstrap',OUT).query("period=='all' and pair=='D-C'")
    assert len(z)==12 and (z.draws==2000).all()
    for label in ['annual','mdd']:
        assert ((z[label+'_low']<0)&(z[label+'_high']>0)).all()
    print(get('group_profiles',OUT).set_index('group')[['annual','mdd','roe','rev_yoy','next_growth']].round(6))
    print('PASS aggregate checks: 14 files, 6 tables, 29 same-window returns, industry reconciliation.')
if __name__=='__main__':
    main()
