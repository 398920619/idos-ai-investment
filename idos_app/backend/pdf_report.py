"""IDOS 投资决策助手 - PDF 分析报告生成（reportlab，自带中文字体）。

接收前端传来的分析结果 JSON（与 /api/stock/analyze 返回结构一致），
生成一份可下载的 PDF 报告：基本信息 / 财务要点 / 估值与蒙特卡洛情景 /
IDOS 五步分析报告（Markdown）/ 预先失败推理 5 角 / 免责声明。
中文字体使用 reportlab 内置 STSong-Light（无需外部字体文件）。
"""
import io
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak,
)
from reportlab.graphics.shapes import Drawing, Rect, String, Line

# 注册中文字体（reportlab 内置 CID 字体，支持中文）
try:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    CJK = "STSong-Light"
except Exception:
    CJK = "Helvetica"

# ---------- 颜色 ----------
NAVY = colors.HexColor("#0f172a")
SLATE = colors.HexColor("#475569")
RED = colors.HexColor("#4169d8")
GREEN = colors.HexColor("#8b78b9")
LINE = colors.HexColor("#cbd5e1")
BG = colors.HexColor("#f1f5f9")


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("CJKTitle", fontName=CJK, fontSize=18, leading=24,
                          textColor=NAVY, spaceAfter=4, alignment=TA_CENTER))
    ss.add(ParagraphStyle("CJKSub", fontName=CJK, fontSize=9.5, leading=14,
                          textColor=SLATE, alignment=TA_CENTER, spaceAfter=10))
    ss.add(ParagraphStyle("CJKH2", fontName=CJK, fontSize=13, leading=18,
                          textColor=NAVY, spaceBefore=12, spaceAfter=5))
    ss.add(ParagraphStyle("CJKBody", fontName=CJK, fontSize=9.5, leading=14,
                          textColor=colors.black, spaceAfter=3))
    ss.add(ParagraphStyle("CJKSmall", fontName=CJK, fontSize=8.5, leading=12,
                          textColor=SLATE))
    ss.add(ParagraphStyle("CJKQuote", fontName=CJK, fontSize=9, leading=13,
                          textColor=SLATE, leftIndent=10, spaceAfter=3))
    ss.add(ParagraphStyle("CJKCell", fontName=CJK, fontSize=9, leading=12,
                          textColor=colors.black))
    ss.add(ParagraphStyle("CJKCellH", fontName=CJK, fontSize=9, leading=12,
                          textColor=colors.white))
    ss.add(ParagraphStyle("CJKFoot", fontName=CJK, fontSize=8, leading=11,
                          textColor=SLATE, alignment=TA_CENTER))
    return ss


def _esc(s):
    if s is None:
        return ""
    s = str(s)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _rich(text):
    """将一段文本中的 **x** 转为 <b>x</b>，并做 XML 转义。"""
    text = _esc(text)
    # 替换 **bold** -> <b>bold</b>
    import re
    # Only HTTP(S) references become links; other schemes remain plain text.
    text = re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)', lambda m: '<link href="'+m[2].replace('"','&quot;')+'" color="#4169d8">'+m[1]+'</link>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = text.replace("`", "")
    return text


