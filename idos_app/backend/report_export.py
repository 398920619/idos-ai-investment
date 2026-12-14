"""Export the selected persisted research snapshot, never a different analysis."""
import io
import re
import html as html_lib
import research_quality


def resolve(code, version):
    if not isinstance(code, str) or not isinstance(version, str) or not code or not version:
        raise ValueError('必须指定公司代码和报告版本')
    report = research_quality.get_version(code, version)
    if not report:
        raise LookupError('所选公司报告版本不存在，请重新选择已保存的版本')
    return report


def markdown(report, scope='full'):
    if scope not in ('main', 'full'):
        raise ValueError('请选择主报告或完整报告')
    from report_reader import frozen_view, frozen_markdown
    return frozen_markdown(frozen_view(report), include_appendix=scope=='full')


def _inline_html(text):
    """Escape input first; only our own formatting and HTTP links become HTML."""
    escaped = html_lib.escape(str(text), quote=True)
    escaped = re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)',
                     lambda m: '<a href="'+m[2]+'" rel="noopener noreferrer">'+m[1]+'</a>', escaped)
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escaped)


def _business_figures(report):
    """Only the explicitly selected supplement supplies frozen chart data."""
    from business_charts import png
    if panorama := report.get('industry_panorama'):
        from industry_panorama import figure, trend_specs
        caption='行业全景图 · '+panorama['scope']+' · 长期 '+panorama['long_stage']+' · 短期 '+panorama['short_cycle']
        try:
            yield caption,figure(panorama)
        except (OSError,ValueError):
            yield caption+' · 证据与范围见行业全景正文。',None
        for chart in trend_specs(panorama):
            caption = chart['title']+' · '+chart['currency']+'。'+chart['note']
            try:
                yield caption, png(chart)
            except (OSError, ValueError):
                yield caption,None
    business=report.get('business_research') or {}
    for chart in business.get('charts') or []:
        from business_charts import finite
        number=lambda v:format(v,',.2f').rstrip('0').rstrip('.') if finite(v) else '缺失/不可计算'
        if chart['kind']=='trend':
            values='各年行业规模、历史/预测性质、币种与来源见正文数值表。'
        elif chart['kind']=='cash':
            last=chart['rows'][-1]
            values='末行 '+str(last['month'])+'：现金余额 '+number(last.get('cash_balance'))+'；累计项目现金 '+number(last.get('cumulative_project_cash'))+'。'
        else:values='期间 '+str(chart.get('period') or '未记录')+'；现金经营利润 '+number(chart['bars'][-1]['value'])+'。'
        caption='公司 '+str((report.get('company') or {}).get('code') or '未记录')+'；'+chart['title']+' · '+chart['currency']+'；'+values+' 条件研究假设，非已核验数据；'+chart['note']+' 经营版本 '+str(business.get('id') or '')
        try:yield caption,png(chart)
        except (OSError,ValueError):yield caption+'；图表组件暂不可用，请以本报告的逐项数值表为准。',None


