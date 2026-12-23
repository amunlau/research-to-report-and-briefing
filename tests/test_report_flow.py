"""Report breaks are explicit OOXML clues, never a claim about rendered pages."""
import json
import unittest
from zipfile import ZipFile

import test_runtime_helpers as helpers


class ReportFlow(helpers.Workspace):
    def scan(self, paragraphs, styles=''):
        path = self.root / 'report.docx'
        with ZipFile(path, 'w') as z:
            z.writestr('word/document.xml',
                       '<w:document xmlns:w="w"><w:body>' + paragraphs + '</w:body></w:document>')
            if styles:
                z.writestr('word/styles.xml', '<w:styles xmlns:w="w">' + styles + '</w:styles>')
        original = path.read_bytes()
        proc = self.cli('review_text.py', '--file', path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(path.read_bytes(), original)
        result = json.loads(proc.stdout)
        self.assertEqual(result['count'], 0)
        return result['pagination']

    def heading(self, sid='Heading2', props='', prefix=''):
        return ('<w:p><w:pPr><w:pStyle w:val="' + sid + '"/>' + props +
                '</w:pPr><w:r>' + prefix + '<w:t>机制</w:t></w:r></w:p>')

    def test_forced_subsections_distinct_from_chapters(self):
        forced = '<w:pageBreakBefore/>'
        result = self.scan(self.heading('Heading1', forced) +
                           (self.heading(props=forced) + '<w:p><w:r><w:t>解释</w:t></w:r></w:p>') * 24)
        self.assertEqual((result['subheadings'],result['forced_starts']), (24,24))
        self.assertEqual(result['examples'][0]['paragraph'], 2)
        self.assertEqual(result['examples'][0]['reasons'], ['pageBreakBefore'])

    def test_style_inheritance_and_override(self):
        styles = ('<w:style w:type="paragraph" w:styleId="B"><w:pPr><w:outlineLvl w:val="2"/>'
                  '<w:pageBreakBefore/></w:pPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="S"><w:basedOn w:val="B"/></w:style>')
        result = self.scan(self.heading('S')+self.heading('S','<w:pageBreakBefore w:val="off"/>'),styles)
        self.assertEqual((result['subheadings'],result['forced_starts']), (2,1))
        self.assertEqual(result['examples'][0]['paragraph'], 1)

    def test_explicit_breaks_not_render_markers(self):
        br = '<w:br w:type="page"/>'
        body = ('<w:p><w:r><w:t>正文</w:t>'+br+'</w:r></w:p><w:p/>'+self.heading()+
                '<w:p><w:r>'+br+'<w:t>下页正文</w:t></w:r></w:p>'+self.heading()+
                self.heading(prefix='<w:lastRenderedPageBreak/>')+self.heading(prefix=br))
        result = self.scan(body)
        self.assertEqual([row['paragraph'] for row in result['examples']], [3,7])

    def test_sections_and_table_scopes(self):
        def end(kind):
            return '<w:p><w:pPr><w:sectPr>'+kind+'</w:sectPr></w:pPr></w:p>'
        table = '<w:tbl><w:tr><w:tc>'+self.heading(props='<w:pageBreakBefore/>')+'</w:tc></w:tr></w:tbl>'
        result = self.scan(table + end('') + self.heading() +
                           end('<w:type w:val="continuous"/>') + self.heading() +
                           end('<w:type w:val="oddPage"/>') + self.heading())
        self.assertEqual(result['subheadings'],3)
        self.assertEqual([row['paragraph'] for row in result['examples']], [3,7])

    def test_keep_lines_on_body_excludes_titles_and_explicit_false(self):
        style = ('<w:style w:type="paragraph" w:styleId="Normal" w:default="1">'
                 '<w:pPr><w:keepLines/></w:pPr></w:style>')
        paragraphs = (self.heading(props='<w:keepLines/>') +
                      '<w:p><w:r><w:t>长段</w:t></w:r></w:p>'
                      '<w:p><w:pPr><w:keepLines w:val="0"/></w:pPr><w:r><w:t>短段</w:t></w:r></w:p>')
        result = self.scan(paragraphs,style)
        self.assertEqual(result['forced_starts'],0)
        self.assertEqual(result['non_heading_keep_lines'],dict(count=1, first_paragraph=2))

    def test_many_examples_have_a_separate_count(self):
        result = self.scan(self.heading(props='<w:pageBreakBefore/>') * 501)
        self.assertTrue(result['truncated'])
        self.assertEqual(result['forced_starts'],501)
        self.assertEqual(len(result['examples']),500)

    def test_kept_paragraph_chain_is_a_separate_signal(self):
        kept = '<w:p><w:pPr><w:keepNext/></w:pPr><w:r><w:t>分析</w:t></w:r></w:p>'
        result = self.scan(self.heading(props='<w:keepNext/><w:keepLines/>')+kept*4+self.heading())
        self.assertEqual(result['forced_starts'],0)
        self.assertEqual(result['longest_kept_body_run'],dict(paragraph=2, length=4))


if __name__ == '__main__':
    unittest.main()
