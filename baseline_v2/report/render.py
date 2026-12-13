"""Generate the 8-page research brief from the frozen aggregate tables. Windows + Microsoft YaHei."""
from pathlib import Path
import json,sys,hashlib,datetime
D=Path(__file__).resolve().parent
P=D.parent
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
import pandas as pd,numpy as np
for n,digest in json.loads((P/'data/sha256.json').read_text('utf8')).items():
    if hashlib.sha256((P/'data'/n).read_bytes()).hexdigest()!=digest:raise ValueError(n)
if not __debug__:raise ValueError('Use Python without -O')
def data(n):return pd.read_csv(P/'data'/(n+'.csv'),float_precision='round_trip')
def select(n):return data(n).query("scenario=='main' and period=='all'").set_index('strategy')
main=select('portfolio_reference')
base=select('baseline_portfolios')
mat=data('portfolio_ranges').set_index(['scenario','period'])
boot=data('bootstrap_reference').query("period=='all'").set_index('strategy')
nav=data('portfolio_nav').rename(columns=lambda k:k.removeprefix('main/'))
ranges=data('factor_ranges').set_index(['outcome','factor','period'])
fm=data('factor_months').query("outcome=='strict'").pivot(index='entry_month',columns=['factor','scenario'],values='rank_ic').cumsum()
evt=data('event_summary').query("sample=='common' and factor=='orth' and direction=='恶化'").sort_values('formation_date')
cases=sorted(k for k in main.index if k.startswith('R_fn_'))
gap=data('window_attribution')
pool=data('formation_counts').sum(numeric_only=True)
fixed=data('fixed_window').set_index('strategy')
mid=main.groupby(main.index.str[0])[['annual','mdd','vol','sharpe']].median()
assert len(cases)==6 and all(nav[k].equals(nav[k.replace('R_fn','R_ofdi')]) for k in cases)
assert all(boot.loc[k].low<0<boot.loc[k].high for k in cases)
assert len(evt)==5 and len(nav)==1983 and mat.loc['main','all'].better_mdd==12
assert pool.scored_n==72175 and ranges.loc['strict','orth','full'].n==69069
assert np.isclose(mid.loc['V','mdd']-mid.loc['R','mdd'],.015057,atol=1e-6)
W,H=A4
for k,n in [('CN','msyh.ttc'),('BD','msyhbd.ttc')]:pdfmetrics.registerFont(TTFont(k,'C:/Windows/Fonts/'+n,subfontIndex=0))
navy='#132E43';teal='#007869';gray='#50677A';light='#E7EEF1';pale='#EEF6F4';rust='#AF491D';blue='#2F6394';white='#FFFFFF';dark='#223843'
M=43;U=W-2*M
name='地缘风险与价值股回撤_98期研究报告.pdf'
c=Canvas(str(D/name),pagesize=A4,pageCompression=1)
c.setTitle('地缘风险筛选能降低价值股组合的回撤吗？ | 98 期研究报告')
c.setAuthor('课程项目三 · 研究工作稿')
def box(x,t,w,h,col):
    c.setFillColor(HexColor(col));c.rect(x,H-t-h,w,h,fill=1,stroke=0)
def line(x,t,x2,t2,col=light,sz=.7):
    c.setStrokeColor(HexColor(col));c.setLineWidth(sz);c.line(x,H-t,x2,H-t2)
def wid(s,z,b=False):return pdfmetrics.stringWidth(s,'BD' if b else 'CN',z)
def text(x,t,s,z=10,col=dark,b=False,right=False,w=None):
    s=str(s)
    if w and wid(s,z,b)>w:z*=w/wid(s,z,b)
    width=wid(s,z,b);left=x-width if right else x
    assert left>=8 and left+width<=W-8 and t+z<H-8 and z>=7.1,(s,z,left,width)
    assert all(ord(k) in pdfmetrics.getFont('BD' if b else 'CN').face.charWidths for k in s if not k.isspace()),s
    c.setFillColor(HexColor(col));c.setFont('BD' if b else 'CN',z);c.drawString(left,H-t-z,s)
