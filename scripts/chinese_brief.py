"""Build a single A4 page for a Chinese reader from the saved experiment evidence."""

from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from scripts.risk_audit import BASE, read_csv, read_json


ROOT = BASE / "output"
W, H = A4
LEFT, RIGHT = 41, W-41
INK, DIM, LINE, TEAL, RUST, PALE, BLUE = [HexColor(x) for x in
    ("#122F40", "#4C6170", "#D0DADE", "#006956", "#A94924", "#E9F4F1", "#51688C")]


def build():
    pdfmetrics.registerFont(TTFont("CN", "C:/Windows/Fonts/msyh.ttc", subfontIndex=0))
    pdfmetrics.registerFont(TTFont("CB", "C:/Windows/Fonts/msyhbd.ttc", subfontIndex=0))
    pdfmetrics.registerFont(TTFont("AR", "C:/Windows/Fonts/arial.ttf"))
    pdfmetrics.registerFont(TTFont("AB", "C:/Windows/Fonts/arialbd.ttf"))
    c = Canvas(str(ROOT / "中文成果速览.pdf"), pagesize=A4, invariant=1)
    c.setAuthor("金融科技与人工智能课程项目组")
    c.setTitle("AI 怎样改变海龟交易？｜研究成果速览")

    def label(x, top, s, size=10.6, color=INK, font="CN", align="left", limit=None):
        width = pdfmetrics.stringWidth(s, font, size)
        if limit is not None and width > limit:
            raise ValueError(f"{s} needs {width} of {limit} points")
        c.setFillColor(color)
        c.setFont(font, size)
        fn = {"left":c.drawString,"right":c.drawRightString,"center":c.drawCentredString}[align]
        fn(x, H-top, s)

    def text(top, s, size=10.6, color=INK):
        label(LEFT, top, s, size, color, limit=RIGHT-LEFT)

    def rule(top, x1=LEFT, x2=RIGHT, color=LINE, width=.7):
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.line(x1,H-top,x2,H-top)

    def rect(x, y, w, h, color):
        c.setFillColor(color)
        c.rect(x, H-y-h, w, h, stroke=0, fill=1)

    def heading(top, index, title):
        label(LEFT, top, index, 14, TEAL, "AB")
        label(LEFT+26, top, title, 14, INK, "CB")

    results = read_json(ROOT / "pooled" / "diagnostics.json")
    annual = read_csv(ROOT / "pooled" / "years.csv")
    scores = results["scores"]
    tracking = scores["tracking"]
    ci = results["intervals"]["forecast_gain_pct"]
    rule(30, color=TEAL, width=2.8)
    label(LEFT, 51, "金融科技与人工智能     /     课程研究速览", 10, TEAL, "CB")
    label(RIGHT, 51, "72 ETFs    /    2010 – 2026", 10, DIM, "AB", "right")
    label(LEFT, 89, "AI 怎样改变海龟交易？", 25, INK, "CB")
    text(113,"ETF 收盘价突破过去 20 日高点后，模型分别预测未来波幅和交易盈亏，辅助判断买多少、要不要买。")
    heading(150,"01","最稳定的改善出现在五日波幅预测上")
    label(LEFT,199,f"{scores['error_reduction_pct']:.2f}%",32,TEAL,"AB")
    label(LEFT,218,"相对 ATR 的误差降幅",10.5,INK,"CB")
    label(LEFT,237,f"95% 区间  {ci[0]:.2f}% – {ci[1]:.2f}%",9.5,DIM)
    x0 = 205
    dx = (RIGHT-x0)/11
    rule(232,x0,RIGHT)
    for i,r in enumerate(annual):
        x=x0+dx*(i+.5)
        v=float(r["gain_pct"])
        rect(x-9,232-2.15*v,18,2.15*v,TEAL)
        label(x,227-2.15*v,f"{v:.1f}",8.2,TEAL,"AB","center")
        label(x,245,r["year"][2:]+("*" if i==10 else ""),8.7,DIM,"AR","center")
    label(x0,261,"各年误差降幅（%）     * 2026 年统计到 11 月底",9,DIM)
    text(284,"12 只 ETF 用于训练，另 60 只用于评估。连续回测覆盖 3,180 次开仓，55 只基金的预测误差降低。")
    text(302,"岭回归和梯度提升树预测未来五日的平均真实波幅。前 36 只误差降低 15.69%，新增 24 只降低 14.15%。")
    rule(320)
    heading(347,"02","预测能改变股数，校准能减少过大的波幅敞口")
    text(369,"买卖日期不变。用股数 × 未来五日平均真实波幅 × 2 估计每笔的波动金额，目标为账户权益的 0.375%。")
    values=[("mid","固定预算"),("range","直接用预测"),("neutral","校准平均预算")]
    rect(LEFT,381,RIGHT-LEFT,23,PALE)
    for i,(x,word) in enumerate(zip((LEFT+8,228,345,453,RIGHT-8),
                                   ("仓位方法","低于目标的 75%","目标的 75%–125%","高于目标的 125%","平均绝对偏差"))):
        label(x,397,word,9.4,TEAL,"CB","left" if i==0 else "right")
    for i,(key,name) in enumerate(values):
        t=tracking[key]
        y=421+21*i
        label(LEFT+8,y,name,10.3,INK,"CB" if key=="neutral" else "CN")
        for x,v in zip((228,345,453,RIGHT-8), [f"{t['below_75']:,}",f"{t['within_25']:,}",
                                                f"{t['above_125']:,}",f"{100*t['mean_abs_deviation']:.2f}%"]):
            label(x,y,v,10.2,TEAL if key=="neutral" else INK,"AB" if key=="neutral" else "AR","right")
        rule(y+6)
    text(489,"校准后，达标交易多 89 笔，明显超出目标的交易少 50 笔。另看 3,177 笔已平仓交易，单笔净亏损超过")
    text(506,"账户权益 0.5% 的次数从 152 降至 137。实际亏损和波幅敞口分开计算，亏损频率的变化仍有不确定性。")
    heading(541,"03","收益随时期变化，校准仓位与过滤交易要分开看")
    rect(LEFT,553,RIGHT-LEFT,23,PALE)
    for i,(x,word) in enumerate(zip((LEFT+8,300,380,RIGHT-8),
                                   ("比较样本","纯规则","收益过滤","累计净收益差（百分点）"))):
        label(x,569,word,9.5,TEAL,"CB","left" if i==0 else "right")
    windows = (("A 组 16 只 · 2022–2025","panel/transfer-2022"),
               ("B 组 20 只 · 2022–2025","replication/replication-2022"),
               ("C 组 24 只 · 2022–2025","size-validation/fixed-2022"),
               ("A、B 组 36 只 · 2026 年 1–11 月","replication/later-2026"),
               ("60 只 · 2016 至 2026 年 11 月连续","pooled"))
    for i,(name,sub) in enumerate(windows):
        y=593+20*i
        perf={r["model"]:float(r["cumulative_return_pct"]) for r in read_csv(ROOT/sub/"metrics.csv")}
        a,b=perf["full"],perf["forest_gate"]
        label(LEFT+8,y,name,10.1)
        for x,v in ((300,a),(380,b)):
            label(x,y,f"{v:.3f}%",10.2,INK,"AR","right")
        label(RIGHT-8,y,f"{b-a:+.3f}",10.4,TEAL if b>=a else RUST,"AB","right")
        rule(y+6)
    text(699,"另在 60 只基金的仓位实验中，固定预算和校准仓位的累计净收益分别为 2.865% 和 2.974%，最大回撤")
    text(717,"分别为 1.323% 和 1.300%。收益差的区间包含零。AI 最可靠的作用是预测波动，帮助仓位接近目标。")
    rule(739,color=TEAL,width=1.2)
    text(758,"口径　每只基金初始 5 万美元，单边费用 0.10%。过滤实验的止损预算为 0.50%，仓位实验以 0.375% 为目标。",9,DIM)
    text(775,"固定模型训练截至 2021 年。连续回测逐年重训，保留跨年持仓。不同窗口有重叠，收益不可相加。",9,DIM)
    text(792,"来源　Yahoo Finance 行情与项目历史模拟。预测误差采用平均绝对对数误差。英文报告第 3 至 7 页详述实验结果。",9,DIM)
    c.save()


if __name__ == "__main__":
    build()
