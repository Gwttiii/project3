from design import *
# Entry point: run_private.py. No direct execution.
def calc(d,prior):
    r=d.daily_return.to_numpy();w=np.r_[1,np.cumprod(1+r)]
    dates=[prior]+list(d.trade_date)
    yrs=(dates[-1]-dates[0]).days/365.25
    dd=1-w/np.maximum.accumulate(w)
    tr=int(np.argmax(dd));pk=int(np.argmax(w[:tr+1]))
    recovery=np.where(w[tr:]>=w[pk]-1e-12)[0]
    assert abs(w[-1]-d.nav.iloc[-1]/(d.nav.iloc[0]/(1+r[0])))<1e-9
    return dict(start=dates[1],end=dates[-1],sessions=len(r),net_multiple=w[-1],annual=w[-1]**(1/yrs)-1,
       vol=r.std(ddof=1)*np.sqrt(252),sharpe=r.mean()/r.std(ddof=1)*np.sqrt(252),
       mdd=dd[tr],peak=dates[pk],trough=dates[tr],recovered=dates[tr+int(recovery[0])] if len(recovery) else None,
       one_way_per_year=d.one_way_turnover.sum()/yrs,total_fees_per_unit=d.fee.sum(),
       mean_positions=d.holding_count.iloc[:-1].mean(),min_positions=d.holding_count.iloc[:-1].min(),max_positions=d.holding_count.max(),
       mean_cash_weight=(d.cash/d.nav).mean(),pending_days=int((d.pending_count>0).sum()),final_equity=d.equity_value.iloc[-1])
def bootstrap(f):
    cfg=PAIRED
    rng=np.random.default_rng(cfg['seed'])
    wide=f.pivot(index='trade_date',columns='strategy',values='daily_return').sort_index()
    pairs=['A','V','L']+[k for k in wide if k.startswith('R_')]
    result=[];all_draws=[]
    for p,g in [('all',wide),('from2022',wide[wide.index.year>=2022])]:
        blocks=list(pd.Series(np.arange(len(g))).groupby(g.index.to_period('M')).apply(list))
        n=len(blocks);l=cfg['block_months']
        sel=rng.integers(0,n,size=(cfg['resamples'],int(np.ceil(n/l))))
        ix=((sel[:,:,None]+np.arange(l))%n).reshape(len(sel),-1)[:,:n]
        chunks=[np.concatenate([blocks[i] for i in seq]) for seq in ix]
        lens=np.array(list(map(len,chunks)))
        entries=np.full((len(ix),max(lens)),-1,dtype=np.int32)
        for ii,chunk in enumerate(chunks):entries[ii,:len(chunk)]=chunk
        def dd_sample(r):
            paths=np.r_[1+r,1][entries]
            np.cumprod(paths,axis=1,out=paths)
            peaks=np.maximum.accumulate(np.maximum(1,paths),axis=1)
            return 1-(paths/peaks).min(axis=1),paths[:,-1]
        refdd,refnav=dd_sample(g.V.to_numpy())
        cache={}
        for k in pairs:
            if k=='V':continue
            returns=g[k].to_numpy()
            key=returns.tobytes()
            if key not in cache:cache[key]=dd_sample(returns)
            dd,nav=cache[key]
            delta=refdd-dd
            lo,med,hi=np.percentile(delta,[2.5,50,97.5])
            result.append(dict(period=p,strategy=k,months=n,draws=len(delta),low=lo,median=med,high=hi,
                         p_smaller_dd=(delta>0).mean(),p_higher_net=(nav>refnav).mean()))
            all_draws.append(pd.DataFrame(dict(period=p,strategy=k,draw=np.arange(len(dd)),mdd_reduction=delta,net_relative=nav/refnav-1)))
    csv(pd.DataFrame(result),'bootstrap.csv')
    pd.concat(all_draws,ignore_index=True).to_parquet(D/'bootstrap_draws.parquet',compression='zstd',index=False)