def para(y,s,x=M,w=U,z=10.6,h=18,col=dark,maxlines=4):
    lines=[];part=''
    for ch in s:
        if wid(part+ch,z)>w and ch not in '。），、%！？；』」':
            lines.append(part);part=''
        part+=ch
    if part:lines.append(part)
    assert len(lines)<=maxlines,(y,len(lines),s)
    for i,s0 in enumerate(lines):text(x,y+i*h,s0,z,col)
    return y+len(lines)*h
def page(i,sect,title,sub):
    c.bookmarkPage('sec'+str(i));c.addOutlineEntry(sect+'   '+title,'sec'+str(i))
    box(M,33,9,9,teal);text(M+16,31,'项目三   /   大数据分析 · 国际商务',9,navy,True)
    text(W-M,31,'课程研究稿    /    2026.12.13',8.7,gray,False,True)
    line(M,55,W-M,55)
    text(M,73,('%02d'%i)+'     '+sect,10,teal,True)
    text(M,97,title,21,navy,True,w=U)
    para(136,sub,z=10.7,h=17,col=gray,maxlines=2)
    line(M,790,W-M,790);text(M,801,'地缘风险与价值股回撤    /    98 期历史模拟',8.5,gray)
    text(W-M,800,f'{i:02d}   /   08',9,navy,True,True)
def end():c.showPage()
def h(y,s):text(M,y,s,13,navy,True)
def note(y,s):para(y,s,z=9.0,h=14.5,col=gray,maxlines=3)
def call(y,title,s,hh=82):
    box(M,y,U,hh,pale);box(M,y,3,hh,teal)
    text(M+14,y+10,title,11.6,teal,True)
    end=para(y+32,s,x=M+14,w=U-26,z=10.2,h=16,maxlines=4)
    assert end<=y+hh+1
def tab(y,head,rows,widths,dy=28,hot=(),left=(0,)):
    widths=[u*U/sum(widths) for u in widths]
    for i,row in enumerate([head]+list(rows)):
        t=y+i*dy
        if not i:box(M,t,U,dy,navy)
        elif i in hot:box(M,t,U,dy,pale)
        else:line(M,t+dy,W-M,t+dy,light)
        x=M
        for k,(s,w0) in enumerate(zip(row,widths)):
            text(x+7 if k in left else x+w0-7,t+(dy-10)/2-1,s,9.4 if i else 9,white if not i else (teal if i in hot else dark),not i or i in hot,k not in left,w=w0-13)
            x+=w0
def link(x,t,title,url,z=9.6):
    text(x,t,title,z,teal)
    w=wid(title,z);line(x,t+z+2,x+w,t+z+2,teal,.4)
    c.linkURL(url,(x,H-t-z-4,x+w,H-t+2),relative=0,thickness=0)
def plot(y,series,dates,lo,hi,mark,height=149):
    x=M+34;w=U-46
    def yy(v):return y+height*(hi-v)/(hi-lo)
    for v in mark:
        line(x,yy(v),x+w,yy(v),light if v not in [0,1] else '#A6B9BD')
        text(x-6,yy(v)-5,f'{v:.1f}',8,gray,False,True)
    for a,col,z in series:
        p=c.beginPath()
        for j,v in enumerate(a):
            assert lo-.01<=v<=hi+.01,(v,hi)
            (p.moveTo if j==0 else p.lineTo)(x+w*j/(len(a)-1),H-yy(v))
        c.setLineWidth(z);c.setStrokeColor(HexColor(col));c.drawPath(p)
    for j,d in enumerate(dates):
        yr=d[:4]
        if j==0 or (dates[j-1][:4]!=yr and j>3):text(x+w*j/(len(dates)-1)-8,y+height+6,yr,8.3,gray)
def label(y,items):
    xx=M
    for k,col in items:
        line(xx,y+6,xx+14,y+6,col,2.2);text(xx+19,y,k,9,gray);xx+=wid(k,9)+43
