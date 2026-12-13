"""Build the offline research supplement using the verified V3 aggregate tables."""
from pathlib import Path
import pandas as pd, numpy as np,json,html
D=Path(__file__).resolve().parent
def csv(k):return pd.read_csv(D/'data'/(k+'.csv'),float_precision='round_trip')
g=csv('group_profiles').set_index('group')
s=csv('summary').set_index(['config','period','pair'])
b=csv('bootstrap').query("period=='all' and pair=='D-C' and branch.str.startswith('fn')").set_index('branch')
m=csv('metrics').query("config=='main' and period=='all'").set_index('strategy')
c=csv('C_industry').head(4)
w=csv('window_compare')
w=w.groupby(w.strategy.str[0]).median(numeric_only=True)
names=dict(A='低 PB',B='低 PB + 地缘筛选',C='质量价值',D='质量价值 + 地缘筛选',E='仅看 PB 和 PE',F='估值与质量各半',G='质量价值 + 低波筛选')
fmt=lambda x:f'{x:.2%}'
pp=lambda x:f'{100*x:+.2f}'
def table(head,items,hot=()):
    return '<div class="wide"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in head.split('|'))+'</tr></thead><tbody>'+''.join(('<tr class="focus">' if j in hot else '<tr>')+''.join('<td>'+str(k)+'</td>' for k in row)+'</tr>' for j,row in enumerate(items))+'</tbody></table></div>'
def name(k):return k+'　'+names[k]
def perf(keys):
    return table('组合|年化收益|最大回撤|年化波动|夏普比率|年单边换手',[(name(k),fmt(g.loc[k,'annual']),fmt(g.loc[k,'mdd']),fmt(g.loc[k,'vol']),f"{g.loc[k,'sharpe']:.3f}",f"{g.loc[k,'turnover_per_year']:.2f} 倍") for k in keys],(1,3) if keys=='ABCD' else ())
def metrics(keys):
    return table('选股组别|PB|PE|ROE|现金流 / 资产|已披露营收增速|次年营收增速',
    [(k+'　'+dict(A='低 PB',B='低 PB + 地缘',C='质量价值',D='质量 + 地缘',E='仅估值',F='不含增长',G='低波对照')[k],f"{g.loc[k,'pb']:.2f}",f"{g.loc[k,'pe']:.2f}",*[fmt(g.loc[k,n]) for n in ('roe','cf_assets','rev_yoy','next_growth')]) for k in keys],(2,3))
def compare(rows):
    t=[]
    for label,config,period in rows:
        r=s.loc[config,period,'D-C']
        t.append((label,pp(r.annual_gain_median),pp(r.mdd_reduction_median),str(int(r.higher_return/2))+' / 6',str(int(r.better_mdd/2))+' / 6'))
    return table('只改动一项|年化收益差|回撤改善|收益提高|回撤减小',t,(0,))
cases={'fn_d0_f0':'基准日 · 无填补','fn_d0_native':'基准日 · 原生值','fn_m1_f0':'提前一天 · 无填补','fn_m1_native':'提前一天 · 原生值','fn_p1_f0':'推迟一天 · 无填补','fn_p1_native':'推迟一天 · 原生值'}
nav=csv('nav')
def arr(k):return np.r_[1,nav['main/'+k]].round(8).tolist()
keys=['A','C','G']+[x+'_'+k for x in ['B','D'] for k in cases]
series=json.dumps({'d':['2018-07-31']+nav.date.to_list(),**{k:arr(k) for k in keys}},separators=(',',':'))
assert len(b)==6 and (b.mdd_low<0).all() and (b.mdd_high>0).all()
assert abs(g.loc['C','mdd']-.490796)<1e-6 and abs(g.loc['D','mdd']-.35565)<1e-5
sensitivity=compare([(label,k,'all') for label,k in [('主配置，目标 25 只','main'),('目标 20 只','hold20'),('目标 30 只','hold30'),('剔除 20%','filter20'),('剔除 40%','filter40'),('单边成本 0.10%','cost10bp'),('单边成本 0.30%','cost30bp')]])
boot=table('事件日及收益处理|实际回撤改善|回撤改善的 95% 区间|年化收益差的 95% 区间',
[(v,pp(m.loc['C','mdd']-m.loc['D_'+k,'mdd']),pp(b.loc[k,'mdd_low'])+' 至 '+pp(b.loc[k,'mdd_high']),pp(b.loc[k,'annual_low'])+' 至 '+pp(b.loc[k,'annual_high'])) for k,v in cases.items()])
industry=table('最大亏损行业|平均持仓权重|对 C 的损益贡献（百分点）',[(r.industry.split(' ',1)[1],fmt(r.avg_close_weight),pp(r.gross_contribution)) for r in c.itertuples()]+[('四行业合计',fmt(c.avg_close_weight.sum()),pp(c.gross_contribution.sum()))],(4,))
blocks={'@PERF@':perf('ABCD'),'@SUPPORT@':perf('EFG'),'@DATA@':series,'@PROFILE@':metrics('ABCD'),'@SENS@':sensitivity,'@UNC@':boot,'@IND@':industry,
    '@CHOICE@':''.join(f'<option value="{k}">{v}</option>' for k,v in cases.items()),
    '@WINDOW@':table('同一峰谷日期|费前损益|累计费用 / 期初净值|费后损益',[(name(k),fmt(w.loc[k,'gross']),fmt(w.loc[k,'fees']),fmt(w.loc[k,'net'])) for k in 'ABCD'],(2,3))}
template=(D/'report_template.html').read_text('utf-8-sig')
for a,v in blocks.items():
    assert template.count(a)==1,a
    template=template.replace(a,v)
(D/'index.html').write_text(template,encoding='utf8')

