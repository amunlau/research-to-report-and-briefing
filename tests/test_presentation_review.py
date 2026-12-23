"""Isolated, synthetic deck and OOXML regressions. No renderer is implied."""
import copy
import hashlib
import json
import unittest
import zipfile

import test_runtime_helpers as helpers


class Route(helpers.Workspace):
    ledger = helpers.ContentAuditBehavior.ledger
    deck = helpers.ContentAuditBehavior.deck

    def setUp(self):
        super().setUp()
        self.write_json('content.json', self.ledger())
        self.plan = self.deck()
        page = self.plan['pages'][0]
        page['blocks'].append(dict(page['blocks'][0], id='B2'))
        page['reading_path'].append('B2')
        self.plan['pages'].extend(dict(copy.deepcopy(page), id=p) for p in ['P2', 'P3'])
        self.need = {'need': '谁写入计数', 'used_at': 'B2',
                     'established_at': {'page_id': 'P1', 'block_id': 'B1'}}
        self.route = {'route_page_ids': ['P1', 'P3'],
                      'pages': {'P1': {'prerequisites': []}, 'P3': {'prerequisites': [self.need]}}}
        self.plan['extensions'] = {'narrative_records': self.route}

    def check(self, expected=None, enabled=True):
        self.write_json('deck.json', self.plan)
        p = self.cli('audit_content.py', '--root', self.root, '--ledger', 'content.json',
                     '--deck', 'deck.json', '--stage', 'final', *(['--check-route'] if enabled else []))
        self.assertEqual(p.returncode, int(bool(expected)), p.stdout + p.stderr)
        result = json.loads(p.stdout)
        if expected:
            self.assertIn(expected, {i['code'] for i in result['errors']})
        return result

    def test_only_explicit_routes_are_checked(self):
        self.need['established_at']['page_id'] = 'P2'
        self.assertNotIn('route_check', self.check(enabled=False))
        self.check('route_skipped_source')

    def test_route_rejects_empty_reading_order_even_without_dependencies(self):
        self.plan['pages'][0]['reading_path'] = []
        self.route['pages']['P3']['prerequisites'] = []
        self.assertTrue(self.check(enabled=False)['warnings'])
        self.check('route_empty_path')
        self.route['route_page_ids'] = ['P3']
        self.check()

    def test_prior_page_same_page_and_audience_basis(self):
        self.assertEqual(self.check()['route_check']['references'], 1)
        self.need['established_at']['page_id'] = 'P3'
        self.check()
        self.need['established_at'] = {'basis': '已确认理解基本计数'}
        self.check()

    def test_future_and_later_block(self):
        self.need['established_at'] = {'page_id': 'P3', 'block_id': 'B2'}
        self.check('route_not_prior')
        self.route['pages']['P1']['prerequisites'].append(self.need)
        self.route['pages']['P3']['prerequisites'].clear()
        self.check('route_not_prior')

    def test_bad_order_missing_record_and_block(self):
        for route in (['P3', 'P1'], ['P1', 'P1'], ['P0'], [], [{}]):
            self.route['route_page_ids'] = route
            self.check('route_order')
        self.route['route_page_ids'] = ['P1', 'P3']
        self.need['used_at'] = 'B0'
        self.check('route_block')
        del self.route['pages']['P3']
        self.check('route_record')
        self.plan['extensions'].clear()
        self.check('route_record')