page(1,'研究结论','地缘风险筛选能降低价值股组合的回撤吗？','在同一批低市净率股票中，一组直接选股，另一组先剔除约三成地缘风险评分较高的股票。两组都以持有 25 只为目标，按相同规则交易。')
box(M,183,U,98,navy)
for i,(k,v,d) in enumerate([('纯价值组合','23.60%','最大回撤'),('加风险筛选','22.09%','最大回撤中位数'),('少跌幅度','1.51','个百分点')]):
    x=M+17+i*167
    text(x,194,k,10,'#D9ECEF');text(x,213,v,24,white,True);text(x,253,d,9.1,'#D9ECEF')
h(305,'目标为 25 只时回撤较小，换成 20 只或 30 只时结果反转')
para(333,'2018 年 8 月 1 日至 2026 年 10 月 8 日的 98 个持有期中，六条不同的筛选路径全期最大回撤都小于纯价值组合，其中三条的年化收益也更高。筛选后的年化收益中位数为 10.42%，只比纯价值高 0.04 个百分点。',h=17.5)
label(409,[('同池纯价值',navy),('风险筛选的六条路径','#4C9D91'),('同池低波动对照',rust)])
plot(437,[(nav[k],'#65AC9F',.8) for k in cases]+[(nav.L,rust,1.2),(nav.V,navy,1.45)],nav.date.tolist(),.5,2.8,[.5,1,1.5,2,2.5],142)
note(615,'图 1    1,983 个交易日的费后净值。初始资金为 1，数值 2 表示资金翻倍。每条线都是一条实际模拟路径，接近时会重叠。数据来自组合日净值表。')
call(679,'如何使用这个结果','相同选股范围内，简单的低波动筛选取得 11.88% 的年化收益和 21.86% 的最大回撤，两项均优于地缘风险筛选的中位数。目前适合用这个评分标记待核查的企业，单凭分数决定剔除仍缺乏稳定证据。',90)
end()
page(2,'数据与方法','哪些股票能得到风险评分？','海外销售可能受关税和出口限制影响。要检验这种风险能否帮助选股，先把企业海外收入、政策公布后的异常涨跌和股票对全球地缘风险变化的敏感度放到同一月份比较。')
h(186,'100 个形成月中，约五分之一的合格股票月具备完整评分')
for i,(k,n) in enumerate([('满足股票资格及四项控制',pool.pool),('两套海外收入均可用',pool.revenue),('另有完整的风险敏感度',pool.plus_gpr),('六种事件条件下均可评分',pool.scored_n)]):
    yy=219+i*28;text(M,yy,k,9.9,dark);box(201,yy+3,208,9,light);box(201,yy+3,208*n/pool.pool,9,teal if i==3 else blue)
    text(W-M,yy,f'{n:,}   /   {n/pool.pool:.2%}',9.7,navy,True,True)
note(337,'图 2    2018 年 7 月至 2026 年 10 月，一家公司在一个月份记一次。最终涉及 1,700 家公司。剔除当时的风险警示股、金融股和上市不足三年的股票，保留退市前历史。')
h(395,'先取三项月内排名的平均值，再剔除常见风格的线性影响')
for i,(k,s) in enumerate([('海外收入','取 18 个月有效期内已披露的境外收入占比。两个来源分别计算，不相加。23 份首发报告在 193 个股票月中替换了后来修订的比例。'),('事件受损','用事件前第 250 至第 11 个交易日拟合沪深 300 市场模型。累加前 1 日至后 10 日的异常收益，得到 CAR。收紧事件取负 CAR，缓和事件取正 CAR，混合事件单列。窗口结束后下一个交易日起，才将反应计入历史均值。'),('全球风险','取全球地缘政治风险指数 GPR 加 1 后的对数月度变化。用连续 36 个月的个股收益回归，控制市场收益，取风险变化系数的相反数。窗口截至形成月前两个月。')]):
    yy=[431,488,563][i];text(M,yy,k,10.6,teal,True);para(yy,s,x=M+78,w=U-78,z=10.15,h=16.2,maxlines=4)