def html(report, scope='full'):
    from report_reader import frozen_view
    view = frozen_view(report)
    lines = markdown(report, scope).splitlines()
    body, i = [], 0
    while i < len(lines):
        line = lines[i].strip(); i += 1
        if not line:
            continue
        if line.startswith('|') and i < len(lines) and re.fullmatch(r'[\s|:\-]+', lines[i]):
            rows = [line]; i += 1
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip()); i += 1
            body.append('<div class="table-wrap"><table>')
            for n, row in enumerate(rows):
                tag = 'th' if n == 0 else 'td'
                body.append('<tr>'+''.join('<'+tag+'>'+_inline_html(cell.strip())+'</'+tag+'>' for cell in row.strip('|').split('|'))+'</tr>')
            body.append('</table></div>')
            continue
        match = re.match(r'^(#{1,6})\s+(.+)$', line)
        if match:
            level = len(match[1]); body.append('<h'+str(level)+'>'+_inline_html(match[2])+'</h'+str(level)+'>')
        elif line.startswith(('- ', '* ')):
            body.append('<p class="bullet">'+_inline_html(line[2:])+'</p>')
        elif line.startswith('> '):
            body.append('<blockquote>'+_inline_html(line[2:])+'</blockquote>')
        else:
            body.append('<p>'+_inline_html(line)+'</p>')
    import base64
    for caption,picture in _business_figures(report):
        body.append('<figure>'+('<img style="width:100%;height:auto" alt="'+html_lib.escape(caption,quote=True)+'" src="data:image/png;base64,'+base64.b64encode(picture).decode()+'">' if picture else '')+'<figcaption>'+_inline_html(caption)+'</figcaption></figure>')
    title = html_lib.escape(str(report.get('company', {}).get('name') or report.get('company', {}).get('code') or 'IDOS')+' 公司研究报告')
    style = 'body{margin:0;background:#f5f7fc;color:#20304b;font:15px/1.8 system-ui,"Microsoft YaHei",sans-serif}main{max-width:880px;margin:30px auto;padding:38px;background:white}h1{color:#000;font-size:28px}h2{margin-top:34px;font-size:21px}h3{font-size:17px}a{color:#466ccc}p{overflow-wrap:anywhere}blockquote{margin:12px 0;padding:12px 18px;background:#f4f6fc;border-left:3px solid #a3b5e7}.bullet{padding-left:16px}.bullet:before{content:"• ";margin-left:-14px}.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:8px;border:1px solid #dbe2f0;text-align:left;vertical-align:top}th{background:#f1f4fc}.identity{color:#687894;font-size:12px}@media print{body{background:white}main{margin:0;max-width:none;padding:0}h2,h3{break-after:avoid}table{font-size:10pt}tr{break-inside:avoid}a{color:inherit;text-decoration:none}}'
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+style+'</style></head><body><main>'+
            ''.join(body)+'<p class="identity">阅读视图 '+view['schema']+' · '+('主报告' if scope=='main' else '完整报告')+' · 内容摘要 '+view['view_hash']+'</p></main></body></html>').encode('utf-8')