class Visual(helpers.Workspace):
    presentation = helpers.PptxInventoryBehavior.presentation

    def fixture(self, extra='', pages=1, transform=None):
        path = self.presentation()
        with zipfile.ZipFile(path) as z:
            parts = {n: z.read(n).decode() for n in z.namelist()}
        key = 'ppt/slides/slide1.xml'
        shape = parts[key].split('<p:sp>')[1].split('</p:sp>')[0].replace('id="2"', 'id="3"')
        strip = ('<p:sp><p:nvSpPr><p:cNvPr id="4" name="edge"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                 '<p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="40000" cy="5143500"/></a:xfrm>'
                 '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                 '<a:solidFill><a:srgbClr val="FF8800"/></a:solidFill></p:spPr></p:sp>')
        parts[key] = parts[key].replace('</p:spTree>', '<p:sp>' + shape + '</p:sp>' + strip + extra + '</p:spTree>')
        for j in range(2, pages + 1):
            parts[f'ppt/slides/slide{j}.xml'] = parts[key]
            k = 'ppt/presentation.xml'
            parts[k] = parts[k].replace('</p:sldIdLst>', f'<p:sldId id="{255+j}" r:id="s{j}"/></p:sldIdLst>')
            k = 'ppt/_rels/presentation.xml.rels'
            one = parts[k].split('>')[1] + '>'
            parts[k] = parts[k].replace('</Relationships>', one.replace('s1"', f's{j}"').replace('slide1.xml', f'slide{j}.xml') + '</Relationships>')
        if transform:
            transform(parts)
        with zipfile.ZipFile(path, 'w') as z:
            for k, value in parts.items():
                z.writestr(k, value)
        return path

    def scan(self, path, *args, fail=False):
        p = self.cli('review_pptx.py', '--pptx', path, *args)
        self.assertEqual(p.returncode, 2 if fail else 0, p.stdout + p.stderr)
        if fail:
            self.assertNotIn('Traceback', p.stderr)
            return
        return json.loads(p.stdout)

    def test_flags_local_and_repeated_signals_without_writing(self):
        path = self.fixture(pages=3)
        before = path.read_bytes()
        results = self.scan(path, '--expect-notes')
        codes = {f['code'] for f in results['findings']}
        self.assertTrue({'text_box_intersection', 'edge_strip', 'warm_fill', 'repeated_strips',
                         'missing_notes'} <= codes, results)
        self.assertNotIn('missing_notes', [f['code'] for f in self.scan(path)['findings']])
        self.assertEqual(before, path.read_bytes())

    def plan(self, path, action='remove_strip', **values):
        return self.write_json('changes.json', {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                               'changes': [dict(page=1, shape_id='4', action=action, **values)]})

    def test_page_selection_after_truncated_hints_is_read_only(self):
        def transform(parts):
            first = 'ppt/slides/slide1.xml'
            parts[first] = parts[first].replace('第一行', '测试 GPU。' * 510)
            key = 'ppt/slides/slide3.xml'
            parts[key] = parts[key].replace('第一行','后页 GPU')
        path = self.fixture(pages=3, transform=transform)
        self.assertTrue(self.scan(path)['typography']['truncated'])
        focused = self.scan(path, '--pages', '2-3')
        self.assertEqual([p['page'] for p in focused['visible_pages']], [2,3])
        self.assertFalse(focused['typography']['truncated'])
        self.assertEqual({f['page'] for f in focused['findings'] if f['code']=='mixed_spacing'}, {3})
        for bad in ('0','-1','2-1','1,4','3,','1-1000000000'):
            self.scan(path, '--pages', bad, fail=True)
        self.scan(path, '--pages', '1', '--apply', self.plan(path), '--out', self.root/'new.pptx', fail=True)

    def test_precise_repair_keeps_notes_text_and_other_parts(self):
        path = self.fixture()
        old = path.read_bytes()
        for action, values in [('remove_strip', {}), ('recolor', {'rgb': '265485'})]:
            out = self.root / (action + '.pptx')
            plan = self.plan(path, action, **values)
            self.scan(path, '--apply', plan, '--out', out)
            with zipfile.ZipFile(path) as a, zipfile.ZipFile(out) as b:
                self.assertEqual(a.namelist(), b.namelist())
                for n in a.namelist():
                    if n != 'ppt/slides/slide1.xml':
                        self.assertEqual(a.read(n), b.read(n))
                    elif values:
                        self.assertEqual(a.read(n).replace(b'FF8800', b'265485'), b.read(n))
                    else:
                        self.assertNotIn(b'id="4"', b.read(n))
                        self.assertEqual(a.read(n).count(b'<a:t>'), b.read(n).count(b'<a:t>'))
            self.scan(path, '--apply', plan, '--out', out, fail=True)
        self.assertEqual(path.read_bytes(), old)

    def test_reject_stale_ambiguous_or_protected_target(self):
        out = self.root / 'new.pptx'
        for extra in ('<p:cxnSp><p:stCxn id="4"/></p:cxnSp>',
                      '<p:sp><p:nvSpPr><p:cNvPr id="4"/></p:nvSpPr></p:sp>'):
            path = self.fixture(extra)
            self.scan(path, '--apply', self.plan(path), '--out', out, fail=True)
        path = self.fixture()
        plan = self.plan(path)
        content = json.loads(plan.read_text(encoding='utf-8'))
        content['sha256'] = '0' * 64
        plan.write_text(json.dumps(content), encoding='utf-8')
        self.scan(path, '--apply', plan, '--out', out, fail=True)
        self.assertFalse(out.exists())

    def test_repetition_preserves_file_order_skipping_hidden_pages(self):
        def transform(parts):
            first = 'ppt/slides/slide1.xml'
            parts[first] = parts[first].replace('<p:sld ', '<p:sld show="0" ')
            for n in (2, 3, 4):
                parts[f'ppt/slides/_rels/slide{n}.xml.rels'] = parts[
                    'ppt/slides/_rels/slide1.xml.rels'].replace('Slide1.xml', f'Slide{n}.xml')
                parts[f'ppt/notesSlides/notesSlide{n}.xml'] = parts[
                    'ppt/notesSlides/notesSlide1.xml'].replace('测试备注', '测试备注' * 6)

        pic = '<p:pic><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="42" cy="56"/></a:xfrm></p:spPr></p:pic>'
        path = self.fixture(pic, pages=4, transform=transform)
        result = self.scan(path, '--expect-notes')
        self.assertEqual([r['page'] for r in result['visible_pages']], [2, 3, 4])
        codes = {r['code']: r.get('pages') for r in result['findings']}
        self.assertNotIn('missing_notes', codes)
        for key in ('repeated_notes', 'repeated_strips', 'repeated_layout'):
            self.assertEqual(codes[key], [2, 3, 4])
        self.scan(path, '--apply', self.plan(path), '--out', self.root / 'new.pptx', fail=True)

    def test_refuse_locked_and_ambiguous_shape_targets(self):
        for idx, (old, new) in enumerate([
            ('<p:cNvSpPr/>', '<p:cNvSpPr><a:spLocks noSelect="1"/></p:cNvSpPr>'),
            ('id="3"', 'id="04"'),
            ('</p:spTree>', '<p:cxnSp><p:nvCxnSpPr><p:cNvCxnSpPr><a:stCxn id="04" idx="0"/>'
                            '</p:cNvCxnSpPr></p:nvCxnSpPr></p:cxnSp></p:spTree>')]):
            with self.subTest(target=new):
                def transform(parts):
                    key = 'ppt/slides/slide1.xml'
                    self.assertIn(old, parts[key])
                    parts[key] = parts[key].replace(old, new)
                path = self.fixture(transform=transform)
                out = self.root / f'repaired-{idx}.pptx'
                self.scan(path, '--apply', self.plan(path), '--out', out, fail=True)
                self.assertFalse(out.exists())

    def test_block_comment_metadata_animation_body_and_theme_edits(self):
        out = self.root / 'new.pptx'
        for before, after in [('name="edge"', 'name="edge" descr="重要刻度"'),
                              ('</p:sld>', '<p:timing/></p:sld>'),
                              ('<a:srgbClr val="FF8800"/>', '<a:schemeClr val="accent1"/>'),
                              ('</p:spPr></p:sp>', '</p:spPr><p:txBody><a:p><a:r><a:t>有文字</a:t>'
                                                   '</a:r></a:p></p:txBody></p:sp>')]:
            def transform(parts):
                key = 'ppt/slides/slide1.xml'
                parts[key] = parts[key].replace(before, after)
            path = self.fixture(transform=transform)
            self.scan(path, '--apply', self.plan(path), '--out', out, fail=True)

        def comment(parts):
            key = 'ppt/slides/_rels/slide1.xml.rels'
            parts[key] = parts[key].replace('</Relationships>', '<Relationship Id="c1" Type="x/comments" '
                                            'Target="../comments/comment1.xml"/></Relationships>')
            parts['ppt/comments/comment1.xml'] = '<comments/>'
        path = self.fixture(transform=comment)
        self.scan(path, '--apply', self.plan(path), '--out', out, fail=True)
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
