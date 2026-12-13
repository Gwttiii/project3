# 数据、原始公告与方法出处

项目三 · 截至 2026-12-13 的阶段材料。事件、回归、组合和企业个案使用不同时间范围。下文的研究区间按实际输入列示，公告按披露日列示。PDF 页码从文件第一页开始计数，可能与正文页脚不同。网页没有固定页码时，链接指向原文。

## 一、市场与财务数据

来源为 [CSMAR 国泰安数据库](https://data.csmar.com/) 的校内导出文件和既有本地原始包。下表据原始字段说明、合并清单和研究视图整理。数据库入口需具备相应权限，表名及关键字段供有权限者定位。日期为各表可见记录范围或明确标注的筛选范围，不表示每只股票都有完整记录，也不代表文件下载日。

| 模块 | 表与区间 | 本项目用途及限制 |
|---|---|---|
| 日收益与交易条件 | `TRDNEW_Dalyr`，2017-01-02 至 2026-10-30，研究视图 11,770,778 行 | 用证券代码和日期对齐含分红日收益 `Dretwd`、交易状态、成交额和供应商填补标记。第五步从日源记录接回原始涨跌停价格。个股表最早记录不等于市场开市日 |
| 日度估值、控制与流动性 | `STK_MKT_DALYR`，2017-01-03 至 2026-10-30 | 估值及交易衍生口径。该表的 `Ret` 不能用作个股日收益。PE、PB 分母的历史修订仍有不确定性 |
| 日历与市场回报 | `TRD_Index`，沪深 300 代码 `000300`，2017-01-03 至 2026-10-30，共 2,384 个交易日 | 用 `Retindex` 做市场模型和月度复利。价格指数与个股含分红收益口径有差异。另有 2015–2016 年 488 个交易日及 2013-12 至 2014-12 的 267 个交易日，仅用于历史预热 |
| 月收益与动量 | `TRD_Mnth`，2017-01 至 2026-10 的 538,797 行与 2013-12 至 2016-12 的 97,583 行，合计 636,380 行 | 原生 `Mretwd` 用于滚动敏感度、动量和自然月标签对照。主检验收益另从逐日行情构造。未用零替代缺失收益 |
| 公司与行业 | `TRD_Co` 的上市日期记录 1990-12-10 至 2026-11-17，`STK_INDUSTRYCLASS` 的实施日期 1990-12-10 至 2026-12-03 | 研究仅取 2017-01 至 2026-10 的形成日。按上市满三年、ST／PT、P0207 金融业与已知退市节点筛选。行业实施日只能近似历史可得日，退市前历史保留 |
| 财务与公告 | `FS_Combas`、`FS_Comins`、`FS_Comscfd`，研究视图 2017-01-01 至 2026-09-30，另有 2016-12-31 前值。报表公告日 `IAR_Rept`，报告期 2016 年一季度至 2026 年三季度 | 只对常规季末合并报表做候选匹配，保留特殊报告期供审计。以公告后的首个市场交易日作为可用日代理，已知更正另作时间限制 |
| 海外营业收入 | `FN_Fn048`、`OFDI_OPERATEINCOME`，报告期 2017-12-31 至 2025-12-31 | 分别使用明确披露的境外汇总项，统一百分数和小数，不相加。18 个月有效期为项目选择。未披露不等于零。国别、最终目的地、报关和税负另查 |
| 更正与重述 | `AEC_FinResAnn`、`AEC_FinErrCrrct`，更正公告分别自 2017-01-05 和 2017-01-20 起，至 2026-12-10 | 以公告编号、公司、日期及会计科目追溯首发文件。研究截止日之后的信息只用于事后核查，不作为历史选股条件 |
| 关系与政策备查 | `OFDI_AFFCOMPINFO` 报告期 2017-06 至 2025-12，`OFDI_AFFCOMPFININFO` 为 2017-12 至 2024-12，`OFDI_SUBSEXIT` 为 2009-12 至 2020-12。中美关税政策表 `IME_CNTariffPol` 和 `IME_USTariffPol` 公告范围分别为 2017-01 至 2026-04、2025-01 至 2026-10 | 用作线索和范围核对。未将关联方名称、名单状态或政策表直接折算为上市公司的风险金额 |

本版日历截止 2026 年 10 月末。股票池构建时使用的历史观测库存不等于每期均可投资的证券。两个预热包已经验收。月表 2017-01 的 3,044 个重叠键和指数表 2015-01 的 300 个重叠键均逐字段吻合，不重复计入。早期数据只为滚动估计提供历史，不计作策略收益。

## 二、GPR 指数与回归

- Dario Caldara 与 Matteo Iacoviello，[Measuring Geopolitical Risk](https://www.aeaweb.org/articles?id=10.1257/aer.20191823)，*American Economic Review*，2022 年 4 月，112 卷第 4 期，第 1194–1225 页。论文说明如何通过报刊文章衡量地缘政治风险。
- [作者的 Geopolitical Risk Index 数据与编制说明](https://www.matteoiacoviello.com/gpr.htm)提供指数和下载入口。本项目使用已存月度快照中的全球 GPR。以 2013-11 为前值，2013-12 至 2026-10 共 155 个月度变化。中国分项、威胁分项及其他不确定性指数没有替代该变量。
- 本项目自行规定用相邻月 `log(1+GPR)` 之差，在控制沪深 300 月收益和常数项后估计个股敏感度，以负斜率描述受损方向。每个形成月用 36 个完整月，末月为形成月前两个月。补入早期收益后，最早可估形成月为 2017-01，三分量共同样本从 2018-07 开始，严格检验进入月从 2018-08 开始。原 79 期版本最早可估形成月为 2020-02。滞后不能证明所用快照就是当时的历史版本。该回归及三项等权方案均为本项目的探索性实现。

## 三、事件研究的 12 个公告日期

以美国贸易代表办公室（USTR）和美国商务部工业与安全局（BIS）的原始披露为依据。日期列取项目记录的公开事件日，基准映射取此后首个沪深 300 交易日。方向由项目编码。各公告日期、正式刊载日和生效日可能不同。未核实到分钟的事件保留前后各一交易日对照。

| 事件日期 | A 股基准日 | 方向 | 原始材料与定位 |
|---|---|---|---|
| 2018-06-15 | 2018-06-19 | 恶化 | [USTR 首批关税与后续拟议清单](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2018/june/ustr-issues-tariffs-chinese-products) |
| 2018-07-10 | 2018-07-11 | 恶化 | [USTR 约 2,000 亿美元商品征税提议](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2018/july/statement-us-trade-representative) |
| 2018-08-01 | 2018-08-02 | 恶化 | [USTR 拟议税率调整](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2018/august/statement-us-trade-representative) |
| 2019-08-13 | 2019-08-14 | 混合 | [USTR 部分商品延后或移除](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2019/august/ustr-announces-next-steps-proposed) |
| 2019-12-13 | 2019-12-16 | 缓和 | [USTR 第一阶段协议](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2019/december/united-states-and-china-reach) |
| 2020-05-15 | 2020-05-18 | 恶化 | [BIS 外国直接产品规则，5 月 19 日刊载](https://www.federalregister.gov/documents/2020/05/19/2020-10856/export-administration-regulations-amendments-to-general-prohibition-three-foreign-produced-direct) |
| 2022-10-07 | 2022-10-10 | 恶化 | [BIS 先进计算与半导体出口管制](https://media.bis.gov/press-release/commerce-implements-new-export-controls-advanced-computing-semiconductor-manufacturing-items-peoples) |
| 2023-10-17 | 2023-10-18 | 恶化 | [BIS 管制范围和参数更新](https://www.bis.gov/press-release/commerce-strengthens-restrictions-advanced-computing-semiconductors-semiconductor-manufacturing-equipment) |
| 2024-05-14 | 2024-05-15 | 混合 | [USTR 四年复审后提出调整](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2024/may/us-trade-representative-katherine-tai-take-further-action-china-tariffs-after-releasing-statutory) |
| 2024-09-13 | 2024-09-18 | 混合 | [USTR 复审后确定调整](https://ustr.gov/about-us/policy-offices/press-office/press-releases/2024/september/ustr-finalizes-action-china-tariffs-following-statutory-four-year-review) |
| 2024-12-02 | 2024-12-03 | 恶化 | [BIS 半导体设备及实体清单规则](https://www.bis.gov/press-release/commerce-strengthens-export-controls-restrict-chinas-capability-produce-advanced-semiconductors-military) |
| 2025-01-15 | 2025-01-16 | 恶化 | [BIS 代工及封测尽职调查](https://www.bis.gov/press-release/commerce-strengthens-restrictions-advanced-computing-semiconductors-enhance-foundry-due-diligence-prevent) |

2020-05-15 取自规则的日期条款及送交记录，未将 5 月 19 日刊载日期当成事件日。2022 年 10 月规则分阶段生效，见 [10 月 13 日联邦公报的 DATES 条款](https://www.govinfo.gov/content/pkg/FR-2022-10-13/html/2022-21658.htm)。2024 年 9 月关税调整的实施时间另见 [9 月 18 日正式公报第 1 页](https://ustr.gov/sites/default/files/89%20FR%2076581%20%28September%2018%2C%202024%29.pdf#page=1)。2025 年 1 月的代工规则见 [1 月 16 日正式公报](https://www.govinfo.gov/content/pkg/FR-2025-01-16/html/2025-00711.htm)。

以公告映射日为第 0 日，用第 −250 至 −11 个交易日估计市场模型，累计第 −1 至 +10 日异常收益。恶化事件取负 CAR，缓和事件取正 CAR，混合事件单列。事件窗结束后的下一交易日起才允许纳入历史受损项。同一政策的多次公告、相邻映射及重复出现的股票不可视为相互独立的冲击。

## 四、企业层证据能说明什么

### 关税、产品和实体清单

| 对象 | 公司与政策原文 | 可以支持的判断 |
|---|---|---|
| 巨星科技 | [2018-04-09 公告第 1–2 页](https://static.cninfo.com.cn/finalpage/2018-04-09/1204590136.PDF#page=1)，[2018-06-15 第一批清单第 5、27 页](https://ustr.gov/sites/default/files/enforcement/301Investigations/List%201.pdf#page=5)，[2018-06-20 正式公报](https://www.govinfo.gov/content/pkg/FR-2018-06-20/html/2018-13248.htm)，[2019-08-03 估算公告第 2–3 页](https://static.cninfo.com.cn/finalpage/2019-08-03/1206493344.PDF#page=2) | 公司所列两项税号能与清单核对。公告的产品估算不能充当公司实际纳税额，仍须核实原产地、适用期间及豁免 |
| 徐工机械 | [2019-04-30 披露的 2018 年报第 17–18、22 页](https://static.cninfo.com.cn/finalpage/2019-04-30/1206163768.PDF#page=17)，上列第一批清单第 5 页 | 有装载机对美出口的产品线索，缺少具体型号、地区和适用税号的交叉金额。该年报不能前推到 2018 年事件日 |
| 华大九天 | [2024-08-09 半年报第 7 页](https://static.cninfo.com.cn/finalpage/2024-08-09/1220824482.PDF#page=7)，[2024-12-03 公司公告](https://disc.static.szse.cn/download/disc/disk03/finalpage/2024-12-03/974c1d48-f42f-41e6-a910-e680b908636d.PDF)，[2024-12-05 最终规则第 9 页](https://www.govinfo.gov/content/pkg/FR-2024-12-05/pdf/2024-28267.pdf#page=9) | 英文名、别名和地址交叉核验上市主体。列名事实不能直接量化被限制交易或损失 |
| 其他上市主体核查示例 | [2022-10-11 大华股份公告](https://static.cninfo.com.cn/finalpage/2022-10-11/1214742452.PDF)，[2024-12-04 北方华创公告](https://static.cninfo.com.cn/finalpage/2024-12-04/1221919859.PDF)，[2024-12-05 正式规则](https://www.govinfo.gov/content/pkg/FR-2024-12-05/html/2024-28267.htm) | 区分新增列名、原条目修改、上市法人和子公司。此处列代表性例证，未据此推算全部公司的政策受损值 |

### 海外收入与美国业务

| 对象 | 公开报告及 PDF 页码 | 口径与处理 |
|---|---|---|
| 匠心家居 | [2024-04-25 第 25 页](https://static.cninfo.com.cn/finalpage/2024-04-25/1219794070.PDF#page=25)、[2025-04-23 第 29 页](https://static.cninfo.com.cn/finalpage/2025-04-23/1223217701.PDF#page=29)、[2026-04-24 第 6 页](https://static.cninfo.com.cn/finalpage/2026-04-24/1225280094.pdf#page=6) | 2023–2025 年美国零售商销售收入占集团总营收 56.06%、58.84%、67.08%。该客户子集与全美市场口径有别 |
| 安克创新 | [2023-04-19 第 192 页](https://static.cninfo.com.cn/finalpage/2023-04-19/1216460035.PDF#page=192)、[2024-04-25 第 224 页](https://static.cninfo.com.cn/finalpage/2024-04-25/1219800919.PDF#page=224)、[2025-04-29 第 230 页](https://static.cninfo.com.cn/finalpage/2025-04-29/1223379891.PDF#page=230)、[2026-04-10 第 224 页](https://static.cninfo.com.cn/finalpage/2026-04-10/1225090973.PDF#page=224) | 2022–2025 年按最终实现销售地划分主营业务。美国分部金额未单独扣除分部间抵销，不能直接用来计算美国外部客户净收入占比 |
| 嘉益股份 | [2024-03-30 第 31 页](https://static.cninfo.com.cn/finalpage/2024-03-30/1219461035.PDF#page=31)、[2026-04-29 第 10 页](https://static.cninfo.com.cn/finalpage/2026-04-29/1225236953.PDF#page=10) | 美国市场及订单转移的定性线索。未取得可合并的对美收入比例 |
| 百奥泰 | [2022-04-29 第 217 页](https://static.cninfo.com.cn/finalpage/2022-04-29/1213226439.PDF#page=217)及[第 242 页](https://static.cninfo.com.cn/finalpage/2022-04-29/1213226439.PDF#page=242) | 2021 年美国客户收入列在技术服务栏。按客户所在地归集的境外收入可以包含服务 |
| 荣昌生物与海泰新光 | 荣昌[2025-03-28 第 256 页](https://static.cninfo.com.cn/finalpage/2025-03-28/1222926603.PDF#page=256)、[2026-03-28 第 244 页](https://static.cninfo.com.cn/finalpage/2026-03-28/1225047293.PDF#page=244)。海泰[2025-04-25 第 239 页](https://static.cninfo.com.cn/finalpage/2025-04-25/1223285341.PDF#page=239)、[2026-04-25 第 209 页](https://static.cninfo.com.cn/finalpage/2026-04-25/1225187829.PDF#page=209) | 两家 2024、2025 年报明确对外收入按客户地区归属。此类证据不证明发货地、原产地、进口报关及实际税额 |
| 惠伦晶体 | [2019-04-27 第 17 页](https://static.cninfo.com.cn/finalpage/2019-04-27/1206120907.PDF#page=17)、[2020-04-25 第 17–18 页](https://static.cninfo.com.cn/finalpage/2020-04-25/1207609546.PDF#page=17) | 2018 年报同页两表地区归属冲突。争议地区推算单独隔离，次年比较列只用于复核 |

匠心家居和安克创新的不同口径合计对应共同样本中的 61 个股票月。其中 57 个有严格持有期收益，详见[五家企业核查](CASES.md)。企业举例不能外推为全样本的对美业务覆盖。上述国别与政策记录在本版均单列，未并入等权分数。

## 五、财务版本核对的 23 份首发报告

对更正线索指向的 193 个股票月（原 173 个，向前补入 20 个），逐一用同一份首发报告的境外收入和营业收入合计复算。公告日后首个交易日为可用日代理。这里给出可复核的原始文件，不公开数据库逐股行。更正线索来自事后检查，无法据此证明其他快照均无修订。代码为项目识别码，北交所涉及的新旧代码可查[北交所代码对照](https://www.bse.cn/code_mapping/200025792.html)。

| 股票代码 | 报告期末 | 公开日期 | 原始报告 |
|---|---|---|---|
| 000952 | 2021-12-31 | 2022-03-25 | [年报第 15–16 页](https://static.cninfo.com.cn/finalpage/2022-03-25/1212670144.PDF#page=15) |
| 001331 | 2024-12-31 | 2025-04-26 | [年报第 18 页](https://static.cninfo.com.cn/finalpage/2025-04-26/1223300905.PDF#page=18) |
| 002104 | 2018-12-31 | 2019-04-25 | [年报第 12–13 页](https://static.cninfo.com.cn/finalpage/2019-04-25/1206091178.PDF#page=12) |
| 002104 | 2019-12-31 | 2020-04-28 | [年报第 13–14 页](https://static.cninfo.com.cn/finalpage/2020-04-28/1207643355.PDF#page=13) |
| 002176 | 2018-12-31 | 2019-04-26 | [年报第 12–13 页](https://static.cninfo.com.cn/finalpage/2019-04-26/1206099379.PDF#page=12) |
| 002176 | 2019-12-31 | 2020-04-29 | [年报第 13–14 页](https://static.cninfo.com.cn/finalpage/2020-04-29/1207666807.PDF#page=13) |
| 002224 | 2021-12-31 | 2022-04-30 | [年报第 16 页](https://static.cninfo.com.cn/finalpage/2022-04-30/1213261812.PDF#page=16) |
| 002593 | 2020-12-31 | 2021-03-23 | [年报第 18–19 页](https://static.cninfo.com.cn/finalpage/2021-03-23/1209427600.PDF#page=18) |
| 300091 | 2022-12-31 | 2023-04-28 | [年报第 17 页](https://static.cninfo.com.cn/finalpage/2023-04-28/1216661425.PDF#page=17) |
| 300348 | 2020-06-30 | 2020-08-27 | [半年报第 141 页](https://static.cninfo.com.cn/finalpage/2020-08-27/1208263635.PDF#page=141) |
| 300376 | 2020-06-30 | 2020-08-20 | [半年报第 18–19 页](https://static.cninfo.com.cn/finalpage/2020-08-20/1208207439.PDF#page=18) |
| 300419 | 2020-12-31 | 2021-04-26 | [年报第 27–28 页](https://static.cninfo.com.cn/finalpage/2021-04-26/1209790114.PDF#page=27) |
| 300419 | 2021-12-31 | 2022-04-28 | [年报第 26–27 页](https://static.cninfo.com.cn/finalpage/2022-04-28/1213165483.PDF#page=26) |
| 300437 | 2019-12-31 | 2020-04-27 | [年报第 14–15 页](https://static.cninfo.com.cn/finalpage/2020-04-27/1207612551.PDF#page=14) |
| 300490 | 2021-12-31 | 2022-04-28 | [年报第 17 页](https://static.cninfo.com.cn/finalpage/2022-04-28/1213171882.PDF#page=17) |
| 300490 | 2022-12-31 | 2023-04-22 | [年报第 21–22 页](https://static.cninfo.com.cn/finalpage/2023-04-22/1216518773.PDF#page=21) |
| 300526 | 2020-12-31 | 2021-04-29 | [年报第 15 页](https://static.cninfo.com.cn/finalpage/2021-04-29/1209860591.PDF#page=15) |
| 300632 | 2022-12-31 | 2023-04-22 | [年报第 18 页](https://static.cninfo.com.cn/finalpage/2023-04-22/1216528308.PDF#page=18) |
| 300716 | 2019-12-31 | 2020-04-27 | [年报第 26–27 页](https://static.cninfo.com.cn/finalpage/2020-04-27/1207612858.PDF#page=26) |
| 688333 | 2023-12-31 | 2024-03-28 | [年报第 42 页](https://static.cninfo.com.cn/finalpage/2024-03-28/1219430438.PDF#page=42) |
| 920152 | 2024-12-31 | 2025-04-28 | [年报第 27 页](https://static.cninfo.com.cn/finalpage/2025-04-28/1223383226.PDF#page=27) |
| 920339 | 2025-12-31 | 2026-04-17 | [年报第 16 页](https://static.cninfo.com.cn/finalpage/2026-04-17/1225122500.PDF#page=16) |
| 920405 | 2024-12-31 | 2025-04-22 | [年报第 21 页](https://static.cninfo.com.cn/finalpage/2025-04-22/1223223171.PDF#page=21) |

三力士 2021 年报原文件后续被标为已取消。仅用于更正前的信息核查。股票代码 002176 的两份年报中，非海外分项有 0.01 个百分点的四舍五入差异。地区金额合计和海外分项均已核对。

## 六、第五步交易与退市处理

扩展回测的信号形成月从 2018-07 至 2026-08，共 98 期。原窗口从 2020-02 至 2026-08 单独复算，共 79 期。第五步沿用项目价值筛选规则，在同一可评分股票池比较纯价值与加入暴露筛选后的结果。用成交额、交易状态、供应商填补与原始限价约束模拟交易。成本和流动性阈值为实验参数，未模拟实际账户排队与市场冲击。组合计划在 2026-10-08 收盘请求清仓。

广汇汽车（600297）用于核对广池基准的期末残余估值，核查截止 2026-10-08。按公告可见时间区分如下。

| 原文 | 影响 |
|---|---|
| [2024-08-21 上交所终止上市决定](https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20240821_10760899.shtml)、[2024-08-22 公司公告第 1、3–4 页](https://static.cninfo.com.cn/finalpage/2024-08-22/1220939004.PDF#page=3) | 2024-08-28 摘牌，无退市整理期。旧红利如有未领取则继续保管发放，未承诺按股现金兑付 |
| [2024 年 9 月中信证券确权提示](https://www.citics.com/newsite/tzgg/ywgg/202409/t20240910_1191271.html)、[2024-10-30 主办券商报告第 1–2 页](https://static.cninfo.com.cn/finalpage/2024-10-30/1221570114.PDF#page=1) | 确权代码 400245，公告载明 2024-11-01 起挂牌转让。不能证明特定账户当时已完成确权或实际卖出 |
| [2025-01-02 股转系统股份变动公告第 2 页](https://www.neeq.com.cn/uploads/1/file/public/202501/20250102160129_cmur77s1iw.pdf#page=2)、[2025-05-06 公司公告第 1 页](https://static.cninfo.com.cn/finalpage/2025-05-06/1223476002.PDF#page=1) | 股份存续。2025-05-07 起调整为每周一次转让。不能把可转债 404004 的转股或兑付金额计入普通股回收 |

未取得可核定的普通股成交、交收或现金到账记录。保留末次估值，并另列零回收情景。两种结果都不能替代实际现金回收事实。

## 七、公开和复现范围

- **校内资料。** 按校内数据库权限取得的材料用于该课程项目。此处没有独立核验学校与供应商签署的授权条款，也不把登录权限视为互联网再分发许可。原始 ZIP、逐股行情、财务底表、个股因子、持仓成交日志和账户资料不随本说明提供。汇总结果对外发布范围仍须由提交人依实际协议核实。
- **公共原文。** 上述链接指向作者、监管部门、交易所、发行人公告或指定披露平台。公开可查不等于允许批量转载。论文、指数、公告和数据库的权利分别归相应权利人，代码许可不能代替数据许可。
- **版本和复核。** 本地复核依据为第一步合并清单和事件表、第二步面板清单、第三步首发修订记录、第四步检验规则及第五步交易规则。合规持有相应数据版本后才能重建底层面板。仓库中的汇总表只支持相应层级的核对。不同时间重新查询可能遇到已更正的报表或更新后的历史指数。AI 参与及原始记录边界见 [AI 使用说明](AI_USAGE.md)。

## 2026 年 12 月 13 日新增来源

沿用前述 CSMAR 机构授权及冻结版本全球 GPR。新增 TRD_Mnth（2013-12 至 2017-01，17 列，100,627 行）和 TRD_Index（2013-12-01 至 2015-01-31，8 列，4,305 行）。末月仅作重叠校验，股票月收益新增 97,583 条。市场基准只接入 000300 的 267 个早期交易日。未补造缺失回报。原始文件不在本包内。