call(634,'高分表示按这三项估算的风险较高','把三项转换成月内百分位后等权平均。再按月对对数市值、对数正市净率、60 日波动率和动量做带截距回归，以残差排名。两套收入来源、三种事件日、两种填补处理共形成 12 种计算口径。',94)
note(743,'资料来自 CSMAR、全球 GPR 指数和美国贸易代表办公室、美国商务部的政策公告，详见第 8 页。')
end()
page(3,'企业核查','海外收入有多大，能说明关税风险有多高吗？','同样是美国业务，年报里可能写的是客户、销售分部或技术服务。只有核对产品、原产地、报关时间和适用清单，才能进一步判断企业实际承担的关税。')
for i,(company,s,url,p) in enumerate([
 ('匠心家居    客户范围','2024 年向美国零售商销售的收入占公司总收入 58.84%，占美国市场收入 65.03%。同一个分子有两个分母，而且零售商只占美国客户的一部分。','https://static.cninfo.com.cn/finalpage/2025-04-23/1223217701.PDF#page=29','2024 年报，第 29 页'),
 ('安克创新    内部抵销','2024 年美国分部收入约 112.15 亿元，合并收入约 247.10 亿元。分部间交易需要抵销，直接相除会混用两种口径，无法得到美国外部客户销售占比。','https://static.cninfo.com.cn/finalpage/2025-04-29/1223379891.PDF#page=230','2024 年报，第 230 页'),
 ('百奥泰    服务与货物','2021 年报的美国收入约 192.37 万元，列在技术服务项下。客户在美国，只能说明收入归属，不能证明有一笔出口货物落在加征关税的清单里。','https://static.cninfo.com.cn/finalpage/2022-04-29/1213226439.PDF#page=217','2021 年报，第 217 页'),
 ('巨星科技    产品与税号','2018 年 4 月披露的两类产品，2017 年对美出口合计 833.4 万美元。对应的两项税号出现在当年 6 月公布的首批清单。仍需逐笔核实原产地、实际进口和豁免情况。','https://static.cninfo.com.cn/finalpage/2018-04-09/1204590136.PDF#page=1','2018 年 4 月公告，第 1 页'),
 ('徐工机械    证据的公布时间','公司 2018 年报记载了装载机批量出口美国，但该报告在 2019 年 4 月 30 日才披露。用这份年报解释业务是合理的，把它提前用于 2018 年事件前选股会引入未来信息。','https://static.cninfo.com.cn/finalpage/2019-04-30/1206163768.PDF#page=17','2018 年报，第 17 至 18 页')]):
    yy=181+i*88;line(M,yy,W-M,yy);text(M,yy+9,company,11.25,navy,True);link(402,yy+10,p,url,9)
    para(yy+33,s,z=10.1,h=16.5,maxlines=3)
