"""V3 selection stage. No holding-period returns enter feature construction or sorting."""
import sys, hashlib, json, datetime as dt, argparse
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import backtest as bt
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text(encoding='utf8'))
KEY=['formation_date','stock_code']
STAGE='pre_trade.json'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def save(p,obj):p.write_text(json.dumps(obj,indent=2,allow_nan=False,ensure_ascii=False,default=str)+'\n',encoding='utf8')
def put(p,g):g.to_parquet(p,compression='zstd',index=False)
def conn(root,inputs):
    if not __debug__: raise RuntimeError("Do not disable assertions")
    assert sha(HERE.parent/'docs/PROTOCOL.md')==LOCK['protocol'] and sha(HERE/'backtest.py')==LOCK['engine']
    c=duckdb.connect(config={'threads':3})
    for k in inputs:
        p=root/LOCK['paths'][k]
        assert sha(p)==LOCK['sha256'][k],k
        c.from_parquet(str(p)).create_view(k)
    return c
def rank(s):
    assert len(s)>1 and np.isfinite(s).all()
    return (s.rank(method='average')-1)/(len(s)-1)
def make_features(c,dest):
    # Annual consolidated reports, not YTD quarters. No future or unguarded correction observations.
    assert c.sql("""select count(*)-count(distinct (Stkcd,Accper,source_table)) from obs
       where eligible_current_snapshot_proxy_candidate and month(Accper)=12 and day(Accper)=31 and Typrep='A'""").fetchall()[0][0]==0
    assert c.sql("""select count(*) from obs where eligible_current_snapshot_proxy_candidate and month(Accper)=12 and
        (current_snapshot_available_from_market_date_proxy is null or company_report_announcement_date_proxy is null
         or current_snapshot_available_from_market_date_proxy<=company_report_announcement_date_proxy
         or current_snapshot_available_from_market_date_proxy<=latest_known_correction_disclosure_date)""").fetchall()[0][0]==0
    c.execute("""create temp table yrs as
select Stkcd stock_code,Accper as fy,max(current_snapshot_available_from_market_date_proxy) pub,
max(A001000000) assets,max(A003100000) parent_eq,max(B001100000) sales,max(B002000000) np_all,max(B002000101) np_parent,max(C001000000) opcf
from obs where eligible_current_snapshot_proxy_candidate and month(Accper)=12 and day(Accper)=31 and Typrep='A'
group by 1,2 having count(distinct source_table)=3;
create temp table usable as
select e.*,a.fy,a.pub as available, b.pub as prior_available,a.np_parent/((a.parent_eq+b.parent_eq)/2) roe,a.np_all/((a.assets+b.assets)/2) roa,
a.opcf/((a.assets+b.assets)/2) cf_assets, a.sales/b.sales-1 rev_yoy,(a.np_all-b.np_all)/b.assets profit_delta
from (select * from e where scored) e
join yrs a on a.stock_code=e.stock_code and a.pub<=e.formation_date and a.fy>=e.formation_date-interval 18 months
join yrs b on b.stock_code=e.stock_code and b.fy=a.fy-interval 1 year and b.pub<=e.formation_date
where a.assets>0 and b.assets>0 and a.parent_eq>0 and b.parent_eq>0 and a.sales>=0 and b.sales>0 and a.opcf is not null and a.np_all is not null and a.np_parent is not null and b.np_all is not null
qualify row_number() over(partition by e.stock_code,e.formation_date order by a.fy desc)=1;""")
    f=c.sql('select * from usable order by formation_date,stock_code').df()
    assert len(f)==49678 and f.formation_date.nunique()==98 and not f.duplicated(KEY).any()
    assert (f.available<=f.formation_date).all() and (f.prior_available<=f.formation_date).all()
    assert (f.fy<=f.formation_date).all() and (f.formation_date<f.execution_date).all()
    assert f.groupby('formation_date').execution_date.nunique().max()==1
    metrics=['pe','pb','roe','roa','cf_assets','rev_yoy','profit_delta']
    assert np.isfinite(f[metrics]).all().all()
    def block(x):
        x=x.copy()
        p=x[metrics].apply(rank)
        x['value']=1-p[['pe','pb']].mean(axis=1)
        x['quality']=p[['roe','roa','cf_assets']].mean(axis=1)
        x['growth']=p[['rev_yoy','profit_delta']].mean(axis=1)
        x['quality_value']=(2*x.value+x.quality+x.growth)/4
        x['no_growth']=(x.value+x.quality)/2
        return x
    f=pd.concat([block(x) for _,x in f.groupby('formation_date')],ignore_index=True)
    put(dest/'features.parquet',f)
    return f
def risk_and_cal(c,df):
    wide=c.sql("select stock_code,formation_date,scenario,residual from risk order by formation_date,stock_code,scenario").df().pivot(index=KEY,columns='scenario',values='residual')
    assert wide.shape==(72175,12) and np.isfinite(wide).all().all()
    cal=pd.DatetimeIndex(c.sql("select trade_date from calendar where trade_date between '2018-07-31' and '2026-10-08' order by trade_date").df().trade_date)
    assert len(cal)==1984 and cal.is_unique
    dates=pd.DatetimeIndex(df.formation_date.unique()).sort_values()
    assert dates.isin(cal).all() and np.array_equal(cal[cal.searchsorted(dates,side='right')],pd.to_datetime(df.groupby('formation_date').execution_date.first()))
    return wide