def attribute(f,tbl):
    main=tbl[(tbl.scenario=='main')&(tbl.period=='all')]
    m=main.loc[main.strategy=='V'].iloc[0]
    c=conn()
    for name in ['main_holdings','execution_source']:c.from_parquet(str(D/(name+'.parquet'))).create_view(name)
    c.register('nav',f)
    z=c.execute("""with nexts as (select distinct trade_date,lead(trade_date) over(order by trade_date) next_day from (select distinct trade_date from nav))
       select h.strategy,h.stock_code,x.next_day,h.value*coalesce(s.return_with_dividend,0) as pnl
       from main_holdings h join nexts x using(trade_date) left join execution_source s on s.stock_code=h.stock_code and s.trade_date=x.next_day
       where x.next_day>? and x.next_day<=?""",[m.peak,m.trough]).df()
    contrib=[];summary=[]
    for k,g in f.groupby('strategy'):
        initial=g.loc[g.trade_date==m.peak,'nav'].item() if m.peak>=f.trade_date.min() else 1
        path=g[(g.trade_date>m.peak)&(g.trade_date<=m.trough)]
        val=z.loc[z.strategy==k].groupby('stock_code').pnl.sum()/initial
        fee=path.fee.sum()/initial
        net=path.nav.iloc[-1]/initial-1
        assert abs(val.sum()-fee-net)<1e-9,(k,net,val.sum(),fee)
        summary.append(dict(strategy=k,reference_peak=m.peak,reference_trough=m.trough,gross=val.sum(),fees=fee,net=net))
        contrib.append(val.rename(k))
    mat=pd.concat(contrib,axis=1).fillna(0)
    delta=mat.subtract(mat.V,axis=0)
    a=delta[[k for k in delta if k.startswith('R_')]]
    t=pd.DataFrame({'V':mat.V,'mean_exposure_minus_value':a.mean(1),'min_difference':a.min(1),'max_difference':a.max(1)}).reset_index().sort_values('mean_exposure_minus_value')
    csv(t,'attribution_stocks.csv');csv(mat.reset_index(),'contribution_by_stock.csv')
    s=pd.DataFrame(summary);s['net_minus_V']=s.net-s.loc[s.strategy=='V','net'].item()
    csv(s,'value_drawdown_window.csv')
    return [str(m.peak)[:10],str(m.trough)[:10]]
def run():
    z=js(D/'simulation.json');check(z['input_hashes'])
    f=pd.read_parquet(D/'daily_nav.parquet').sort_values(['scenario','strategy','trade_date'])
    assert not f.duplicated(['scenario','strategy','trade_date']).any() and len(f)==1983*125
    results=[]
    for (sc,k),g in f.groupby(['scenario','strategy']):
        for p,sub in [('all',g),('pre2022',g[g.trade_date.dt.year<2022]),('from2022',g[g.trade_date.dt.year>=2022])]:
            earlier=g.loc[g.trade_date<sub.trade_date.iloc[0],'trade_date']
            ans=calc(sub,earlier.max() if len(earlier) else pd.Timestamp('2018-07-31'))
            results.append(dict(scenario=sc,strategy=k,period=p,**ans))
    t=pd.DataFrame(results)
    csv(t,'metrics.csv')
    x=t[t.strategy.str.startswith('R_')].merge(t[t.strategy=='V'][['scenario','period','annual','mdd','sharpe']],on=['scenario','period'],suffixes=['','_V'],validate='many_to_one')
    x['mdd_reduction']=x.mdd_V-x.mdd
    x['annual_gain']=x.annual-x.annual_V
    x['sharpe_gain']=x.sharpe-x.sharpe_V
    csv(x,'versus_value.csv')
    a=[]
    for (sc,p),g in x.groupby(['scenario','period']):
        row=dict(scenario=sc,period=p,branches=len(g),better_mdd=int((g.mdd_reduction>0).sum()),higher_return=int((g.annual_gain>0).sum()),better_sharpe=int((g.sharpe_gain>0).sum()),
           both=int(((g.annual_gain>0)&(g.mdd_reduction>0)).sum()))
        for key in ['annual','mdd','sharpe','mdd_reduction','annual_gain','one_way_per_year','vol']:
            for agg in ['min','median','max']:row[key+'_'+agg]=getattr(g[key],agg)()
        a.append(row)
    tab=pd.DataFrame(a)
    csv(tab,'comparison_ranges.csv')
    main=f[f.scenario=='main'].copy()
    dates=attribute(main,t)
    bootstrap(main)
    orders=pd.read_parquet(D/'orders.parquet')
    assert (orders.trade_date>orders.formation_date).all()
    summary=orders.groupby(['scenario','strategy','side','unfilled_reason'],as_index=False,dropna=False).agg(attempts=('stock_code','size'),days=('trade_date','nunique'),executed=('executed_notional','sum'),fees=('fee','sum'))
    csv(summary,'order_states.csv')
    nav=main.pivot(index='trade_date',columns='strategy',values='nav')
    csv(nav.reset_index(),'net_values.csv')
    ref0=t[(t.scenario=='main')&(t.period=='all')&t.strategy.isin(['V','A','L'])]
    print(ref0[['strategy','net_multiple','annual','mdd','vol','sharpe','peak','trough','one_way_per_year','final_equity']].to_string(index=False))
    print(tab[(tab.scenario=='main')|(tab.period=='all')][['scenario','period','better_mdd','higher_return','both','annual_median','mdd_median','mdd_reduction_median','sharpe_median']].to_string(index=False))
    save(D/'results.json',dict(run=now(),strategy_metrics=len(t),primary=tab[(tab.scenario=='main')&(tab.period=='all')].to_dict('records')[0],
        attribution_window=dates,full_fees_counted=True,bootstrap=PAIRED,strict_PIT=False,formal_GE=False))