def _md_to_flowables(md, S):
    """极简 Markdown -> reportlab flowables（标题/引用/列表/段落/分割线）。"""
    flow = []
    import re
    lines=(md or "").split("\n")
    skip=0
    for idx,raw in enumerate(lines):
        if idx<skip:continue
        line = raw.rstrip()
        if '|' in line and idx+1<len(lines) and re.fullmatch(r'[\s|:\-]+',lines[idx+1]) and '-' in lines[idx+1]:
            cells=lambda x:[Paragraph(_rich(t.strip()),S['CJKCell']) for t in x.strip().strip('|').split('|')]
            rows=[cells(line)];end=idx+2
            while end<len(lines) and lines[end].strip().startswith('|'):
                row=cells(lines[end])
                if len(row)==len(rows[0]):rows.append(row)
                end+=1
            table=Table(rows,colWidths=[460/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),BG),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.4,LINE),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
            flow.extend([table,Spacer(1,6)]);skip=end
            continue
        if line.startswith("### "):
            flow.append(Paragraph(_rich(line[4:]), S["CJKBody"]))
            flow.append(Spacer(1, 2))
            continue
        if line.startswith("## "):
            flow.append(Paragraph(_rich(line[3:]), S["CJKH2"]))
            continue
        if line.startswith("# "):
            flow.append(Paragraph(_rich(line[2:]), S["CJKH2"]))
            continue
        if line.startswith("> "):
            flow.append(Paragraph(_rich(line[2:]), S["CJKQuote"]))
            continue
        if line.startswith("- ") or line.startswith("* "):
            flow.append(Paragraph("• " + _rich(line[2:]), S["CJKBody"]))
            continue
        if line.strip() == "---":
            flow.append(HRFlowable(width="100%", thickness=0.5, color=LINE,
                                  spaceBefore=4, spaceAfter=4))
            continue
        if line.strip() == "":
            flow.append(Spacer(1, 3))
            continue
        flow.append(Paragraph(_rich(line), S["CJKBody"]))
    return flow


def _hist_drawing(hist, price, cur):
    """用手绘柱状图展示蒙特卡洛分布（高于现价红/低于绿）。"""
    if not hist or not hist.get("bins"):
        return None
    bins = hist["bins"]
    counts = hist["counts"]
    n = len(bins)
    if n == 0:
        return None
    W, H = 460, 150
    padL, padR, padT, padB = 8, 8, 16, 18
    gap = (bins[1] - bins[0]) / 2 if n > 1 else 1
    x0 = bins[0] - gap
    x1 = bins[n - 1] + gap
    if x1 <= x0:
        x1 = x0 + 1
    plotW = W - padL - padR
    plotH = H - padT - padB
    maxC = max(counts) or 1
    d = Drawing(W, H)
    bw = plotW / n * 0.82
    for i in range(n):
        x = padL + (bins[i] - x0) / (x1 - x0) * plotW - bw / 2
        h = (counts[i] / maxC) * plotH
        y = padT
        col = RED if bins[i] > (price or 0) else GREEN
        d.add(Rect(x, y, bw, h, fillColor=col, strokeColor=None,
                   fillOpacity=0.8))
    # 基线
    d.add(Line(padL, padT, W - padR, padT, strokeColor=LINE, strokeWidth=0.5))
    # X 轴端点标注
    d.add(String(padL, 4, _fmt(x0), fontName=CJK, fontSize=7, fillColor=SLATE))
    d.add(String(W - padR, 4, _fmt(x1), fontName=CJK, fontSize=7,
                 fillColor=SLATE, textAnchor="end"))
    d.add(String(W / 2, H - 12, f"估值分布（{cur}）·蓝=高于现价 浅紫=低于现价",
                 fontName=CJK, fontSize=7.5, fillColor=SLATE, textAnchor="middle"))
    return d


def _fmt(v, c=2):
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    try:
        return f"{v:,.{c}f}"
    except Exception:
        return str(v)


def _b(v):
    if v is None:
        return "—"
    return f"{v/1e9:,.2f}B"


def _pct(v, c=2, unit='fraction'):
    import math
    if not isinstance(v, (int,float)) or isinstance(v,bool) or not math.isfinite(v):
        return "—"
    return f"{v*(1 if unit=='percent' else 100):.{c}f}%"