def select(root,dest):
    start=now()
    c=conn(root,['obs','e','risk','calendar','targets2'])
    df=make_features(c,dest)
    w=risk_and_cal(c,df)
    raw=c.sql("select * from e where scored order by formation_date,pb,stock_code").df()
    assert len(raw)==53306 and not raw.duplicated(KEY).any()
    rawg=raw.groupby('formation_date')
    cols=['pb','pe','roe','roa','cf_assets','rev_yoy','profit_delta','value','quality','growth','quality_value','volatility60']
    targets=[];descriptors=[];coverage=[];controls=[]
    for fd,x in df.groupby('formation_date'):
        orig=rawg.get_group(fd)
        ex=x.execution_date.iloc[0]
        # Integral order keys for exact ties. Average ranks are half-integers.
        # V, Q, H have denominators 4N, 6N and 4N where N=count-1.
        x=x.copy()
        for key,scale in [('value',4),('quality_value',48),('no_growth',24)]:
            a=x[key]*(scale*(len(x)-1))
            assert np.max(np.abs(a-np.rint(a)))<1e-7
            x[key+'_order']=np.rint(a).astype(np.int64)
        low=x.sort_values(['pb','stock_code']).head((3*len(x)+9)//10)
        val=x.sort_values(['value_order','pb','stock_code'],ascending=[False,True,True]).head(len(low))
        q=val.sort_values(['quality_value_order','value_order','pb','stock_code'],ascending=[False,False,True,True])
        alt=val.sort_values(['no_growth_order','value_order','pb','stock_code'],ascending=[False,False,True,True])
        def grank(u):
            r=w.loc[pd.MultiIndex.from_frame(u[KEY])].copy()
            assert np.array_equal(u.stock_code,r.index.get_level_values('stock_code'))
            r.index=u.index
            return r.apply(rank)
        p=grank(low);h=grank(q)
        # Original PB-only names under the old pool should exactly match the V2 main targets.
        v=orig.iloc[:int(np.ceil(.3*len(orig)))]
        ov=grank(v)
        original={'V':v,**{'R_'+name:v[ov[name]<=.7] for name in w.columns},'L':v[rank(v.volatility60)<=.7]}
        oldk=min(25,*map(len,original.values()))
        for name,z in original.items():
            controls.extend((fd,name,s) for s in z.stock_code.head(oldk))
        for cfg in bt.SCENARIOS:
            options={'A':low,'C':q}
            for name in w.columns:
                options['B_'+name]=low[p[name]<=1-cfg.excluded_fraction]
                options['D_'+name]=q[h[name]<=1-cfg.excluded_fraction]
            if cfg.name=='main':
                options.update(E=val,F=alt,G=q[rank(q.volatility60)<=.7])
            n=min(cfg.k,*map(len,options.values()))
            assert n>0
            coverage.append([fd,ex,cfg.name,len(orig),len(x),len(q),len(set(low.stock_code)&set(q.stock_code)),cfg.k,n,oldk])
            for name,z in options.items():
                take=z.iloc[:n]
                targets.extend((cfg.name,name,fd,ex,k,1/n) for k in take.stock_code)
                if cfg.name=='main':
                    cnt=take.industry_code.fillna('unknown').value_counts(normalize=True)
                    descriptors.append(dict(formation_date=fd,strategy=name,n=n,industries=len(cnt),
                        max_industry=cnt.max(),industry_hhi=(cnt**2).sum(),**take[cols].median().to_dict()))
    old=c.sql("select formation_date,strategy,stock_code from targets2 where config='main' and (strategy in ('V','L') or starts_with(strategy,'R_'))").df()
    ref=pd.DataFrame(controls,columns=old.columns)
    assert len(ref)==len(old) and set(map(tuple,ref.values))==set(map(tuple,old.values))
    t=pd.DataFrame(targets,columns=['config','strategy','formation_date','execution_date','stock_code','target_weight'])
    assert not t.duplicated(['config','strategy']+KEY).any()
    sizes=t.groupby(['config','formation_date','strategy']).target_weight.agg(['size','sum'])
    assert sizes['sum'].sub(1).abs().max()<1e-10 and sizes['size'].groupby(level=[0,1]).nunique().max()==1
    assert len(sizes)==98*(29+7*26)
    cover=pd.DataFrame(coverage,columns=['formation_date','execution_date','config','eligible','complete','shortlist','overlap','requested','actual','V2_main_k'])
    assert cover.query("config=='main'").complete.sum()==len(df)
    profile=pd.DataFrame(descriptors)
    put(dest/'targets.parquet',t)
    cover.to_csv(dest/'coverage.csv',index=False,date_format='%Y-%m-%d')
    profile.to_csv(dest/'profiles.csv',index=False,date_format='%Y-%m-%d')
    result=dict(start=start,finish=now(),score_only=True,policy=LOCK['protocol'],selection_source=sha(Path(__file__)),
      observations=len(df),companies=df.stock_code.nunique(),old_universe=len(raw),original_names_verified=len(ref),
      paths=len(sizes)//98,targets=len(t),securities=t.stock_code.nunique(),cache_files={k:sha(dest/k) for k in ['targets.parquet','features.parquet','coverage.csv','profiles.csv']})
    save(dest/STAGE,result)
    print(result,flush=True);print(cover.query('requested>actual').groupby('config').actual.agg(['min','size']))
    c.close()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    assert not a.output.resolve().is_relative_to(HERE.parent)
    a.output.mkdir(parents=True,exist_ok=False)
    select(a.root,a.output)