def pdf(report, scope='full'):
    from pdf_report import _styles, _md_to_flowables, CJK
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm,
                            topMargin=16*mm, bottomMargin=16*mm, title='IDOS 研究快照')
    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont(CJK, 8)
        canvas.drawCentredString(A4[0]/2, 8*mm, f"IDOS · 第 {document.page} 页")
        canvas.restoreState()
    flow = _md_to_flowables(markdown(report, scope), _styles())
    for n, item in enumerate(flow):
        if isinstance(item, Paragraph) and item.style.name == 'CJKH2':
            item.keepWithNext = True
            lead = 3 if re.match(r'^[1-8] ', item.getPlainText()) else 1
            for following in flow[n+1:]:
                if isinstance(following, Spacer):
                    following.keepWithNext = True
                elif isinstance(following, Paragraph):
                    lead -= 1
                    if lead <= 0: break
                    following.keepWithNext = True
                else: break
    from reportlab.platypus import Image,KeepTogether
    for caption,picture in _business_figures(report):
        content=[Paragraph(html_lib.escape(caption),_styles()['CJKBody'])]
        if picture:content.insert(0,Image(io.BytesIO(picture),width=460,height=460*680/1500))
        flow.extend([Spacer(1,12),KeepTogether(content)])
    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def word(report, scope='full'):
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    document=Document()
    section=document.sections[0]
    from docx.shared import Mm
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    section.page_width=Mm(210);section.page_height=Mm(297)
    section.top_margin=section.bottom_margin=Inches(.75)
    section.left_margin=section.right_margin=Inches(.8)
    for name in ('Normal','Title','Heading 1','Heading 2','Heading 3','List Bullet'):
        style=document.styles[name];style.font.name='Microsoft YaHei'
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
        style.font.color.rgb=RGBColor.from_string('000000' if name=='Title' else '172B4D')
    normal=document.styles['Normal'];normal.font.size=Pt(11)
    normal.paragraph_format.space_after=Pt(6)
    normal.paragraph_format.line_spacing=1.2
    def clean(text):return re.sub(r'\*\*(.*?)\*\*',r'\1',text).replace('`','')
    def add_inline(paragraph, text):
        pattern=r'(\*\*[^*]+\*\*|\[[^\]]+\]\(https?://[^\s)]+\))'
        for part in re.split(pattern, text.replace('`','')):
            if not part:continue
            link=re.fullmatch(r'\[([^\]]+)\]\((https?://[^\s)]+)\)',part)
            if link:
                relationship=paragraph.part.relate_to(link[2],RT.HYPERLINK,is_external=True)
                element=OxmlElement('w:hyperlink');element.set(qn('r:id'),relationship)
                run=OxmlElement('w:r');properties=OxmlElement('w:rPr')
                color=OxmlElement('w:color');color.set(qn('w:val'),'4169D8');properties.append(color)
                fonts=OxmlElement('w:rFonts');fonts.set(qn('w:eastAsia'),'Microsoft YaHei');properties.append(fonts)
                run.append(properties);node=OxmlElement('w:t');node.text=link[1];run.append(node);element.append(run);paragraph._p.append(element)
            else:
                run=paragraph.add_run(part[2:-2] if part.startswith('**') and part.endswith('**') else part)
                run.bold=part.startswith('**') and part.endswith('**')
    lines=markdown(report, scope).splitlines();i=0;chapter_lead=0
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:continue
        if line.startswith('|'):
            rows=[]
            while True:
                cells=[clean(x.strip()) for x in line.strip('|').split('|')]
                if not all(re.fullmatch(r'[:\-\s]+',x) for x in cells):rows.append(cells)
                if i>=len(lines) or not lines[i].strip().startswith('|'):break
                line=lines[i].strip();i+=1
            if rows:
                table=document.add_table(rows=0,cols=max(map(len,rows)));table.style='Table Grid'
                for n,row in enumerate(rows):
                    cells=table.add_row().cells
                    for k,value in enumerate(row):
                        add_inline(cells[k].paragraphs[0],value)
                        for run in cells[k].paragraphs[0].runs:run.font.size=Pt(9)
                    if n==0:
                        repeat=OxmlElement('w:tblHeader');table.rows[0]._tr.get_or_add_trPr().append(repeat)
                        for cell in cells:
                            for run in cell.paragraphs[0].runs:run.bold=True
            continue
        heading=re.match(r'^(#{1,6})\s+(.+)',line)
        if heading:
            level=len(heading[1]);p=document.add_paragraph(clean(heading[2]),'Title' if level==1 else 'Heading '+str(min(level-1,3)))
            p.paragraph_format.keep_with_next=True
            chapter_lead=2 if level==2 and re.match(r'^[1-8] ',heading[2]) else 0
        elif line.startswith(('- ','* ')):add_inline(document.add_paragraph(style='List Bullet'),line[2:])
        else:
            p=document.add_paragraph();add_inline(p,line.lstrip('> '))
            if chapter_lead>0:p.paragraph_format.keep_with_next=True;chapter_lead-=1
    for caption,picture in _business_figures(report):
        if picture:
            p=document.add_paragraph();p.paragraph_format.keep_with_next=True
            image=p.add_run().add_picture(io.BytesIO(picture),width=Inches(6.4))
            image._inline.docPr.set('descr',caption)
        document.add_paragraph(caption)
    footer=section.footer.paragraphs[0];footer.text='IDOS 研究快照  '
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    from word_fonts import embed
    if not embed(document):document.add_paragraph('本次未能嵌入中文字体；打开文件需系统提供中文字体，正文及数值仍可编辑。')
    buf=io.BytesIO();document.save(buf);return buf.getvalue()