link(M,629,'美国贸易代表办公室 2018 年第一批清单，第 5、27 页','https://ustr.gov/sites/default/files/enforcement/301Investigations/List%201.pdf#page=5',9.3)
call(665,'披露方式会影响哪些公司进入样本','在 98 个形成月中，1,114 个股票月标有“美国”“美国区”或“美国地区”，且通过了股票池和控制项筛选。它们都缺少程序认可的境外合计，未进入共同评分样本。未入样不能解释为低风险，未知税负也不能记为零。',100)
end()
page(4,'因子检验','低分股票没有普遍获得更高的后续收益','每月先按评分把股票分成五组，再观察下个持有期收益。秩相关系数（Rank IC）衡量两个排名的一致程度。正数表示评分高的股票，其后收益排名通常也较高。')
h(186,'调整后排名相关性较弱，方向与低分组收益更高的猜想相反')
label(220,[('原始评分的累计 IC',rust),('调整后评分的累计 IC',teal)])
plot(248,[(fm.raw.median(axis=1),rust,1.5),(fm.orth.median(axis=1),teal,1.6)],fm.index.tolist(),-.5,1.55,[-.5,0,.5,1,1.5],109)
note(393,'图 3    先按口径累加月度 IC，再逐月取中位数。累计 IC 没有收益单位。98 期平均 IC 的中位数从调整前的 +0.0069 变为调整后的 +0.0148。')
tab(440,['进入月份','期数','调整前 IC','调整后 IC','低减高月差（百分点）'],[[nm,int(ranges.loc['strict','orth',k].months),f"{ranges.loc['strict','raw',k].ic_mean_median:+.4f}",f"{ranges.loc['strict','orth',k].ic_mean_median:+.4f}",f"{ranges.loc['strict','orth',k].low_high_mean_median*100:+.3f}"] for k,nm in [('early','2018.08 - 2020.12'),('second','2021.01 - 2022.12'),('third','2023.01 - 2024.12'),('last','2025.01 - 2026.09'),('full','全部持有期')]], [128,53,93,93,143],dy=24,hot=(5,))
note(595,'表 1    各列取 12 种口径的中位数。调整后最低分组减最高分组的月均收益差为负，12 种口径中有 10 种的 95% 区间完全低于零，采用 3 阶 Newey-West 标准误。各口径高度相关。')
h(647,'五组年化收益中位数从 9.53% 递增至 16.18%')
para(677,'按月等权、连乘年化且未扣费，五组依次为 9.53%、10.87%、15.20%、15.65%、16.18%。12 种口径中有 7 种逐组递增。另按公告前的评分分组，五起收紧事件中，仅两起的低分组减高分组 CAR 中位数为正。事件较少，尚难判断筛选能否缓冲冲击。',z=10.25,h=17)
note(745,'资料来自严格收益月表和事件表。先分组，再排除无完整收益的记录。调整后各组至少有 34 个有效观测。')
end()
page(5,'价值策略','先固定选股范围，再比较同类策略','价格相对账面净资产较低的股票，既可能被低估，也可能面临更高的经营风险。主要比较限定在能计算风险评分的同一批股票里，尽量减少由样本范围带来的差异。')
h(180,'从每月选股到模拟成交')
for i,(k,v) in enumerate([('01   建池','要求市盈率、市净率均为正。最近 20 个交易日成交额完整，至少 15 天有成交，日均成交额不低于 2,000 万元。平均每期约 544 只股票同时通过这些要求并具备评分。'),('02   选股','按市净率从低到高选出前 30%。纯价值直接取最便宜的 25 只。风险筛选组在价值候选内重新排名，剔除分位高于 70% 的股票，再取市净率最低的 25 只。'),('03   交易','目标等权。月末形成信号，下个交易日收盘先卖后买，买卖单边各收 0.20%。涨停不买、跌停不卖，无成交或缺限价时暂停交易，未完成的指令随后重试。')]):
    y=211+i*65;text(M,y,k,10.5,teal,True);para(y,v,x=M+76,w=U-76,z=10.15,h=16,maxlines=3)
note(406,'2018 年 8 月末价值候选不足，主配置各组共同把目标改为 24 只。其余 97 期目标为 25 只。实际持股数还会受未成交订单影响。')
h(457,'低波动对照在年化收益和回撤两项上优于风险筛选的中位数')
summ=[]
for k,nm in [('V','同池纯价值'),('R','加调整后风险筛选'),('U','加原始风险筛选'),('L','加低波动筛选'),('A','宽池纯价值')]:
    g=mid.loc[k];summ.append([nm,f'{g.annual:.2%}',f'{g.mdd:.2%}',f'{g.vol:.2%}',f'{g.sharpe:.3f}'])
