"""Replay V1 close-execution engine on V2 memberships with rejoined source price limits."""
from design import *
# Entry point: run_private.py. No direct execution.
def run():
    start=now()
    z=js(D/'selection.json')
    check(z['inputs']);check(js(D/'protocol.json')['inputs'])
    assert z['target_hash']==sha(D/'targets.parquet')
    c=conn()
    for tag,p in dict(limits=aux['limits'],flags=inputs['flags'],cal=inputs['calendar'],targets=D/'targets.parquet').items():
        c.from_parquet(str(p)).create_view(tag)
    c.execute("""create temp table m as select l.stock_code,l.trade_date,
      d.Dretwd as return_with_dividend,l.close_price,l.volume_shares,l.traded_value_cny,l.limit_up_price,l.limit_down_price,
      l.is_special_treatment,l.status_known,d.status_change_date as recorded_delisting_date,d.Statco as company_status_snapshot,
      l.can_buy,l.can_sell,l.filling,l.nonholiday_fill,l.trdsta
      from limits l inner join (select distinct stock_code from targets) t using(stock_code)
       join flags d using(stock_code,trade_date)
       where l.trade_date between '2018-08-01' and '2026-10-08' and d.is_A_share and d.on_market_calendar""")
    c.sql('select * from m order by stock_code,trade_date').write_parquet(str(D/'execution_source.parquet'),compression='zstd')
    dates=pd.DatetimeIndex(pd.to_datetime(c.execute("select trade_date from cal where trade_date between '2018-07-31' and '2026-10-08' order by trade_date").df().trade_date).astype('datetime64[ns]'))
    f=pd.read_parquet(D/'targets.parquet')
    codes=sorted(f.stock_code.unique())
    assert dates.size==1984 and dates[1]==pd.Timestamp('2018-08-01')
    arrays,meta=bt.prepare_daily(D/'execution_source.parquet',dates,codes)
    assert len(meta)==len(codes)
    assert np.nanmin(arrays['q'])>0
    x=c.execute("""select stock_code,trade_date,can_buy,can_sell from m""").df()
    assert len(x)==arrays['row_observed'].sum()
    arr=arrays
    known=arr['row_observed']&(arr['close_price']>0)&(arr['volume_shares']>0)&(arr['traded_value_cny']>0)&(arr['limit_up_price']>0)&(arr['limit_down_price']>0)
    ex_buy=known&(arr['close_price']<arr['limit_up_price']-1e-6)
    ex_sell=known&(arr['close_price']>arr['limit_down_price']+1e-6)
    for nm,exp in [('can_buy',ex_buy),('can_sell',ex_sell)]:
        a=x.pivot(index='trade_date',columns='stock_code',values=nm).reindex(index=dates,columns=codes).eq(True).to_numpy(bool)
        assert np.array_equal(a,exp),(nm,(a!=exp).sum())
    scenarios={s.name:s for s in bt.SCENARIOS}
    ledgers=[];trades=[];holdings=[];miss=[];term=[];checks=[];paths={};cache={}
    for (name,key),u in f.groupby(['config','strategy'],sort=False):
        sc=scenarios[name]
        data=[(pd.Timestamp(e),pd.Timestamp(k),g.stock_code.to_list()) for (e,k),g in u.groupby(['execution_date','formation_date'],sort=True)]
        assert len(data)==98
        data.append((dates[-1],pd.Timestamp('2026-09-30'),[]))
        schedule={e:{'formation_date':k,'strategies':{key:lst}} for e,k,lst in data}
        ident=hashlib.sha256(json.dumps([sc.cost,sc.terminal_zero,[(str(e),sorted(lst)) for e,k,lst in data]]).encode()).hexdigest()
        paths[name+'_'+key]=ident
        if ident not in cache:
            res=bt.run_path(sc,key,schedule,dates,codes,arrays,meta,save_detail=name=='main')
            cache[ident]=res
        nav,orders,hold,gaps,ends,audit=cache[ident]
        assert abs(nav.iloc[0].nav-1)<1e-14 and abs((1+nav.daily_return).prod()-nav.iloc[-1].nav)<1e-10
        nav=nav.iloc[1:].copy()
        assert nav.iloc[0].daily_return<0
        nav['scenario']=name;nav['strategy']=key
        ledgers.append(nav)
        for obj,batch in [(orders,trades),(hold,holdings),(gaps,miss),(ends,term)]:
            if not obj.empty and (batch is not holdings or name=='main'):
                batch.append(obj.assign(scenario=name,strategy=key))
        checks.append(dict(audit,scenario=name,strategy=key,target_path=ident,final_positions=int(nav.holding_count.iloc[-1]),
          initial_fee=nav.fee.iloc[0],liquidation_fee=nav.fee.iloc[-1],orders=len(orders)))
        if len(checks)%20==0:print('Paths',len(checks),'distinct',len(cache),flush=True)
    assert len(ledgers)==125
    for batch,name in [(ledgers,'daily_nav'),(trades,'orders'),(holdings,'main_holdings'),(miss,'missing_marks'),(term,'terminal_exposure')]:
        if batch:pd.concat(batch,ignore_index=True).to_parquet(D/(name+'.parquet'),index=False,compression='zstd')
    audit=pd.DataFrame(checks);csv(audit,'path_checks.csv')
    assert audit.min_cash.min()>=-1e-9 and audit.max_accounting_error.max()<1e-8
    info=dict(started=start,ended=now(),input_hashes=fingerprint(dict(limits=aux['limits'],targets=D/'targets.parquet',selection=D/'selection.json')),
        paths=len(ledgers),unique_runs=len(cache),main_unique_runs=audit[audit.scenario=='main'].target_path.nunique(),
        source_rows=len(x),calendar_sessions=len(dates)-1,all_constraint_checks_agree=True,final_positions_total=int(audit.final_positions.sum()),
        position_mark_gaps=int(audit.source_total_return_missing_position_days.sum()),terminal_exposures=int(audit.terminal_exposures.sum()),
        max_accounting_error=audit.max_accounting_error.max(),min_cash=audit.min_cash.min())
    save(D/'simulation.json',info)
    print(info)

