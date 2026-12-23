"""Acceptance checks for advisory Chinese findings in actual command output."""
import json
from zipfile import ZipFile
import unittest

import test_runtime_helpers as helpers


class ChineseReview(helpers.Workspace):
    presentation = helpers.PptxInventoryBehavior.presentation

    def read(self, path):
        before = path.read_bytes()
        cmd = ('review_pptx.py', '--pptx') if path.suffix == '.pptx' else ('review_text.py', '--file')
        result = self.cli(*cmd, path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_bytes(), before)
        return json.loads(result.stdout)

    def text(self, value):
        path = self.root / 'demo.md'
        path.write_text(value, encoding='utf8')
        return self.read(path)

    def test_legacy_totals_and_one_based_positions(self):
        out = self.text('采用 GPU。\n共 3456 条数据。\n共3,456条数据。\n容量为1,048,576 B。')
        self.assertEqual(out['count'], 1)
        self.assertEqual(out['findings'][0]['code'], 'mixed_spacing')
        zh = out['chinese_review']
        self.assertEqual(zh['count'], 4)
        self.assertEqual([(f['line'], f['position'], f['code']) for f in zh['findings']],
                         [(2, 2, 'number_gap'), (2, 7, 'number_gap'),
                          (3, 2, 'number_grouping'), (4, 4, 'number_grouping')])

    def test_protected_and_normal(self):
        source = ('同步FIFO支持反压。项目移交完成。CPU执行指令。图16有3456条数据。耗时10 ms。\n'
                  '取值为1\u202f048\u202f576 B。采用PCIe 5.0接口。图中矩阵(1,234)及[1,234]。\n'
                  '门限为2.40 kW，波动为±0.02 kW。传输速率为10 GB/s。\n'
                  '示例`3,456条`与$y=(1,234)$，原文“共3,456条”。见https://example.org/3,456。\n'
                  '系统路径C:\\data\\3,456.dat。采用版本v1.2.3。\n'
                  '> 原文共3,456条。\n~~~log\n有3,456条。\n~~~\n'
                  '3,456 requests.\n1,234,567,89\n{"条数":"3,456"}\n')
        self.assertEqual(self.text(source)['chinese_review']['findings'], [])

    def test_repeated_words_comparisons_labels_and_punctuation(self):
        out = self.text('沿后占用\n本拍完成移交。\n至少≥8条。\n因此因此启动,此处完成。')
        codes = [f['code'] for f in out['chinese_review']['findings']]
        self.assertEqual(codes, ['compressed_label', 'unclear_transfer', 'double_comparison',
                                 'repeated_word', 'han_punctuation'])

    def test_no_join_across_lines_or_records(self):
        out = self.text('沿后\n占用\n共3,\n456条。\n上升沿后占用率为80%。\n第1章 说明\n1. 任务要求')
        self.assertEqual(out['chinese_review']['count'], 0)

    def test_word_runs_headers_and_deletions(self):
        path = self.root / 'sample.docx'
        with ZipFile(path, 'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="w"><w:body><w:tbl><w:tr><w:tc>'
                       '<w:p><w:r><w:t>共3,</w:t></w:r><w:r><w:t>456条</w:t></w:r></w:p>'
                       '<w:p><w:del><w:r><w:t>共3,456条</w:t></w:r></w:del></w:p>'
                       '<w:p><w:r><w:t>共3,</w:t><w:br/><w:t>456条</w:t></w:r></w:p>'
                       '</w:tc></w:tr></w:tbl></w:body></w:document>')
            z.writestr('word/header1.xml', '<w:hdr xmlns:w="w"><w:p><w:r><w:t>第 3章</w:t></w:r></w:p></w:hdr>')
        hints = self.read(path)['chinese_review']['findings']
        self.assertEqual([(h['part'], h['paragraph'], h['position']) for h in hints],
                         [('word/document.xml', 1, 2), ('word/header1.xml', 1, 2)])

    def test_pptx_notes_table_and_split_runs(self):
        path = self.presentation()
        with ZipFile(path) as z:
            parts = {n: z.read(n).decode() for n in z.namelist()}
        slide = 'ppt/slides/slide1.xml'
        parts[slide] = parts[slide].replace('第一行','共3,</a:t></a:r><a:r><a:t>456条').replace(
            '</p:spTree>', '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="9"/></p:nvGraphicFramePr>'
            '<a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>3,456</a:t>'
            '</a:r></a:p></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame></p:spTree>')
        notes = 'ppt/notesSlides/notesSlide1.xml'
        parts[notes] = parts[notes].replace('测试备注', '测试备注，沿后占用为2')
        with ZipFile(path, 'w') as z:
            for name, data in parts.items():
                z.writestr(name, data)
        hints = self.read(path)['chinese_review']['findings']
        self.assertEqual(len(hints), 3)
        self.assertEqual({(h['scope'], h['page'], h.get('row')) for h in hints},
                         {('notes',1,None), ('slide',1,None), ('slide',1,1)})
        self.assertEqual(next(h['column'] for h in hints if 'row' in h), 1)

    def test_report_spacing_across_runs_and_numbering(self):
        path = self.root / 'sample.docx'
        with ZipFile(path, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="w"><w:body>'
                       '<w:p><w:r><w:t>第1章</w:t></w:r><w:r><w:t>□同步队列</w:t></w:r></w:p>'
                       '<w:p><w:r><w:t>1.1</w:t><w:tab/><w:t>读出条件</w:t></w:r></w:p>'
                       '<w:p><w:r><w:t>内存\u3000扩展</w:t></w:r></w:p>'
                       '</w:body></w:document>')
            z.writestr('word/numbering.xml','<w:numbering xmlns:w="w"><w:abstractNum w:abstractNumId="7">'
                       '<w:lvl w:ilvl="0"><w:lvlText w:val="第%1章&#x3000;"/></w:lvl>'
                       '<w:lvl w:ilvl="1"><w:suff w:val="space"/><w:lvlText w:val="%1.%2"/></w:lvl>'
                       '<w:lvl w:ilvl="2"><w:lvlText w:val="%1.%2.%3&#xA0;"/></w:lvl>'
                       '<w:lvl w:ilvl="3"><w:lvlText w:val="□"/></w:lvl>'
                       '</w:abstractNum></w:numbering>')
        result = self.read(path)
        report = result['report_spacing']
        self.assertEqual(report['count'], 4)
        self.assertEqual([(x.get('paragraph'), x.get('level'), x['character']) for x in report['findings']],
                         [(1, None, 'U+25A1'), (3, None, 'U+3000'),
                          (None, 1, 'U+3000'), (None, 3, 'U+00A0')])
        self.assertEqual(result['count'], 0)

    def test_report_spacing_keeps_tab_literals_and_real_symbols(self):
        out = self.text('第1章 同步队列\n1.1\t二级标题\n□ 已复核\n耗时10\u00a0ms。图1 图注\n'
                        '1\u202f048\u202f576 B。\n## 1.2\u2002数据\n图2.1\u3000结果\n例子'+'`第2章\u3000示例`\n'
                        '正文出现替代符\ufffd。\n图3□接口\n第3章\u200b标题\n标题□说明\n'
                        '10\u00a0ms\n图形符号“□”。\n- □ 通过\n上升沿□到来后')
        self.assertEqual([(x['line'],x['character']) for x in out['report_spacing']['findings']],
                         [(6,'U+2002'),(7,'U+3000'),(9,'U+FFFD'),(10,'U+25A1'),(11,'U+200B'),
                          (12,'U+25A1'),(16,'U+25A1')])

    def test_word_headings_captions_and_indirect_statements(self):
        path = self.root / 'headings.docx'
        with ZipFile(path, 'w') as z:
            z.writestr('word/styles.xml', '<w:styles xmlns:w="w">'
                       '<w:style w:type="paragraph" w:styleId="Local"><w:basedOn w:val="Heading3"/></w:style>'
                       '</w:styles>')
            rows = [('Title','系统如何工作'),('Heading1','如何验证接口？'),('Local','链路是否可靠'),
                    ('Heading9','一次握手能说明什么'),('Caption','图1 队列里还剩多少条数据'),
                    ('Normal','输入数据到达。接下来会发生什么？'),('Heading2','读出条件与数据有效期'),
                    ('Normal','能否成功取决于接收端是否就绪。'),
                    ('Normal','本节分析缓存容量如何影响性能。'),
                    ('Normal','测量目的是判断吞吐量能否达到目标。')]
            xml = ''.join(f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t>{label}</w:t></w:r></w:p>'
                          for style, label in rows)
            z.writestr('word/document.xml', '<w:document xmlns:w="w"><w:body>'+xml+
                       '<w:p><w:pPr><w:outlineLvl w:val="3"/></w:pPr><w:r><w:t>能</w:t></w:r>'
                       '<w:r><w:t>否提高吞吐量</w:t></w:r></w:p></w:body></w:document>')
        out = self.read(path)['chinese_review']
        self.assertEqual([(h['paragraph'], h['code'], h.get('heading_level')) for h in out['findings']],
                         [(1,'question_title',None),(2,'question_title',1),(3,'question_title',3),
                          (4,'question_title',9),(5,'question_title',None),(6,'question_text',None),
                          (11,'question_title',4)])

    def test_formal_text_rehearsal_and_protected_material(self):
        out = self.text('# 第1章 为什么需要缓存\n### 2.3 实际带宽是多少\n'
                        '直接读出有效吗？部分结果尚未复核。\n'
                        '这项研究检验系统是否满足要求。\n原文“延迟降低了吗？”\n'
                        '> 为什么需要缓存？\n请求地址https://example.org/x?q=1\n'
                        '说明`a ? b : c`的含义。\n'
                        '## 吞吐量的变化及原因\n'
                        '本例给出了两个条件，能否达标尚待实测。\n'
                        '## 判断接收端是否就绪的依据\n'
                        '## 2.4 如何评估吞吐量\n'
                        '## 系统如何降低能耗\n')
        self.assertEqual([(h['line'], h['code']) for h in out['chinese_review']['findings']],
                         [(1,'question_title'),(2,'question_title'),(3,'question_text'),
                          (12,'question_title'),(13,'question_title')])
        script = self.root / 'speech.md'
        script.write_text('为什么队列里还有三条数据？因此因此需要看握手。', encoding='utf8')
        res = self.cli('review_text.py','--file',script,'--role','speech')
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual([h['code'] for h in json.loads(res.stdout)['chinese_review']['findings']],
                         ['repeated_word'])

    def test_slide_table_and_second_paragraph_questions(self):
        path = self.presentation()
        with ZipFile(path) as z:
            parts = {n: z.read(n).decode() for n in z.namelist()}
        key = 'ppt/slides/slide1.xml'
        parts[key] = parts[key].replace('</p:txBody>', '<a:p><a:r><a:t>队列还剩几条数据？</a:t>'
            '</a:r></a:p></p:txBody>').replace('</p:spTree>',
            '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="9"/></p:nvGraphicFramePr>'
            '<a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p>'
            '<a:r><a:t>何时完成</a:t></a:r><a:r><a:t>传输</a:t></a:r>'
            '</a:p></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame></p:spTree>')
        with ZipFile(path, 'w') as z:
            for name, data in parts.items():
                z.writestr(name, data)
        hits = [h for h in self.read(path)['findings'] if h['code'].startswith('question_')]
        self.assertEqual([(h['code'],h['paragraph'],h.get('column')) for h in hits],
                         [('question_text',2,None),('question_title',1,1)])

    def test_slide_titles_modules_visible_body_and_notes(self):
        path = self.presentation()
        with ZipFile(path) as z:
            parts = {n: z.read(n).decode() for n in z.namelist()}
        slide = 'ppt/slides/slide1.xml'
        notes = 'ppt/notesSlides/notesSlide1.xml'
        parts[notes] = parts[notes].replace('测试备注','为什么条数没变？')
        shapes = []
        for sid, label, kind, y in [
                (3,'为什么条数不变','title',0), (4,'内存扩展仿真方案','title',0),
                (5,'输出端是怎样握手的？','ctrTitle',0), (6,'如何判断握手成功','',0),
                (7,'为什么条数不变？','',2300000), (8,'仿真能力与设计目标','',0),
                (9,'到期检查决定请求怎样返回','',0), (10,'是否需要重试','body',0),
                (11,'内存扩展能否降低时延','',0), (12,'第一步是什么？','subTitle',0),
                (13,'一次握手能说明什么','',2600000), (14,'本例说明如何采样','',2600000)]:
            ph = f'<p:ph type="{kind}"/>' if kind else ''
            props = '' if kind in ('title','ctrTitle') else '<a:rPr sz="2000" b="1"/>'
            if sid >= 13:
                props = '<a:rPr sz="1400" b="1"/>'
            shapes.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}"/><p:nvPr>{ph}</p:nvPr></p:nvSpPr>'
                          f'<p:spPr><a:xfrm><a:off x="0" y="{y}"/><a:ext cx="5900000" cy="800000"/>'
                          f'</a:xfrm></p:spPr><p:txBody><a:p><a:r>{props}<a:t>{label}</a:t></a:r>'
                          '</a:p></p:txBody></p:sp>')
        parts[slide] = parts[slide].replace('</p:spTree>', ''.join(shapes)+'</p:spTree>')
        with ZipFile(path, 'w') as z:
            for name, data in parts.items():
                z.writestr(name, data)
        found = self.read(path)['findings']
        self.assertEqual([h['shape_ids'][0] for h in found if h['code']=='question_title'],
                         ['3','5','6','7','11','12','13'])
        self.assertEqual([(h['scope'],h['shape_ids'][0]) for h in found if h['code']=='question_text'],
                         [('slide','10')])

    def test_caption_gap_is_not_a_numeric_separator(self):
        out = self.text('表1  两次读写前后的队列内容\n图2.1  接口时序\n表2-3 数据\n'
                        '图 4  接口\n共3 条记录。\n用时10 ms。\n采样率20 MHz。')
        self.assertEqual([(f['line'], f['position']) for f in out['chinese_review']['findings']],
                         [(4, 2), (5, 3)])

    def test_review_hints_do_not_assert_semantic_correctness(self):
        # Lexically clean, but a human still needs to check whether the reasoning follows.
        out = self.text('模块耗时9 ms，因此整机满足10 ms时限。')
        self.assertEqual(out['chinese_review']['count'], 0)
        self.assertIn('零命中', ''.join(out['chinese_review']['limits']))

    def test_line_initial_counts_and_list_numbers(self):
        out = self.text('3456 条记录。\n1 通信接口\n2.3 寄存器\n3 台设备\n2.1 节点配置\n端口数≥8。\n4 条件分析\n5 组件设计')
        self.assertEqual([(f['line'], f['position']) for f in out['chinese_review']['findings']],
                         [(1, 5), (4, 2)])

    def test_candidate_language_outside_fifo(self):
        out = self.text('温度降低了2倍。\n通过优化降低了处理时间和部署成本。\n'
                        '时延降至原来的三分之一。吞吐量增加了两倍。\n'
                        '对设备的读取进行监测。\n拍后余量\n正常控制权移交。')
        self.assertEqual([(h['line'], h['code']) for h in out['chinese_review']['findings']],
                         [(1, 'decrease_factor'), (2, 'verb_pair'), (4, 'noun_chain'),
                          (5, 'compressed_label')])

    def test_truncated_candidates_are_reported(self):
        out = self.text('共3,456条。\n' * 503)
        self.assertEqual(out['count'], 0)
        self.assertEqual(out['chinese_review']['count'], 503)
        self.assertEqual(len(out['chinese_review']['findings']), 500)
        self.assertTrue(out['chinese_review']['truncated'])

    def test_heading_gaps_and_literal_boundaries(self):
        out = self.text('第1章 GPU计算\n### 第2节 FPGA验证\n**2.1 握手条件**\n'
                        '引用“采用 GPU 和3,456个单元”。\n> 中文 GPU 原文\n'
                        '公式$x = 2,345$与代码`第1章\u3000示例`。\n'
                        '见https://example.org/a?x=1，采用 GPU。\n接口 GPU。\n')
        self.assertEqual([h['line'] for h in out['findings']], [7, 8])
        self.assertEqual(out['chinese_review']['count'], 0)
        self.assertEqual(out['report_spacing']['count'], 0)

    def test_question_cues_are_not_substrings_or_uncertainty(self):
        out = self.text('任何时候都能读取。没有任何时延记录。\n只有几条记录。其余几个模块已就绪。\n'
                        '### 几种常见的接口类型\n队列是否已满由计数器决定。\n平台能否交付仍待核实。\n'
                        '检测是否丢包。\n系统是否有效尚未验证。\n## 吞吐量分析为何必要\n'
                        '### 队列中还剩几条数据\n有多少输入端口？\n本节介绍如何判断队列已满。')
        self.assertEqual([h['line'] for h in out['chinese_review']['findings']], [8, 9, 10])

    def test_order_units_and_currency(self):
        out = self.text('记录3,456条数据，平均时延降低了2倍。系统如何改进？\n'
                        '12,345.6 ms\n10,000 GB/s\n应付$3,456，另付$4,000。\n'
                        '取值为$x=1,234$。\n3,456 requests.\n')
        hits = out['chinese_review']['findings']
        self.assertEqual([h['line'] for h in hits], [1,1,1,2,3,4,4])
        self.assertEqual([h['position'] for h in hits[:3]], sorted(h['position'] for h in hits[:3]))
        self.assertEqual(hits[2]['code'], 'question_text')
        self.assertEqual(self.text('12,345.6 ms\n')['chinese_review']['count'], 0)

    def test_real_word_tab_stop_does_not_shift_character_offsets(self):
        path = self.root / 'toc.docx'
        with ZipFile(path, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="w"><w:body>'
                       '<w:p><w:pPr><w:tabs><w:tab w:val="right"/></w:tabs></w:pPr>'
                       '<w:r><w:t>第1章□标题</w:t><w:tab/><w:t>共3,456条</w:t></w:r></w:p>'
                       '</w:body></w:document>')
        out = self.read(path)
        self.assertEqual(out['report_spacing']['findings'][0]['position'],4)
        self.assertEqual(out['chinese_review']['findings'][0]['position'],9)

    def test_english_only_and_adjacent_chinese(self):
        self.assertEqual(self.text('Count: 3,456 items.\n3,456\n')['chinese_review']['count'], 0)
        self.assertEqual(self.text('3,456\n数据条数\n')['chinese_review']['count'], 1)


if __name__ == '__main__':
    unittest.main()
