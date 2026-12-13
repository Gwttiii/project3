"""Descriptive ex post check on frozen target lists. Never imported in model.py or trade.py."""
from model import *
def main(root,private):
    meta=json.loads((private/STAGE).read_text('utf8'))
    assert sha(private/'targets.parquet')==meta['cache_files']['targets.parquet']
    c=conn(root,['obs'])
    c.from_parquet(str(private/'targets.parquet')).create_view('targets')
    # 2018-24 signals, compare calendar Y+1 vs Y using disclosures observed by the sample data cutoff.
    c.execute("""create temp table annual as
        select Stkcd as stock_code,year(Accper) as yr,B001100000 as sales,
        current_snapshot_available_from_market_date_proxy as pub
        from obs where source_table='income' and Typrep='A' and eligible_current_snapshot_proxy_candidate
        and month(Accper)=12 and day(Accper)=31 and current_snapshot_available_from_market_date_proxy<='2026-10-30'""")
    assert c.sql("select count(*)-count(distinct (stock_code, yr)) from annual").fetchall()[0][0]==0
    v=c.sql("""with forward as (
       select t.strategy,t.formation_date,t.stock_code,a1.pub,
       case when a0.sales>0 and a1.sales>=0 then a1.sales/a0.sales-1 end as growth
       from targets t left join annual a0 on a0.stock_code=t.stock_code and a0.yr=year(t.formation_date)
       left join annual a1 on a1.stock_code=t.stock_code and a1.yr=year(t.formation_date)+1
       where t.config='main' and year(t.formation_date)<=2024)
       select formation_date,strategy,count(*) n,count(growth) observed,median(growth) median_sales_growth,
       sum(case when pub<=formation_date then 1 else 0 end) leaked
       from forward group by 1,2 order by 1,2""").df()
    assert len(v)==78*29 and v.leaked.sum()==0 and v.observed.min()>0
    v.drop(columns='leaked').to_csv(private/'next_year.csv',index=False,date_format='%Y-%m-%d')
    print(v.groupby('strategy').agg({'n':'sum','observed':'sum','median_sales_growth':'median'}).to_string())
    print('PASS',v.formation_date.nunique(), 'months, coverage floor:',v.observed.min())
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    main(a.root,a.output)
