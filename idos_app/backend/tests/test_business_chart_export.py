import copy
import io
import unittest
from unittest.mock import patch

import business_research as br
import business_charts as charts
import report_export
from test_business_detail import payload, withcash, cashrow

def selected(model):
    return {'company':{'code':'UE_TEST','name':'隔离假设测试'},'version':'isolated-report',
            'snapshot':{},'sections':[], 'valuation':{'models':[]},
            'business_research':{'id':'a'*32,'created_at':'2026-01-01','version':'supplement',
             'markdown':br.render_markdown(model),'summary_markdown':br.render_summary(model),'charts':charts.specs(model)}}

class BusinessChartExportTests(unittest.TestCase):
    def model(self):
        p=withcash([cashrow(),cashrow('2026-02',growth_capex=1000,financing_cash_flow=1500)])
        p['stages']['current']['variable_cost_per_unit']=3
        p['stages']['current']['fixed_cost']=400
        p['operating_detail']['stages']['current']['costs'][0]['amount']=1
        p['operating_detail']['stages']['current']['costs'][2]['amount']=400
        return br.build(p)

    def test_frozen_chart_build_never_changes_input_or_recalculates(self):
        m=self.model();before=copy.deepcopy(m)
        with patch.object(br,'build',side_effect=AssertionError('不得重算')):
            figures=charts.specs(m)
        self.assertEqual(m,before);self.assertEqual(figures[0]['bars'][-1]['value'],300)
        self.assertEqual(figures[-1]['rows'][1]['cash_balance'],m['operating_detail']['cash_path']['rows'][1]['cash_balance'])
        self.assertLess(figures[-1]['rows'][1]['cumulative_project_cash'],0)

    def test_incomplete_or_unreconciled_costs_do_not_gain_a_waterfall(self):
        m=self.model();m['operating_detail']['stages']['current']['reconciliation'][0]['difference']=1
        self.assertFalse(any(f['kind']=='waterfall' for f in charts.specs(m)))
        self.assertEqual(charts.specs(br.build({k:v for k,v in payload().items() if k!='operating_detail'})),[])

    def test_cash_gaps_remain_gaps_in_export_and_negative_profit_is_retained(self):
        p=withcash([cashrow(),cashrow('2026-02',tax_cash=None),cashrow('2026-03')])
        c=charts.specs(br.build(p))[-1]
        self.assertIsNone(c['rows'][1]['cash_balance']);self.assertIsNone(c['rows'][2]['cash_balance'])
        p=withcash([cashrow()]);p['stages']['current']['variable_cost_per_unit']=3;p['stages']['current']['fixed_cost']=800
        p['operating_detail']['stages']['current']['costs'][0]['amount']=1
        p['operating_detail']['stages']['current']['costs'][2]['amount']=800
        m=br.build(p)
        self.assertEqual(charts.specs(m)[0]['bars'][-1]['value'],-100)

    def test_html_and_word_contain_the_same_selected_frozen_figures(self):
        from docx import Document
        r=selected(self.model());n=len(r['business_research']['charts']);html=report_export.html(r).decode()
        self.assertEqual(html.count('data:image/png;base64,'),n);self.assertIn('a'*32,html)
        doc=Document(io.BytesIO(report_export.word(r)));self.assertEqual(len(doc.inline_shapes),n)
        self.assertIn('a'*32,doc.inline_shapes[0]._inline.docPr.get('descr'))

    def test_pdf_has_embedded_chinese_font_and_frozen_chart_images(self):
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(report_export.pdf(selected(self.model()))))
        fonts=[v.get_object() for p in reader.pages for v in p['/Resources']['/Font'].values()]
        self.assertTrue(any(f.get('/FontDescriptor') and '/FontFile2' in f['/FontDescriptor'].get_object() for f in fonts))
        self.assertTrue(any(len(p.images)>0 for p in reader.pages))
        text=''.join(p.extract_text() for p in reader.pages);self.assertIn('累计项目现金',text);self.assertIn('a'*32,text)

    def test_font_failure_is_explicit_and_does_not_drop_numeric_report(self):
        r=selected(self.model())
        with patch.object(charts,'png',side_effect=OSError('隔离字体故障')):
            text=report_export.html(r).decode()
        self.assertIn('图表组件暂不可用',text);self.assertIn('300',text)

    def test_report_without_explicit_supplement_does_not_include_ue_figures(self):
        r=selected(self.model());r.pop('business_research');self.assertNotIn('data:image/png',report_export.html(r).decode())

    def test_word_embeds_a_font_subset_and_keeps_editable_chinese_text(self):
        import zipfile,uuid
        from lxml import etree
        raw=report_export.word(selected(self.model()))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            table=etree.fromstring(z.read('word/fontTable.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            regular=table.find('.//w:font[@w:name="IDOS Research Sans SC"]/w:embedRegular',ns)
            self.assertIsNotNone(regular);key=uuid.UUID(regular.get('{'+ns['w']+'}fontKey')).bytes[::-1]
            data=bytearray(z.read('word/fonts/idos-regular.odttf'))
            for i in range(32):data[i]^=key[i%16]
            from fontTools.ttLib import TTFont
            font=TTFont(io.BytesIO(data));self.assertIn(ord('经'),font.getBestCmap());font.close()
            self.assertIn('累计项目现金',z.read('word/document.xml').decode())

if __name__=='__main__':unittest.main()
