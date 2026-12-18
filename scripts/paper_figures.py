"""Generate print-resolution vector figures from the reconciled CSV and JSON ledgers."""

import argparse
import csv
import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from scripts.portfolio_paths import FIXED, portfolio_returns


INK, DIM, GRID, TEAL, BLUE, RUST = map(HexColor, (
    "#152F3F", "#4D6170", "#D0DADF", "#006956", "#536A91", "#A74023",
))
WIDTH = 456


def rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def figure(output, name, height, title):
    c = canvas.Canvas(str(output / (name+".pdf")), pagesize=(WIDTH, height), invariant=1)
    c.setTitle(title)
    c.setAuthor("Financial Technology and Artificial Intelligence course project")
    return c


def label(c, x, y, value, size=10, color=INK, bold=False, anchor="left"):
    c.setFillColor(color)
    c.setFont("FigureBold" if bold else "FigureRegular", size)
    method = {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[anchor]
    method(x, y, str(value))


def line(c, x1, y1, x2, y2, color=GRID, width=.6, dash=()):
    c.setLineWidth(width)
    c.setStrokeColor(color)
    c.setDash(dash)
    c.line(x1, y1, x2, y2)
    c.setDash([])


def annual(root, output):
    data = rows(root / "pooled" / "years.csv")
    totals = json.loads((root / "pooled" / "diagnostics.json").read_text(encoding="utf-8"))["scores"]
    if sum(int(r["n"]) for r in data) != totals["matured"]:
        raise ValueError("Annual count mismatch")
    c = figure(output, "annual", 154, "Reduction in entry-date forecast error versus Wilder ATR")
    label(c, 1, 142, "Reduction in mean absolute log error versus ATR", 11, bold=True)
    label(c, WIDTH-1, 142, f"All entries   {float(totals['error_reduction_pct']):.2f}%", 10, TEAL, True, "right")
    left = 30
    for level in (0, 10, 20, 30):
        y = 33 + level * 3.07
        line(c, left, y, WIDTH, y)
        label(c, left-5, y-3, f"{level}%", 9, DIM, anchor="right")
    step = (WIDTH-left)/len(data)
    label(c, left-5, 4, "n", 9, DIM, anchor="right")
    for i, r in enumerate(data):
        x = left + (i+.5)*step
        v = float(r["gain_pct"])
        c.setFillColor(TEAL)
        c.rect(x-11, 33, 22, v*3.07, stroke=0, fill=1)
        label(c, x, 37+v*3.07, f"{v:.1f}", 9.4, TEAL, True, "center")
        label(c, x, 18, r["year"] + ("*" if i == len(data)-1 else ""), 9.3, INK, anchor="center")
        label(c, x, 4, r["n"], 8.7, DIM, anchor="center")
    c.save()


def sizing(root, output):
    data = json.loads((root / "pooled" / "diagnostics.json").read_text(encoding="utf-8"))["scores"]
    c = figure(output, "budgets", 105, "Distribution of dollar range exposure relative to target")
    keys = (("below_75", BLUE, "Below 75%"), ("within_25", TEAL, "75% to 125%"), ("above_125", RUST, "Above 125%"))
    for j, (_, color, title) in enumerate(keys):
        x = [108, 220, 344][j]
        c.setFillColor(color)
        c.rect(x, 91, 9, 9, stroke=0, fill=1)
        label(c, x+14, 91, title, 10)
    for i, (name, title) in enumerate((("mid", "Fixed budget"), ("range", "Direct forecast"),
                                       ("neutral", "Calibrated"))):
        y, x = 61-i*29, 108
        label(c, 1, y+6.7, title, 10.5, bold=True)
        for key, color, _ in keys:
            count = data["tracking"][name][key]
            width = (WIDTH-108)*count/data["matured"]
            c.setFillColor(color)
            c.rect(x, y, width, 21, stroke=0, fill=1)
            label(c, x+width/2, y+6.7, f"{count:,}", 10, HexColor("#FFFFFF"), True, "center")
            x += width
    c.save()


def paths(root, output):
    c = figure(output, "paths", 172, "Cumulative net returns across all 60 evaluation ETFs")
    label(c, 1, 159, "Cumulative net return, 60 ETFs", 11, bold=True)
    for x, name, color, dash in ((229, "Rule only", BLUE, (4, 2)), (327, "Payoff filter", TEAL, ())):
        line(c, x, 162, x+21, 162, color, 1.6, dash)
        label(c, x+26, 159, name, 10, color, True)
    for i, (title, folders, lo, hi, ticks) in enumerate((
        ("Fixed model, 2022 to 2025", FIXED[2022], -1, 1.5, (-1, 0, 1)),
        ("Annual refits, 2016 to Nov 2026", ("pooled",), -1, 5, (-1, 0, 2, 4)),
    )):
        dates, series = portfolio_returns(root, folders)
        left, span = 27 + i*230, 196
        label(c, left, 140, title, 10.1, INK, True)
        def y(value):
            return 22 + 104*(value-lo)/(hi-lo)
        for tick in ticks:
            line(c, left, y(tick), left+span, y(tick), GRID if tick else DIM, .55)
            label(c, left-5, y(tick)-3, f"{tick}%", 9, DIM, anchor="right")
        years = sorted({d[:4] for d in dates})
        for j, year in enumerate(years):
            if i == 1 and j % 2:
                continue
            indices = [k for k, day in enumerate(dates) if day.startswith(year)]
            center = left + span*.5*(indices[0]+indices[-1])/(len(dates)-1)
            label(c, center, 5, year, 8.6, DIM, anchor="center")
            if j:
                at = left + span*indices[0]/(len(dates)-1)
                line(c, at, 20, at, 126, GRID, .4, (2, 3))
        for name, color, dash in (("full", BLUE, (3.4, 1.6)), ("forest_gate", TEAL, ())):
            values = series[name]
            if min(values) < lo or max(values) > hi:
                raise ValueError(f"Chart bounds would clip {title} ({name})")
            path = c.beginPath()
            for j, v in enumerate(values):
                x = left+span*j/(len(values)-1)
                (path.lineTo if j else path.moveTo)(x, y(v))
            c.setLineWidth(.95 if dash else 1.07)
            c.setLineJoin(1)
            c.setDash(dash)
            c.setStrokeColor(color)
            c.drawPath(path)
            c.setDash([])
            c.setFillColor(color)
            c.circle(x, y(values[-1]), 2, stroke=0, fill=1)
    c.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("output"))
    parser.add_argument("--dest", type=Path, default=Path("output/final"))
    parser.add_argument("--regular", default="C:/Windows/Fonts/arial.ttf")
    parser.add_argument("--bold", default="C:/Windows/Fonts/arialbd.ttf")
    options = parser.parse_args()
    pdfmetrics.registerFont(TTFont("FigureRegular", options.regular))
    pdfmetrics.registerFont(TTFont("FigureBold", options.bold))
    options.dest.mkdir(parents=True, exist_ok=True)
    for draw in (annual, sizing, paths):
        draw(options.root, options.dest)
