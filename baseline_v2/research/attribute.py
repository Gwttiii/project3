"""Audit matched drawdown windows using licensed stage-five outputs, without exporting individual securities."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

def require(ok, error):
    if not ok:
        raise ValueError(error)

def attribute(folder):
    source = ROOT / "data"
    holdings = pd.read_parquet(folder / "main_holdings.parquet",
                               columns=["trade_date", "strategy", "stock_code", "value"])
    nav = pd.read_parquet(folder / "daily_nav.parquet", filters=[("scenario","=","main")],
                          columns=["trade_date","strategy","nav","fee"])
    levels = nav.pivot(index="trade_date", columns="strategy", values="nav").sort_index()
    fees = nav.pivot(index="trade_date", columns="strategy", values="fee").sort_index()
    levels.index = pd.to_datetime(levels.index)
    fees.index = pd.to_datetime(fees.index)
    holdings["trade_date"] = pd.to_datetime(holdings["trade_date"])
    results = []
    fixed = pd.read_csv(source / "fixed_window.csv").set_index("strategy")
    for file in ["portfolio_reference","baseline_portfolios"]:
        record = pd.read_csv(source / (file+".csv")).query("strategy=='V' and scenario=='main' and period=='all'").iloc[0]
        start, end = pd.Timestamp(record.peak), pd.Timestamp(record.trough)
        calendar = levels.loc[start:end].index
        require(start==calendar[0] and end==calendar[-1], "Endpoints")
        # Always use the 98-period portfolio. The second reference gives dates only.
        # Yesterday's closing holdings earn today's return before closing orders.
        ret = pd.read_parquet(folder / "execution_source.parquet",
                              columns=["stock_code","trade_date","return_with_dividend"],
                              filters=[("trade_date",">",start),("trade_date","<=",end)])
        ret["trade_date"] = pd.to_datetime(ret["trade_date"])
        h = holdings.query("@start <= trade_date < @end and value>0").copy()
        h["trade_date"] = h.trade_date.map(dict(zip(calendar[:-1],calendar[1:])))
        selected = ["V","L"]+sorted(k for k in levels if k.startswith("R_fn_"))
        h = h[h.strategy.isin(selected)]
        h = h.merge(ret,on=["stock_code","trade_date"],how="left",validate="many_to_one")
        require(np.isfinite(h.return_with_dividend).all(), "Missing return in held positions")
        h["pnl"] = h.value * h.return_with_dividend / h.strategy.map(levels.loc[start])
        pnl = h.pivot(index=["trade_date","stock_code"], columns="strategy", values="pnl")
        costs = fees.loc[calendar[1:]].sum()/levels.loc[start]
        net = levels.loc[end]/levels.loc[start]-1
        np.testing.assert_allclose(pnl.sum()[selected]-costs[selected], net[selected], atol=1e-10, rtol=0)
        if file=="portfolio_reference":
            np.testing.assert_allclose(net[selected], fixed.loc[selected,"net"],atol=1e-10,rtol=0)
        for key in selected[1:]:
            held = pnl[key].notna()
            base = pnl.V.notna()
            add = pnl.loc[held & ~base,key].sum()
            avoid = -pnl.loc[base & ~held,"V"].sum()
            common = (pnl.loc[held & base,key]-pnl.loc[held & base,"V"]).sum()
            saving = costs.V-costs[key]
            gap = net[key]-net.V
            require(abs(add+avoid+common+saving-gap)<1e-10,"Attribution mismatch")
            results.append(dict(peak=record.peak,trough=record.trough,days=len(calendar)-1,
                strategy=key,only_filter=add,only_value_reversed=avoid,shared=common,
                fee_saving=saving,value_return=net.V,filter_return=net[key],advantage=gap))
    return pd.DataFrame(results)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path,help="Local private output of run_private.py")
    df = attribute(p.parse_args().folder)
    expected = pd.read_csv(ROOT/"data"/"window_attribution.csv")
    pd.testing.assert_frame_equal(df,expected,atol=1e-10,rtol=0)
    print("PASS: all 14 aggregate drawdown attributions matched")
