"""C drawdown bridge. The optional run folder is e.g. outputs/v3_quality_20261213/exact/run."""
from pathlib import Path
import argparse, hashlib, json, sys

import duckdb
import numpy as np
import pandas as pd

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def analyse(run, ROOT):
    tag = run.parent.name
    assert run.name == "run" and tag not in (".","..","")
    out = run.parent / "industry"
    out.mkdir(exist_ok=True)
    panel = ROOT/"v2_step2_20261211/data/monthly_panel_all_formation_observations.parquet"
    source = ROOT/"v2_step2_20261211/monthly_financial/data/financial_income_source_reports.parquet"
    paths = pd.read_csv(run/"paths.csv").query("config=='main'").set_index("strategy")
    assert paths.index.is_unique
    names = [s for s in paths.index if s in ("A","C","E","F","G") or s.startswith(("B_","D_"))]
    route = paths.loc[names,"path"].to_dict()
    assert all(paths.loc[names,"source_total_return_missing_position_days"]==0)
    daily = {p:pd.read_parquet(run/p/"daily.parquet").set_index("trade_date").sort_index()
             for p in sorted(set(route.values()))}
    ref = daily[route["C"]].nav
    assert ref.index.is_unique and len(ref)==1984 and ref.iloc[0]==1
    aggregate = pd.read_csv(run/"nav.csv",parse_dates=["date"],index_col="date",float_precision="round_trip")
    assert aggregate.index.equals(ref.index[1:])
    for s,path in route.items():
        np.testing.assert_allclose(aggregate["main/"+s],daily[path].nav.iloc[1:],atol=1e-12,rtol=0)
    dd = 1-ref/ref.cummax()
    end = dd.idxmax()
    start = ref.loc[:end].idxmax()
    cal = ref.loc[start:end].index
    assert len(cal)>1
    horizon = pd.DataFrame(dict(close_date=cal[:-1],pnl_date=cal[1:]))
    db = duckdb.connect(config={"threads":2})
    db.register("dates",horizon)
    db.from_parquet(str(panel)).create_view("m")
    db.from_parquet(str(source)).create_view("income")
    db.from_parquet(str(run/"execution_source.parquet")).create_view("tape")
    db.from_parquet(str(run.parent/"targets.parquet")).create_view("targets")
    db.from_parquet(str(run.parent/"features.parquet")).create_view("features")
    hh = [str(run/p/"holdings.parquet") for p in daily]
    holdings = pd.concat([pd.read_parquet(h,columns=["stock_code","trade_date","value","weight"]).assign(path=p)
                          for h,p in zip(hh,daily)],ignore_index=True)
    db.register("held",holdings[holdings.trade_date.between(cal[0],cal[-2])])
    bridge = db.sql("""
      with previous as (
       select h.path,h.stock_code,h.value,h.weight,d.close_date,d.pnl_date
       from held h join dates d on h.trade_date=d.close_date where h.value>0),
      mapped as (
       select p.*,m.formation_date as industry_date,m.industry_code,m.industry_name
       from previous p asof left join m on p.stock_code=m.stock_code and p.close_date>=m.formation_date)
      select m.*,m.value*t.return_with_dividend as pnl from mapped m left join tape t
      on t.stock_code=m.stock_code and t.trade_date=m.pnl_date
      """).df()
    assert not bridge.duplicated(["pnl_date","path","stock_code"]).any()
    assert len(bridge)==(holdings.trade_date.between(cal[0],cal[-2]) & holdings.value.gt(0)).sum()
    assert np.isfinite(bridge.pnl).all() and (bridge.industry_date<=bridge.close_date).all()
    linked, daily_err = {}, []
    for path,v in daily.items():
        assert v.index.equals(ref.index)
        w = v.loc[start:end]
        a = bridge[bridge.path==path]
        pnl = a.groupby("pnl_date").pnl.sum().reindex(cal[1:],fill_value=0)
        fees = w.fee.iloc[1:]
        assert np.max(np.abs(a.groupby("close_date").value.sum().reindex(cal[:-1],fill_value=0).values-
                             w.equity_value.iloc[:-1].values))<1e-9
        daily_err.append(float(np.max(np.abs(pnl-fees-w.nav.diff().iloc[1:]))))
        gross, paid = pnl.sum()/w.nav.iloc[0],fees.sum()/w.nav.iloc[0]
        net = w.nav.iloc[-1]/w.nav.iloc[0]-1
        assert abs(gross-paid-net)<1e-10
        linked[path] = dict(gross=gross,fees=paid,net=net)
    assert max(daily_err)<1e-9
    compare = pd.DataFrame({s:linked[p] for s,p in route.items()}).T.rename_axis("strategy")
    for k in ("A","C"):
        compare["gross_minus_"+k] = compare.gross-compare.loc[k,"gross"]
        compare["fee_saving_vs_"+k] = compare.loc[k,"fees"]-compare.fees
        compare["net_minus_"+k] = compare.net-compare.loc[k,"net"]
    compare["net_minus_paired_B"] = [compare.loc[s,"net"]-compare.loc["B_"+s[2:],"net"]
                                     if s.startswith("D_") else np.nan for s in compare.index]
    assert abs(compare.loc["C","net"]+dd.max())<1e-10
    agg = {}
    for k in ("B","D"):
        subs = [s for s in names if s.startswith(k+"_")]
        pairs = list(dict.fromkeys(route[s] for s in subs))
        unique = compare.loc[[next(s for s in subs if route[s]==p) for p in pairs]]
        agg[k] = dict(branches=len(subs),distinct=len(unique),net_min=float(unique.net.min()),
            net_max=float(unique.net.max()),median_net=float(unique.net.median()),
            median_fee=float(unique.fees.median()),median_net_minus_C=float(unique.net_minus_C.median()),
            mean_net_minus_C=float(unique.net_minus_C.mean()),mean_fee_saving_vs_C=float(unique.fee_saving_vs_C.mean()),
            mean_gross_minus_C=float(unique.gross_minus_C.mean()),count_above_C=int((unique.net_minus_C>0).sum()))
    a = bridge.loc[bridge.path==route["C"]].copy()
    a["industry"] = a.industry_code.fillna("?")+" "+a.industry_name.fillna("行业未知")
    a.loc[a.groupby("industry").stock_code.transform("nunique")<3,"industry"]="其他行业合计（各不足三家公司）"
    groups = a.groupby("industry").agg(n_companies=("stock_code","nunique"),
        avg_close_weight=("weight","sum"),gross_contribution=("pnl","sum")).sort_values("gross_contribution")
    assert groups.n_companies.min()>=3
    groups.avg_close_weight/=len(cal)-1
    groups.gross_contribution/=ref.loc[start]
    assert abs(groups.gross_contribution.sum()-compare.loc["C","gross"])<1e-10
    # This retrospective check is separate from the trading signal and from daily attribution.
    # Retain unique company x fiscal-year observations, not repeat appearances of annual accounts.
    profit = db.execute("""
       with obs as (
         select distinct t.strategy,f.stock_code,f.fy::date as yr,f.profit_delta
         from targets t join features f using(stock_code,formation_date)
         where t.config='main' and t.strategy in ('A','C') and t.execution_date>=? and t.execution_date<?),
       reports as (
         select Stkcd as stock_code,Accper as yr,B002000000 as profit
         from income where eligible_current_snapshot_proxy_candidate and Typrep='A'
          and current_snapshot_available_from_market_date_proxy<=? and strftime(Accper,'%m-%d')='12-31')
       select strategy,o.yr,count(*) as total,
        count(*) filter(where profit_delta>0) as rising,
        count(*) filter(where profit_delta>0 and isfinite(n.profit)) as rising_with_followup,
        count(*) filter(where profit_delta>0 and isfinite(n.profit) and n.profit<r.profit) as reversed
       from obs o inner join reports r using(stock_code,yr) left join reports n
       on o.stock_code=n.stock_code and o.yr+interval 1 year=n.yr
       group by 1,2 order by 1,2""",[start,end,end]).df()
    profit.yr = pd.to_datetime(profit.yr).dt.year
    assert profit.total.min()>=3
    for df,n in [(groups.reset_index(),"C_industry"),(compare.reset_index(),"window_compare"),(profit,"profit_followup")]:
        df.to_csv(out/(n+".csv"),index=False,encoding="utf-8-sig")
    status=dict(run_group=tag,peak=str(start.date()),trough=str(end.date()),sessions=len(cal)-1,
        max_drawdown=float(dd.max()),C=linked[route["C"]],A=linked[route["A"]],by_branch=agg,
        four_worst_industries_combined_debit=float(-groups.gross_contribution.iloc[:4].sum()),
        four_worst_average_weight=float(groups.avg_close_weight.iloc[:4].sum()),
        four_worst_debit_over_drawdown=float(-groups.gross_contribution.iloc[:4].sum()/dd.max()),
        max_daily_residual=max(daily_err),missing_industry_rows_C=int(a.industry_name.isna().sum()),
        ledger_path_count=len(daily),verified=True,source_paths_hash=sha(run/"paths.csv"),
        source_nav_hash=sha(run/"nav.csv"),program=sha(Path(__file__)))
    (out/"receipt.json").write_text(json.dumps(status,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(status,ensure_ascii=False),flush=True)
    print(groups.head(6).to_string(),profit.to_string(index=False),sep="\n")

if __name__=="__main__":
    if not __debug__:raise RuntimeError("Run without -O.")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    analyse((args.output/'run').resolve(strict=True),args.root.resolve(strict=True))
