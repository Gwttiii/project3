from design import *
# Entry point: run_private.py. No direct execution.
def run():
    assert js(D/'protocol.json')['original_protocol_digest'] == ORIGINAL_PROTOCOL
    check(js(D/'protocol.json')['inputs'])
    c=conn()
    for t in ['base','monthly','scores','calendar','liq']:c.from_parquet(str((inputs|aux)[t])).create_view(t)
    f=c.execute("""with eligible as(
     select b.stock_code,b.formation_date::date formation_date,b.signal_earliest_session_proxy::date execution_date,
       b.volatility60,m.formation_vendor_PE as pe,m.formation_vendor_PB as pb,
       m.industry_code,l.adv20_cny,l.active20,l.observed20
     from base b join monthly m using(stock_code,formation_date) join liq l using(stock_code,formation_date)
     where b.controls_and_pool and l.liquid and m.formation_vendor_PE>0 and m.formation_vendor_PB>0
       and isfinite(m.formation_vendor_PE) and isfinite(m.formation_vendor_PB)
       and b.formation_month between '2018-07-01' and '2026-08-01')
     select e.*,s.stock_code is not null as scored from eligible e left join
       (select distinct stock_code,formation_date from scores) s using(stock_code,formation_date)
       order by formation_date,pb,stock_code""").df()
    assert not f.duplicated(['formation_date','stock_code']).any()
    assert f.adv20_cny.min()>=20000000 and f.active20.min()>=15 and f.observed20.min()>=20
    assert f.formation_date.nunique()==98
    c.register('elig',f)
    v=c.execute("""select * from (select *,row_number() over(partition by formation_date order by pb,stock_code) as pos,
         count(*) over(partition by formation_date) as pool_n from elig where scored)
         where pos<=ceil(pool_n*.30) order by formation_date,pos""").df()
    c.register('subset',v)
    score=c.execute("""select s.stock_code,s.formation_date,s.scenario,s.score,s.residual,ss.pos from scores s join subset ss using(stock_code,formation_date)
       order by s.formation_date,ss.pos,s.scenario""").df()
    assert len(score)==len(v)*12
    idx=sorted(score.scenario.unique())
    assert (score.scenario.to_numpy().reshape(-1,12)==idx).all()
    assert (score.stock_code.to_numpy().reshape(-1,12)==v.stock_code.to_numpy()[:,None]).all()
    y=np.column_stack([score[k].to_numpy().reshape(-1,12) for k in ['residual','score']]+[v.volatility60.to_numpy()])
    assert np.isfinite(y).all()
    names=['R_'+t for t in idx]+['U_'+t for t in idx]+['L']
    pcts=np.zeros_like(y)
    for fd,g in v.groupby('formation_date'):pcts[g.index]=(pd.DataFrame(y[g.index]).rank(method='average').to_numpy()-1)/(len(g)-1)
    a=f.groupby('formation_date',sort=True)
    allrows=[];cov=[];breadth=[]
    for fd,g in v.groupby('formation_date'):
        broad=a.get_group(fd)
        ex=g.execution_date.iloc[0]
        assert ex>fd and len(g)==int(np.ceil(broad.scored.sum()*.30)) and len(g)>=30
        assert broad.execution_date.eq(ex).all()
        full=broad.iloc[:int(np.ceil(len(broad)*.30))]
        breadth.append(dict(formation_date=fd,execution_date=ex,all_eligible=len(broad),match_eligible=int(broad.scored.sum()),all_value=len(full),match_value=len(g)))
        for config in bt.SCENARIOS:
            main=config.name=='main'
            options=[('A',full,None),('V',g,None)]
            for j,name in enumerate(names):
                if not main and j>=12:continue
                options.append((name,g[pcts[g.index,j]<=1-config.excluded_fraction],j))
            k=min([config.k]+[len(t[1]) for t in options])
            assert k>0
            for key,d,j in options:
                cov.append(dict(formation_date=fd,execution_date=ex,config=config.name,strategy=key,
                   value_pool=len(full) if key=='A' else len(g),retained=len(d),requested=config.k,n=k))
                sel=d.iloc[:k]
                for ix,code,pb,ind,adv in zip(sel.index,sel.stock_code,sel.pb,sel.industry_code,sel.adv20_cny):
                    allrows.append((fd,ex,config.name,key,code,pb,ind,adv,1/k,pcts[ix,j] if j is not None else None))
    t=pd.DataFrame(allrows,columns=['formation_date','execution_date','config','strategy','stock_code','pb','industry_code','adv20_cny','target_weight','within_value_percentile'])
    cv=pd.DataFrame(cov);u=pd.DataFrame(breadth)
    assert not t.duplicated(['config','strategy','formation_date','stock_code']).any()
    assert (t.groupby(['config','strategy','formation_date']).target_weight.sum()-1).abs().max()<1e-11
    assert cv.groupby(['config','formation_date']).n.nunique().max()==1
    limits=cv.groupby(['formation_date','config']).retained.transform('min')
    assert (cv.n==np.minimum(cv.requested,limits)).all() and (cv.n>0).all()
    assert (cv[cv.config=='main'].requested==25).all()
    assert not ((cv.n<cv.requested) & (cv.formation_date>='2020-02-28')).any()
    actual=t.groupby(['formation_date','config','strategy']).size()
    assert actual.sort_index().equals(cv.set_index(['formation_date','config','strategy']).n.sort_index())
    dates=c.execute("""select trade_date from calendar where trade_date between '2018-07-31' and '2026-10-08' order by trade_date""").df().trade_date
    assert (dates.to_numpy()[np.searchsorted(dates.to_numpy(),u.formation_date.to_numpy(),side='right')]==u.execution_date.to_numpy()).all()
    for n,d in [('targets',t),('eligibility',f)]:d.to_parquet(D/(n+'.parquet'),compression='zstd',index=False)
    csv(cv,'selection_counts.csv');csv(u,'universe.csv')
    info=dict(created=now(),inputs=fingerprint({'liq':aux['liq'],'protocol':D/'protocol.json'}),target_hash=sha(D/'targets.parquet'),
       n=len(t),unique_stocks=t.stock_code.nunique(),observations=int(len(f)),scored=int(f.scored.sum()),
       all_min=int(u.all_eligible.min()),all_max=int(u.all_eligible.max()),match_min=int(u.match_eligible.min()),match_max=int(u.match_eligible.max()),
       common_k_reductions=int((cv.n<cv.requested).sum()),sessions=len(dates)-1,execution_months=len(breadth),branches=idx)
    save(D/'selection.json',info);print(info)