tab(487,['费后表现','年化收益','最大回撤','年化波动','夏普比率'],summ,[155,92,92,92,78],dy=26,hot=(1,2))
note(657,'表 2    两种风险筛选均取各自 12 种口径的中位数。低波动组以同一比例剔除历史波动较高的候选。宽池可以纳入未评分股票，单列作参考。数据来自 98 期组合统计表。')
para(708,'净值按实际经过的日历天数折算年化收益。波动率以每年 252 个交易日折算，夏普比率按零无风险利率计算。最大回撤是净值相对前期高点的最大跌幅，以正数列示。',z=10.2,h=16.8)
end()
page(6,'回撤归因','同样的筛选，为什么在 2019 年更有效？','纯价值组合在扩展窗口内最深的一次下跌发生于 2019 年。若只看从 2020 年开始的原窗口，最深的一次下跌发生于 2024 年。把两组固定在同一段日期，才能分清持仓和费用的影响。')
h(187,'两次纯价值组合从高点跌到低点的表现')
subsets=[gap[gap.peak.str.startswith(k)&gap.strategy.str.startswith('R_')] for k in ['2019','2024']]
assert all(len(g)==6 for g in subsets)
tab(218,['比较区间','天数','纯价值','风险筛选','少跌（百分点）'],[[f"{g.iloc[0].peak.replace('-','.')} 至 {g.iloc[0].trough[5:].replace('-','.')}",int(g.iloc[0].days),f"{g.value_return.iloc[0]:+.2%}",f"{g.filter_return.median():+.2%}",f"{g.advantage.median()*100:+.2f}"] for g in subsets],[158,51,87,92,121],dy=28,hot=(1,))
note(316,'表 3    区间均用 98 期回测的净值。天数为高点日收盘之后至低点日收盘的交易日数。筛选组与少跌幅度取六条路径的中位数。若各自寻找最大回撤，扩展窗口里的差距是 1.51 个百分点。')
h(367,'差额主要来自纯价值组独有股票的亏损')
items=[('only_value_reversed','纯价值组独有股票的损益取反'),('only_filter','筛选组独有股票的损益'),('shared','共同持股的损益差'),('fee_saving','纯价值组交易费减筛选组交易费'),('advantage','筛选组相对纯价值组少跌')]
tab(399,['相对表现的来源','2019 年（百分点）','2024 年（百分点）'],[[title]+[f"{g[k].mean()*100:+.3f}" for g in subsets] for k,title in items],[242,133,134],dy=25,hot=(5,))
note(562,'表 4    每天按前一交易日收盘持仓分类，损益除以各自区间起始净值。为让四项可以相加，本表用六条路径的算术平均数。表 3 回答典型差距有多大，表 4 解释平均差距由哪些损益构成。独立取整有尾差。')
call(627,'筛掉的股票在跌，换进来的股票也在跌','2019 年，避开纯价值组合独有的股票平均贡献约 5.95 个百分点，但筛选组独有的股票又亏掉约 2.85 个百分点。到 2024 年，两边独有股票造成的损失接近，换股的净好处明显变小。',94)
note(738,'来源为逐日模拟持仓、含分红收益与费用记录。两段日期均在看到结果后选定，只解释账面差额，无法识别地缘事件是否造成了这些损失。')
end()
page(7,'稳健性检验','换一个持股数，回撤优势就消失了','回撤改善等于同一设置下纯价值的最大回撤减去风险筛选的最大回撤。正数代表筛选后少跌。每次只改一项参数，并且都用对应的纯价值组合重新比较。')
h(184,'持股数量和剔除比例比交易费更能改变结果方向')
tab(216,['参数改动','年化变化（百分点）','回撤改善（百分点）'],[[nm,f"{mat.loc[k,'all'].annual_gain_median*100:+.2f}",f"{mat.loc[k,'all'].mdd_reduction_median*100:+.2f}"] for k,nm in [('main','主配置，25 只、剔除 30%'),('hold20','目标 20 只'),('hold30','目标 30 只'),('filter20','剔除 20%'),('filter40','剔除 40%'),('cost10bp','单边成本 0.10%'),('cost30bp','单边成本 0.30%')]], [199,155,155],dy=23.5,hot=(1,))
note(416,'表 5    年化变化按筛选组减纯价值组计算。两列分别取各口径的中位数。原窗口独立复跑 79 期，主配置回撤改善 0.32 个百分点，年化变化为 -0.08 个百分点。')
h(469,'主配置的六个重抽样区间都跨过零')
note(499,'图 4    圆点为观察到的回撤改善，横线为配对重抽样 95% 区间，单位为百分点。')
def xc(v):return M+158+(v+7)*26
for k in [-6,-4,-2,0,2,4]:
    x=xc(k);line(x,529,x,665,'#738A92' if k==0 else light,1.1 if not k else .65)
    text(x-5,673,f'{k:+d}' if k else '0',8.7,gray)
