"""Behaviour checks on synthetic local material. No Office dependency."""
import json
import unittest
from zipfile import ZipFile

import test_runtime_helpers as helpers


class Typography(helpers.Workspace):
    presentation = helpers.PptxInventoryBehavior.presentation

    def test_profiles_share_roles_but_leave_report_independent(self):
        assets = helpers.ROOT / 'assets'
        profiles = [json.loads((assets / f).read_text('utf8')) for f in
                    ('visual-profile.example.json', 'dense-technical.profile.example.json')]
        for p in profiles:
            t = p['typography']
            self.assertEqual([t[k]['size'] for k in ('display_title','title','key_message','module_heading',
                                                    'body','dense_detail')], [40,20,16,14,12,10])
            self.assertTrue(t['display_title']['bold'])
            self.assertFalse(t['body']['bold'])
            self.assertEqual(t['table_body']['size'], 12)
            self.assertEqual(p['palette']['body_text'], '000000')
        self.assertEqual(profiles[0]['typography'], profiles[1]['typography'])
        self.assertEqual(profiles[0]['palette'], profiles[1]['palette'])
        with ZipFile(assets / 'word-report-base.docx') as z:
            styles = z.read('word/styles.xml')
            for field in [b'autoSpaceDE', b'autoSpaceDN']:
                self.assertIn(b'<w:'+field+b' w:val="0"', styles)
                self.assertNotIn(b'<w:'+field+b' w:val="1"', styles)

    def read_review(self, path):
        before = path.read_bytes()
        cmd = ('review_pptx.py','--pptx') if path.suffix == '.pptx' else ('review_text.py','--file')
        proc = self.cli(*cmd, path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(before, path.read_bytes())
        return json.loads(proc.stdout)

    def test_text_chinese_latin_and_model_spacing_only(self):
        p = self.root / 'test.md'
        p.write_text('基于 GPU 运行。使用Gem5 与 CPU。\n'
                     '采用TokenSim V3和Microsoft PowerPoint，耗时10 ms，采用PCIe 5.0接口。\n'
                     '行内`设置 GPU`。\n```\n例 GPU\n```\n'
                     '访问 https://example.test/a 和 C:\\Data\\demo.docx 文件。\n'
                     '图\u3000GPU。\n第 3 页，耗时 10 ms。', encoding='utf8')
        findings = self.read_review(p)['findings']
        self.assertEqual([f['line'] for f in findings], [1,1,1,1,8])

    def test_word_split_runs_table_and_header_not_paragraph_breaks(self):
        path = self.root / 'a.docx'
        with ZipFile(path,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="w"><w:body><w:tbl><w:tr><w:tc>'
                       '<w:p><w:r><w:t>采用 </w:t></w:r><w:r><w:t>GPU</w:t></w:r></w:p>'
                       '</w:tc></w:tr></w:tbl><w:p><w:r><w:t> 工作</w:t></w:r></w:p></w:body></w:document>')
            z.writestr('word/header1.xml','<w:hdr xmlns:w="w"><w:p><w:r><w:t>CPU 的</w:t></w:r></w:p></w:hdr>')
        self.assertEqual({f['part'] for f in self.read_review(path)['findings']},
                         {'word/header1.xml','word/document.xml'})

    def test_invalid_docx_is_not_clean(self):
        p = self.root / 'bad.docx'
        with ZipFile(p,'w') as z:
            z.writestr('word/document.xml', '<!DOCTYPE x><x/>')
        proc = self.cli('review_text.py','--file',p)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn('Traceback',proc.stderr)

    def slide(self, paragraphs, extra=''):
        path = self.presentation()
        with ZipFile(path) as z:
            parts = {n:z.read(n).decode() for n in z.namelist()}
        key = 'ppt/slides/slide1.xml'
        slide = parts[key]
        a, b = slide.index('<p:txBody>'), slide.index('</p:txBody>')
        parts[key] = (slide[:a] + '<p:txBody>' + paragraphs + slide[b:]).replace(
            '</p:spTree>',extra+'</p:spTree>')
        key = 'ppt/notesSlides/notesSlide1.xml'
        parts[key] = parts[key].replace('测试备注','测试 GPU备注')
        with ZipFile(path,'w') as z:
            for k,v in parts.items():
                z.writestr(k,v)
        return self.read_review(path)

    def test_explicit_size_weight_note_and_missing_size(self):
        r = self.slide('<a:p><a:r><a:rPr sz="1000" b="1"/><a:t>'+'完整的解释内容'*12+
                       '使用 </a:t></a:r><a:r><a:rPr sz="1150"/><a:t>GPU</a:t></a:r></a:p>'
                       '<a:p><a:r><a:t>未指定</a:t></a:r></a:p>')
        self.assertEqual(r['typography']['unknown_size_chars'],3)
        codes = {f['code'] for f in r['findings']}
        self.assertTrue({'nonstandard_size','dense_text','body_bold','text_capacity'} <= codes)
        self.assertEqual({f['scope'] for f in r['findings'] if f['code']=='mixed_spacing'}, {'slide','notes'})

    def test_table_default_and_groups(self):
        r = self.slide('<a:p><a:r><a:rPr sz="4000"/><a:t>目录</a:t></a:r></a:p>',
            '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="9"/></p:nvGraphicFramePr>'
            '<a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p><a:pPr><a:defRPr sz="900"/>'
            '</a:pPr><a:r><a:t>比较 GPU</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl>'
            '</a:graphicData></a:graphic></p:graphicFrame>'
            '<p:grpSp><p:sp><p:nvSpPr><p:cNvPr id="10"/></p:nvSpPr><p:txBody>'
            '<a:p><a:r><a:rPr sz="1400"/><a:t>内容</a:t></a:r></a:p></p:txBody></p:sp></p:grpSp>')
        self.assertEqual(r['typography']['size_chars']['14'],2)
        self.assertIn('9',[f['shape_ids'][0] for f in r['findings'] if f['code']=='tiny_text'])
        self.assertNotIn('display_on_content',{f['code'] for f in r['findings']})

    def test_aligned_text_roles_and_spare_space(self):
        def label(n,x,sz):
            return (f'<p:sp><p:nvSpPr><p:cNvPr id="{n}"/></p:nvSpPr>'
                    f'<p:spPr><a:xfrm><a:off x="{x}" y="0"/><a:ext cx="1000000" cy="1000000"/>'
                    f'</a:xfrm></p:spPr><p:txBody><a:p><a:r><a:rPr sz="{sz}" b="1"/>'
                    f'<a:t>分区{n}</a:t></a:r></a:p></p:txBody></p:sp>')
        r = self.slide('<a:p><a:r><a:rPr sz="1400" b="1"/><a:t>分区一</a:t></a:r></a:p>',
                       label(3,1300000,1400)+label(4,2600000,1200))
        self.assertTrue({'peer_text_style','upper_cluster'} <= {f['code'] for f in r['findings']})

    def test_consistent_direct_roles_and_colors(self):
        def label(sz, color):
            return (f'<a:p><a:r><a:rPr sz="{sz}" b="1"><a:solidFill><a:srgbClr val="{color}"/>'
                    '</a:solidFill></a:rPr><a:t>请求下发</a:t></a:r></a:p>')
        r = self.slide(label(1200,'255589')+label(1400,'FF7700'))
        self.assertTrue({'label_style','warm_text'} <= {f['code'] for f in r['findings']})
        r = self.slide(label(1200,'255589')*2)
        self.assertNotIn('label_style',{f['code'] for f in r['findings']})


if __name__ == '__main__':
    unittest.main()