def build_pdf(result):
    """根据分析结果 JSON 生成 PDF，返回 bytes。"""
    data = result.get("data", {}) or {}
    from overview_metrics import build as overview_metrics
    ratio_context = overview_metrics(data)
    val = result.get("valuation", {}) or {}
    idos = result.get("idos_report") or {}
    pref = result.get("prefailure") or {}
    cur = data.get("currency", "CNY")
    S = _styles()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm,
        title=f"IDOS {data.get('name','')} 分析报告",
    )
    story = []

    # 标题
    story.append(Paragraph(f"{_esc(data.get('name','—'))}（{_esc(data.get('code','—'))}）IDOS 投资决策分析报告", S["CJKTitle"]))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    src_txt = {'live':'接口数据，时点见来源','sample':'离线样例','official_reference':'官方年报参考'}.get(data.get('data_source'),'来源待核验')
    story.append(Paragraph(
        f"生成时间：{now}　|　数据来源：{src_txt}　|　估值模型：{_esc(val.get('model','—'))}"
        f"{('　|　年报年份：'+str(data.get('report_year'))) if data.get('report_year') else ''}",
        S["CJKSub"]))
    story.append(HRFlowable(width="100%", thickness=1, color=NAVY, spaceAfter=8))

    # —— 结论速览卡（一页看懂） ——
    sc0 = (val.get("scenarios") or {})
    _p50 = sc0.get("neutral_p50")
    _price = data.get("price")
    _up = sc0.get("implied_upside_p50")
    if _up is None and _p50 and _price:
        _up = (_p50 / _price - 1) * 100
    _grade = (val.get("upside_grade") or val.get("grade") or "—")
    sizing = None
    try:
        from position_sizing import kelly_scenario
        raw_sizing = result.get("position_sizing") or {}
        if raw_sizing.get("input"):
            sizing = kelly_scenario(raw_sizing["input"])
    except (ValueError, TypeError, AttributeError):
        pass
    _pos = sizing["position_pct"] if sizing else None
    kpi = [["估值模型", _esc(val.get("model", "—")),
            "上行空间", f"{_fmt(_up, 1)}%" if _up is not None else "—"],
           ["评级", _esc(str(_grade)),
            "凯利情景仓位", f"{_fmt(_pos, 2)}%（未校准）" if _pos is not None else "待填写假设"],
           ["现价", f"{_fmt(_price)} {cur}",
            "模型 P50", f"{_fmt(_p50)} {cur}"],
           ["行业", _esc(data.get("sector", "—") or "—"),
            "安全边际", f"{_fmt(sc0.get('margin_of_safety_p50'), 1)}%"]]
    tk = Table(kpi, colWidths=[26 * mm, 60 * mm, 26 * mm, 60 * mm])
    tk.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), CJK, 9.5),
        ("BACKGROUND", (0, 0), (0, -1), BG),
        ("BACKGROUND", (2, 0), (2, -1), BG),
        ("TEXTCOLOR", (0, 0), (0, -1), SLATE),
        ("TEXTCOLOR", (2, 0), (2, -1), SLATE),
        ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#eef4ff")),
        ("BACKGROUND", (3, 0), (3, -1), colors.HexColor("#eef4ff")),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(Paragraph("结论速览", S["CJKH2"]))
    story.append(tk)
    story.append(Spacer(1, 6))

    # —— 基本信息 ——
    story.append(Paragraph("一、基本信息", S["CJKH2"]))
    info = [
        ["市场", _esc(data.get("market", "—")),
         "现价", f"{_fmt(data.get('price'))} {cur}"],
        ["行业", _esc(data.get("sector", "—") or "—"),
         "总市值", f"{_fmt(data.get('market_cap',0)/1e9 if data.get('market_cap') else None)}B {cur}"],
        ["报告年份", _esc(data.get("report_year", "—") or "—"),
         "财报币种", _esc(data.get("financial_currency", cur))],
        ["数据来源", src_txt,
         "是否金融", "是" if data.get("is_financial") else "否"],
    ]
    t = Table(info, colWidths=[26 * mm, 60 * mm, 26 * mm, 60 * mm])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), CJK, 9),
        ("BACKGROUND", (0, 0), (0, -1), BG),
        ("BACKGROUND", (2, 0), (2, -1), BG),
        ("TEXTCOLOR", (0, 0), (0, -1), SLATE),
        ("TEXTCOLOR", (2, 0), (2, -1), SLATE),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t)

    # —— 财务要点 ——
    story.append(Paragraph("二、财务要点", S["CJKH2"]))
    fin = [
        ["营收", _b(data.get("revenue")), "净利润", _b(data.get("net_income"))],
        ["EPS(每股)", _fmt(data.get("eps")), Paragraph(_esc(ratio_context['roe_label']), S['CJKCell']), _pct(data.get("roe"),unit='percent')],
        [Paragraph(_esc(ratio_context['payout_label']), S['CJKCell']), _pct(data.get("payout_ratio")), "每股股利", _fmt(data.get("dps"))],
        ["股息率", f"{_fmt(data.get('dividend_yield'))}%", "每股FCF", _fmt(data.get("fcf_per_share"))],
        ["自由现金流", _b(data.get("fcf")), "净负债", _b(data.get("net_debt"))],
        ["总股本", f"{_fmt(data.get('shares',0)/1e8 if data.get('shares') else None)}亿", "净资产", _b(data.get("equity"))],
    ]
    t2 = Table(fin, colWidths=[30 * mm, 56 * mm, 30 * mm, 56 * mm])
    t2.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), CJK, 9),
        ("BACKGROUND", (0, 0), (0, -1), BG),
        ("BACKGROUND", (2, 0), (2, -1), BG),
        ("TEXTCOLOR", (0, 0), (0, -1), SLATE),
        ("TEXTCOLOR", (2, 0), (2, -1), SLATE),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t2)

    # —— 关键比率与口径（用户可自行核对） ——
    ratio_rows = [["指标", "数值", "计算口径 / 说明"],
                  [Paragraph(_esc(ratio_context["roe_label"]), S["CJKCell"]), _pct(data.get("roe"),unit='percent'),
                   Paragraph(_esc(ratio_context["roe_basis"]), S["CJKCell"])],
                  ["PE", _fmt(data.get("pe_ttm")),
                   _esc(data.get("pe_basis") or "总市值 / 归母净利")],
                  ["PB", _fmt(data.get("pb")),
                   _esc(data.get("pb_basis") or "总市值 / 归母净资产")],
                  ["毛利率", f"{_fmt(data.get('gross_margin'))}%", "（营收 - 营业成本）/ 营收"],
                  ["净利率", f"{_fmt(data.get('net_margin'))}%", "归母净利 / 营收"],
                  ["资产负债率", f"{_fmt(data.get('debt_ratio'))}%", "总负债 / 总资产"]]
    tr = Table(ratio_rows, colWidths=[24 * mm, 30 * mm, 118 * mm])
    tr.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), CJK, 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(Paragraph("比率口径说明（可自行核对）", S["CJKH2"]))
    story.append(tr)
    story.append(Spacer(1, 6))

    # —— 估值与蒙特卡洛 ——
    story.append(Paragraph("三、估值与蒙特卡洛情景", S["CJKH2"]))
    iv = result.get("industry_valuation") or val.get("industry_valuation") or {}
    if iv.get("models"):
        story.append(Paragraph("行业专用模型（独立参数情景）", S["CJKH2"]))
        for model in iv["models"]:
            text = (f"{model.get('model')}: {_fmt(model.get('value'))} {iv.get('currency', '')}/股"
                    if model.get("status") == "ok" else f"{model.get('model')}: {model.get('reason', '待补数据')}")
            story.append(Paragraph(_esc(text), S["CJKBody"]))
            for scenario in model.get("scenarios", []):
                story.append(Paragraph(_esc(f"{scenario['label']}: {_fmt(scenario.get('value'))} {iv.get('currency', '')}/股；概率 {scenario.get('probability') if scenario.get('probability') is not None else '未提供'}"), S["CJKSmall"]))
            for e in model.get("evidence", []):
                story.append(Paragraph(_esc(f"{e['key']} = {e.get('value')}；{e.get('kind')}；{e.get('source')}；{e.get('reason')}"), S["CJKSmall"]))
            story.append(Paragraph(_esc(model.get("distribution", {}).get("note", "")), S["CJKSmall"]))
        story.append(Paragraph(_esc(iv.get("scenario_note", "")), S["CJKSmall"]))
        story.append(Paragraph(_esc(iv.get("probability_basis", "")), S["CJKSmall"]))
        for warning in iv.get("warnings", []):
            story.append(Paragraph(_esc(warning), S["CJKSmall"]))
        provenance = iv.get("provenance") or {}
        if provenance.get("bank_model_note"):
            story.append(Paragraph(_esc(provenance["bank_model_note"]), S["CJKSmall"]))
    if sizing:
        story.append(Paragraph("凯利仓位推导（用户假设，未经校准）", S["CJKH2"]))
        sin = sizing["input"]
        for text in [sizing["formula"], sizing["constraint"],
                     f"共同持有期 {sin['horizon_months']:.0f} 个月；胜率 {sin['win_probability']*100:.2f}%；盈利 {sin['gain']*100:.2f}%；亏损 {sin['loss']*100:.2f}%（正数损失幅度）。",
                     f"凯利系数 {sin['kelly_fraction']}；单标的上限 {sin['position_cap']*100:.2f}%；组合损失预算 {sin['loss_budget']*100:.2f}%；约束后情景仓位 {sizing['position_pct']:.2f}%。",
                     "依据：" + sin["basis"], *sizing["warnings"]]:
            story.append(Paragraph(_esc(text), S["CJKSmall"]))
    sel = val.get("selection", {}) or {}
    story.append(Paragraph(f"模型选型：<b>{_esc(val.get('model','—'))}</b>　选型理由：{_rich('；'.join(sel.get('reasons', []) or []))}", S["CJKBody"]))
    if val.get("model") == "NONE":
        story.append(Paragraph("本次未启用原版通用 DCF/DDM；请查看上方路由原因与行业专用模型，缺失条件不能用默认数补齐。", S["CJKBody"]))
    else:
        sc = val.get("scenarios") or {}
        sc_rows = [["情景", "假设分布P90", "假设分布中位数(P50)", "假设分布P10", "假设分布P5"],
                   ["价值区间", _fmt(sc.get("optimistic_p90")), _fmt(sc.get("neutral_p50")),
                    _fmt(sc.get("pessimistic_p10")), _fmt(sc.get("fat_tail_p5"))]]
        t3 = Table(sc_rows, colWidths=[26 * mm, 36 * mm, 36 * mm, 36 * mm, 36 * mm])
        t3.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, -1), CJK, 9),
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BACKGROUND", (0, 1), (0, 1), BG),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t3)
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            f"当前价 {_fmt(sc.get('current_price'))} {cur}；中性安全边际 <b>{_fmt(sc.get('margin_of_safety_p50'),1)}%</b>；"
            f"价值高于现价概率 <b>{_fmt(sc.get('prob_value_above_price'),1)}%</b>；隐含上行空间 "
            f"{_fmt(sc.get('implied_upside_p50'),1)}%。", S["CJKBody"]))
        # 直方图
        d = _hist_drawing(val.get("histogram"), sc.get("current_price"), cur)
        if d:
            story.append(Spacer(1, 4))
            story.append(d)

    # —— IDOS 五步分析报告 ——
    structured = result.get('research_report') or {}
    if structured.get('markdown'):
        story.append(PageBreak())
        story += _md_to_flowables(structured['markdown'], S)
    if idos.get("report"):
        story.append(Paragraph("四、IDOS 五步分析报告", S["CJKH2"]))
        if idos.get("source"):
            story.append(Paragraph(f"生成方式：{_esc(idos.get('source'))}", S["CJKSmall"]))
        story += _md_to_flowables(idos["report"], S)

    # —— 预先失败推理 5 角 ——
    if pref.get("roles"):
        story.append(Paragraph("五、预先失败推理（5 角分饰）", S["CJKH2"]))
        if pref.get("source"):
            story.append(Paragraph(f"生成方式：{_esc(pref.get('source'))}", S["CJKSmall"]))
        for role in pref["roles"]:
            name = _esc(role.get("name", "—"))
            stance = _esc(role.get("stance", ""))
            arg = _rich(role.get("argument", ""))
            block = [
                Paragraph(f"<b>{name}</b>　<font color='#475569'>[{stance}]</font>", S["CJKBody"]),
                Paragraph(arg, S["CJKBody"]),
                Spacer(1, 4),
            ]
            story.append(KeepTogether(block))
        c = pref.get("consensus") or {}
        cons = (f"<b>终审裁决：</b>{_esc(c.get('verdict','—'))}<br/>"
                f"{_rich(c.get('summary',''))}<br/>"
                f"<b>预先失败推演：</b>{_rich(c.get('prefailure_if_failed',''))}")
        story.append(Paragraph(cons, S["CJKBody"]))

    # —— 外部证据记录（新闻 / 研报 / 一手观察） ——
    try:
        import data_hub
        _sum = data_hub.summary(str(data.get("code") or ""), days=180)
        if _sum and _sum.get("has_evidence"):
            story.append(Paragraph("六、外部证据记录（可点开核对）", S["CJKH2"]))
            dist = _sum.get("sentiment_dist") or {}
            tags = _sum.get("tag_dist") or {}
            story.append(Paragraph(
                f"近 {_sum.get('window_days', 180)} 天共记录 <b>{_sum.get('note_count', 0)}</b> 条；"
                f"情绪分布：{_esc('、'.join(f'{k}{v}' for k, v in dist.items()))}；"
                f"话题分布：{_esc('、'.join(f'{k}{v}' for k, v in tags.items()))}", S["CJKBody"]))
            ev_rows = [["日期", "来源", "标题", "情绪"]]
            for lk in (_sum.get("top_links") or [])[:12]:
                ev_rows.append([_esc(str(lk.get("date") or "")[:10]),
                                _esc(str(lk.get("source") or "")[:14]),
                                _esc(str(lk.get("title") or "")[:44]),
                                "—"])
            # 补情绪：从 notes 全量取
            try:
                _rec = data_hub.list_records(str(data.get("code") or ""), days=180, limit=12)
                for i, n in enumerate(_rec.get("notes") or []):
                    if i + 1 < len(ev_rows):
                        ev_rows[i + 1][3] = _esc(n.get("sentiment") or "中性")
            except Exception:
                pass
            te = Table(ev_rows, colWidths=[20 * mm, 30 * mm, 100 * mm, 22 * mm])
            te.setStyle(TableStyle([
                ("FONT", (0, 0), (-1, -1), CJK, 8),
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG]),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(te)
            for tr_ in (_sum.get("metric_trends") or [])[:5]:
                story.append(Paragraph(
                    f"• {_esc(tr_.get('metric'))}：{_fmt(tr_.get('from'))} → {_fmt(tr_.get('to'))}"
                    f"{_esc(tr_.get('unit') or '')}（{_esc(tr_.get('from_date'))} 至 {_esc(tr_.get('to_date'))}，"
                    f"{tr_.get('points')} 个观测点，变动 {_fmt(tr_.get('change_pct'), 1)}%）", S["CJKSmall"]))
    except Exception:
        pass

    # —— 免责声明 ——
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.5, color=LINE, spaceAfter=4))
    story.append(Paragraph(
        "⚠️ 免责声明：本报告由 IDOS 系统基于公开数据自动生成，仅供个人研究辅助之用，"
        "所有数值为模型推算结果，不构成任何投资建议或要约。投资有风险，决策须自主、自负盈亏。",
        S["CJKFoot"]))

    def _footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont(CJK, 7.5)
        canvas.setFillColor(SLATE)
        canvas.drawCentredString(A4[0] / 2, 8 * mm,
                                 f"IDOS 投资决策助手 · {_esc(data.get('name',''))}({_esc(data.get('code',''))}) · 第 {doc_.page} 页")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
