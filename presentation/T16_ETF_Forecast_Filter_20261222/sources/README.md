# ETF 海龟突破策略的仓位管理与入场选择

金融科技与人工智能课程小组项目。ETF 收盘突破过去 20 日高点后，策略面临两个决定。岭回归和梯度提升树预测未来五个交易日的平均真实波幅，用于确定买入股数。随机森林预测一笔交易退出时每单位止损风险的净盈亏，用于判断是否买入。两个实验各自与纯规则对照。

## 研究结果

我们用 12 只 ETF 训练，在其余 60 只 ETF 上做历史检验。连续回测覆盖 2016 年 1 月至 2026 年 11 月，共 3,180 次模拟开仓。以下收益均为扣除单边 0.10% 费用后的累计收益，差值按未舍入的数值计算。

| 问题 | 对照 | 模型 | 结果 |
| --- | ---: | ---: | --- |
| 五日波幅预测的平均绝对对数误差 | 0.2535 | 0.2152 | 较 20 日 ATR 降低 15.10% |
| 波幅敞口超过目标 25% 的笔数 | 381 | 331 | 校准后减少 50 笔 |
| 入场过滤，固定模型，2022–2025 年 | 0.423% | 0.866% | +0.443 个百分点 |
| 入场过滤，固定模型，2026 年 1–11 月 | 0.028% | −0.053% | −0.081 个百分点 |
| 入场过滤，逐年重训，连续回测 | 3.749% | 2.740% | −1.009 个百分点 |

仓位校准改善了敞口控制。过滤器的收益差随时期变化，以上三组收益差的配对 95% 区间都包含零。固定窗口和连续回测有重叠，不能相加。

[实验方案](research/design.md) · [模型选择](research/selection.json) · [固定窗口](output/pooled/fixed.csv) · [连续回测](output/pooled/metrics.csv) · [分年预测](output/pooled/years.csv) · [区间及诊断](output/pooled/diagnostics.json) · [模型清单](output/model/manifest.json)

## 从 GitHub 复现

仓库包含代码、冻结模型、研究计划、数据清单和汇总结果。完整行情与逐日账本保存在课程复现包中。建议使用 Python 3.13，在项目根目录执行。以下示例用 `python` 表示已激活的虚拟环境解释器。

```text
python -m pip install -r requirements.txt
python -m scripts.restore_snapshots --archive "路径/Turtle-AI-final.zip"
python -m unittest discover -s tests -q
python -m scripts.reproduce_study --output rerun
python -m scripts.verify_extension --root rerun
python -m scripts.verify_outcomes --root rerun
```

- `restore_snapshots` 只从本地压缩包恢复 87 份行情，校验整个批次的 SHA-256，保留已有文件。若直接解压整包，在解压目录用 `python -m scripts.restore_snapshots` 核对即可。
- 也可用 `python -m scripts.restore_snapshots --fetch` 按数据供应商条款重新获取。Windows 如缺少时区数据库，先安装 `tzdata`。供应商可能修订价格，脚本仅接受与清单完全相同的数据。若不一致请用本地复现包。
- 在未恢复数据的干净仓库中，45 项检查可独立运行，另 2 项会明确标记跳过。完整数据下共 47 项。训练和回测需完整数据。复跑目录必须是新目录。参考环境下，177 份结果按 SHA-256 逐份比对。不同数值库可能引起末位差异。
- 复跑后用浏览器打开 `rerun/研究结果.html`，可查逐笔订单与净值。使用 `python -m scripts.paper_figures --root rerun --dest rerun/final` 重画三幅论文插图需安装 ReportLab。脚本默认使用 Windows Arial，可用 `--regular` 和 `--bold` 指定字体。
- 模型参数以可读 JSON 存放在 `output/model`。不下载额外行情即可使用下方命令查看一个历史时点的模型输出。模拟程序不连接交易账户。

```text
python -m scripts.turtle_model score --symbol SPY --date 2022-03-25
```

## 课程项目协作记录

SPY 和 GLD 的两基金实验比较买入持有、海龟突破策略及逻辑回归过滤。以下文档保留课程分工和各阶段审核记录。

[查看六人十天项目规划](海龟交易系统项目规划（6人10天版）.docx)

[实验与实现设计](docs/实验与实现设计.md) · [任务完成情况与复核记录](docs/计划完成情况.md)

[2018 年上半年行情样例及复权说明](data/samples/2018H1/ETF_行情说明.md) · [SPY 日线](data/samples/2018H1/SPY_2018H1.csv) · [GLD 日线](data/samples/2018H1/GLD_2018H1.csv)。两只 ETF 各 125 行，可用于训练期接口联调和标签核对。正式实验使用 T06 冻结的全量行情。

[T06 冻结行情 t06-20261130](data/market/t06-20261130)包含 SPY、GLD 的 2010–2025 年日线，供回测和模型共用。复现步骤、校验值、质检结果及 T17 复跑步骤见[行情交付与复跑](docs/行情交付与复跑.md)。

## 成员分工

| 成员 | 主要职责 |
| --- | --- |
| 杨童乐 | 统筹进度，统一实验口径，集成成果并提交。 |
| 宋子墨 | 获取与清洗行情，冻结数据快照，记录质检结果。 |
| 程超凡 | 实现交易规则和回测，导出信号及逐笔交易。 |
| 农权淳 | 构造特征与标签，训练逻辑回归，输出入场概率。 |
| 张子超 | 独立核对成交及绩效，制作净值、回撤与案例图。 |
| 古凌风 | 编排汇报与幻灯片，准备讲稿和问答，组织彩排并主讲。 |

## 小组协作

1. 在 Issues 中认领任务，写明交付物和负责人。
2. 从最新的 `main` 创建任务分支，例如 `feature/backtest`。
3. 完成后提交 Pull Request，附上运行方式和验证结果，邀请一位组员核对后合并。
