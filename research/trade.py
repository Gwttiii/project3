"""Feed new targets to the unchanged V2 engine. Write private logs for each distinct path."""
from model import *
def execute(root,dest):
    z=json.loads((dest/STAGE).read_text('utf8'))
    assert z['selection_source']==sha(HERE/'model.py') and z['policy']==LOCK['protocol']
    assert all(sha(dest/f)==h for f,h in z['cache_files'].items())
    out=dest/'run'; out.mkdir(exist_ok=False)
    c=conn(root,['flags','limits','calendar','daily2','targets2'])
    tgt=pd.read_parquet(dest/'targets.parquet')
    old=c.sql("""select 'replay' as config,strategy,formation_date,execution_date,stock_code,target_weight from targets2
      where config='main' and (strategy in ('V','L') or starts_with(strategy,'R_')) order by strategy,formation_date,stock_code""").df()
    f=pd.concat([tgt,old],ignore_index=True)
    codes=sorted(f.stock_code.unique())
    c.register('selected',pd.DataFrame({'stock_code':codes}))
    c.execute("""create temp table tape as select l.stock_code,l.trade_date,
      d.Dretwd as return_with_dividend,l.close_price,l.volume_shares,l.traded_value_cny,l.limit_up_price,l.limit_down_price,
      l.is_special_treatment,l.status_known,d.status_change_date as recorded_delisting_date,d.Statco as company_status_snapshot,
      l.can_buy,l.can_sell,l.filling,l.nonholiday_fill,l.trdsta
      from limits l join selected using(stock_code) join flags d using(stock_code,trade_date)
      where l.trade_date between '2018-08-01' and '2026-10-08' and d.is_A_share and d.on_market_calendar""")
    c.sql("select * from tape order by stock_code,trade_date").write_parquet(str(out/'execution_source.parquet'),compression='zstd')
    dates=pd.DatetimeIndex(pd.to_datetime(c.sql("select trade_date from calendar where trade_date between '2018-07-31' and '2026-10-08' order by trade_date").df().trade_date).astype('datetime64[ns]'))
    assert dates.size==1984 and dates[1]==pd.Timestamp('2018-08-01') and dates[-1]==pd.Timestamp('2026-10-08')
    tables,meta=bt.prepare_daily(out/'execution_source.parquet',dates,codes)
    assert len(meta)==len(codes) and np.nanmin(tables['q'])>0
    x=c.sql("select stock_code,trade_date,can_buy,can_sell from tape").df()
    assert len(x)==tables['row_observed'].sum()
    c.register('newtargets',tgt)
    assert not c.sql("""select count(*) from newtargets n anti join tape d
         on n.stock_code=d.stock_code and n.execution_date=d.trade_date""").fetchall()[0][0]
    a=tables
    known=a['row_observed']&(a['close_price']>0)&(a['volume_shares']>0)&(a['traded_value_cny']>0)&(a['limit_up_price']>0)&(a['limit_down_price']>0)
    for col,b in [('can_buy',known&(a['close_price']<a['limit_up_price']-1e-6)),('can_sell',known&(a['close_price']>a['limit_down_price']+1e-6))]:
        src=x.pivot(index='trade_date',columns='stock_code',values=col).reindex(index=dates,columns=codes).eq(True).to_numpy(bool)
        assert np.array_equal(src,b)
    oldnav=c.sql("""select strategy,trade_date,nav from daily2 where scenario='main' """).df().pivot(index='trade_date',columns='strategy',values='nav').sort_index()
    c.close()
    scenarios={sc.name:sc for sc in bt.SCENARIOS}
    navs={};cache={};audit=[];replay=[];turn=[]
    print('Verified tape',len(codes),len(x),flush=True)
    # Runs differing only in labels share exactly one private log set.
    for (cfg,key),g in f.groupby(['config','strategy'],sort=False):
        sc=scenarios['main' if cfg=='replay' else cfg]
        schedule={pd.Timestamp(ex):dict(formation_date=pd.Timestamp(fd),strategies={key:k.stock_code.tolist()})
                  for (fd,ex),k in g.groupby(['formation_date','execution_date'],sort=True)}
        assert len(schedule)==98
        schedule[dates[-1]]=dict(formation_date=pd.Timestamp('2026-09-30'),strategies={key:[]})
        pathhash=hashlib.sha256(json.dumps([(str(t),sorted(u['strategies'][key])) for t,u in schedule.items()]).encode()).hexdigest()
        cachekey=(sc.cost,sc.terminal_zero,pathhash)
        if cachekey not in cache:
            logdir=out/f'p{len(cache):03d}';logdir.mkdir()
            nav,orders,h,missing,ends,check=bt.run_path(sc,key,schedule,dates,codes,tables,meta,save_detail=cfg=='main')
            assert abs(nav.iloc[0].nav-1)<1e-14 and abs((1+nav.daily_return).prod()-nav.iloc[-1].nav)<1e-10
            assert (orders.trade_date>orders.formation_date).all()
            assert check['min_cash']>=-1e-9 and check['max_accounting_error']<1e-8
            for name,obj in [('daily',nav),('orders',orders),('holdings',h),('missing',missing),('delist',ends)]:
                if not obj.empty:put(logdir/(name+'.parquet'),obj)
            nav=nav.iloc[1:].copy()
            assert len(nav)==1983 and nav.iloc[0].daily_return<0
            assert (nav.trade_date.to_numpy()==dates[1:].to_numpy()).all()
            assert abs(nav.fee.sum()-orders.fee.sum())<1e-9
            check={n:x for n,x in check.items() if n not in ('scenario','strategy')}
            check.update(path=logdir.name,target_digest=pathhash,orders=len(orders),final_positions=int(nav.holding_count.iloc[-1]))
            cache[cachekey]=(nav,check)
            if len(cache)%10==0:print('Distinct simulations',len(cache),now(),flush=True)
        nav,check=cache[cachekey]
        if cfg=='replay':
            assert np.array_equal(dates[1:].to_numpy(),oldnav.index.to_numpy())
            err=float(abs(nav.nav.to_numpy()-oldnav[key].to_numpy()).max())
            assert err<1e-9,(key,err)
            replay.append(dict(strategy=key,max_error=err))
            continue
        navs[cfg+'/'+key]=nav.nav.to_numpy()
        audit.append(dict(config=cfg,strategy=key,**check))
        turn.append(dict(config=cfg,strategy=key,turnover_per_year=nav.one_way_turnover.sum()*365.25/(dates[-1]-dates[0]).days,
            total_fee=nav.fee.sum(),mean_holdings=nav.holding_count.iloc[:-1].mean(),mean_cash_weight=(nav.cash/nav.nav).mean(),
            pending_days=int((nav.pending_count>0).sum()),end_equity=nav.equity_value.iloc[-1],end_names=check['final_positions'],
            mark_gaps=check['source_total_return_missing_position_days'],terminal_exposures=check['terminal_exposures']))
    assert len(replay)==14 and len(navs)==len(audit)==z['paths']
    panel=pd.DataFrame(navs,index=dates[1:]).sort_index(axis=1)
    panel.index.name='date'
    panel.to_csv(out/'nav.csv',date_format='%Y-%m-%d')
    pd.DataFrame(audit).to_csv(out/'paths.csv',index=False)
    pd.DataFrame(turn).to_csv(out/'trading.csv',index=False)
    save(out/'checks.json',dict(finished=now(),original_ledger_replays=replay,inputs=LOCK['sha256'],script=sha(Path(__file__)),
        date_count=len(panel),n_strategies=len(navs),simulations_including_replays=len(cache),source_rows=len(x),source_codes=len(codes),
        max_error=max(v['max_accounting_error'] for v in audit),min_cash=min(v['min_cash'] for v in audit),
        files={k:sha(out/k) for k in ['nav.csv','trading.csv','paths.csv']}))
    print('PASS',panel.shape,'original paths',len(replay),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();assert not a.output.resolve().is_relative_to(HERE.parent)
    execute(a.root,a.output)