for i,k in enumerate(sorted(cases,key=lambda x:('m1 d0 p1'.index(x.split('_')[2]),x))):
    day={'m1':'提前一日','d0':'基准日','p1':'延后一日'}[k.split('_')[2]]
    fill='无填补' if k.endswith('f0') else '原生值'
    y=540+i*23
    text(M,y-6,day+'  /  '+fill,9.4,dark)
    r=boot.loc[k];v=(main.loc['V','mdd']-main.loc[k,'mdd'])*100
    line(xc(r.low*100),y,xc(r.high*100),y,'#81A4AE',1.8)
    c.setFillColor(HexColor(teal));c.circle(xc(v),H-y,3.6,fill=1,stroke=0)
    text(W-M,y-6,f'{v:+.2f}',9.6,teal,True,True)
para(703,'两套收入来源成对选出相同的持股，12 个名称实际对应六条路径。按连续 6 个自然月为一段，把两组日收益配对循环重抽 2,000 次。各区间均包含筛选后回撤变大的可能。抽样没有重新选股，也没有模拟新订单。',z=10.1,h=17)
end()
page(8,'结论与资料','这次实验可以支持什么判断？','在历史样本中，目标持股 25 只时风险筛选有助于减少最大回撤。对更换持股数或剔除比例后的结果，以及缺少统一披露的企业，还不能作同样判断。')
h(179,'对企业研究和策略评估的建议')
para(207,'先把高分作为企业调查线索。核对企业把产品卖给谁、从哪里发货、商品税号是否在清单内，以及相关公告在选股时能否看到。评估组合时保留同池纯价值与低波动两种对照，避免把简单的低波动效应当成地缘风险筛选的独有优势。')
h(282,'三处会影响解读的限制')
for i,(k,v) in enumerate([('可比样本','72,175 个可评分股票月中，最后两个形成月没有完整退出日。剩余 69,496 个里再排除 427 个缺少严格收益的记录，最终为 69,069 个。不能将结果直接推广到全部 A 股。'),('历史版本','公告日后的首个交易日近似可用日。部分估值、行业、财报和 GPR 的历史版本未逐期确认。企业国别和产品税号的证据仍不完整。当前分数仅用作地缘风险的代理。'),('退市资产','宽池有一笔广汇汽车退市持仓按末价估值。期末净值为 0.9337，若退市后按零回收并重算后续交易，则为 0.8990。实际回收未知，同池主比较未持有该笔资产。')]):
    y=312+i*61;text(M,y,k,10.3,teal,True);para(y,v,x=M+72,w=U-72,z=10.1,h=16,maxlines=3)
h(503,'数据、文献与复算')
para(531,'通过校内权限从 CSMAR 导出 2017 年 1 月至 2026 年 10 月的行情及相关财务资料。早至 2013 年 12 月的收益数据只用于滚动估计。2018 至 2025 年的 12 项政策公告用于构建历史事件窗口。电子附件给出原文、时间范围与计算代码，不附受限明细。',z=10.1,h=16.3)
link(M,597,'Caldara 与 Iacoviello（2022），Measuring Geopolitical Risk，AER 112(4)，1194-1225','https://www.aeaweb.org/articles?id=10.1257/aer.20191823',9.2)
for x,label0,url in [(M,'CSMAR 数据库','https://data.csmar.com/'),(146,'全球 GPR 指数','https://www.matteoiacoviello.com/gpr.htm'),(246,'美国关税公告','https://ustr.gov/about-us/policy-offices/press-office/press-releases/2018/june/ustr-issues-tariffs-chinese-products'),(338,'美国出口管制公告','https://www.govinfo.gov/content/pkg/FR-2024-12-05/html/2024-28267.htm'),(457,'退市决定','https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20240821_10760899.shtml')]:
    link(x,623,label0,url,9.2)
call(665,'AI 参与和课程使用范围','ChatGPT 与 Codex 参与了研究设想讨论、流程及参数建议、取数、编程、实证核查与文稿制作。现有提问记录为节选，不能据此确认全部创造性工作由团队独立完成。成员须据实说明决策来源和实际分工，并核对课程对创造性工作的要求。',100)
end()
c.save()
print(name)
