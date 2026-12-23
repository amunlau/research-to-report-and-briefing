"""Setup input regressions using synthetic packages; no host installation."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/setup_skill.py'
SPEC = importlib.util.spec_from_file_location('setup_input_edges', SCRIPT)
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


def nested_json(depth, kind='array', leaf='0'):
    for level in range(depth):
        leaf = ('{"x":' + leaf + '}' if kind == 'object' or
                (kind == 'mixed' and level % 2) else '[' + leaf + ']')
    return leaf


class SetupInputEdges(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='setup-input-edges-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / setup.NAME
        self.source.mkdir()
        self.front = '---\nname: ' + setup.NAME + '\ndescription: Fixture\n---\n'
        self.entry = self.source / 'SKILL.md'
        self.entry.write_text(self.front, encoding='utf-8')
        for relative in setup.REQUIRED_RESOURCES:
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.docx':
                path.write_bytes((SCRIPT.parents[1] / relative).read_bytes())
            else:
                path.write_text('{}' if path.suffix == '.json' else '# fixture\n', encoding='utf-8')
        self.target = self.root / 'absent-skills'
        source_patch = patch.object(setup, 'SOURCE', self.source)
        source_patch.start()
        self.addCleanup(source_patch.stop)

    def test_damaged_word_template_is_not_installable(self):
        from zipfile import ZipFile
        path = self.source / 'assets/word-report-base.docx'
        path.write_bytes(b'not a document')
        self.assertEqual(self.check_cli()[0], 1)
        with ZipFile(path, 'w') as archive:
            archive.writestr('word/document.xml', '<document/>')
        code, result = self.check_cli()
        self.assertEqual(code, 1)
        self.assertIn('word-report-base.docx', str(result['package_problems']))

    def test_fullwidth_heading_separator_is_not_installable(self):
        from zipfile import ZipFile
        path = self.source / 'assets/word-report-base.docx'
        with ZipFile(path) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        xml = 'word/numbering.xml'
        parts[xml] = parts[xml].replace('第%1章"'.encode(), '第%1章&#x3000;"'.encode())
        with ZipFile(path, 'w') as archive:
            for name, data in parts.items():
                archive.writestr(name, data)
        code, result = self.check_cli()
        self.assertEqual(code, 1)
        self.assertIn('numbering', str(result['package_problems']))

    def test_missing_heading_level_is_not_installable(self):
        from zipfile import ZipFile
        from xml.etree import ElementTree as ET
        path = self.source / 'assets/word-report-base.docx'
        with ZipFile(path) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        xml = 'word/numbering.xml'
        node = ET.fromstring(parts[xml])
        base = node.find(ns+'abstractNum')
        base.remove(base.findall(ns+'lvl')[-1])
        parts[xml] = ET.tostring(node)
        with ZipFile(path, 'w') as archive:
            for name, data in parts.items():
                archive.writestr(name, data)
        code, result = self.check_cli()
        self.assertEqual(code, 1)
        self.assertIn('numbering', str(result['package_problems']))

    def test_word_heading_check_resolves_the_used_numbering(self):
        from xml.etree import ElementTree as ET
        from zipfile import ZipFile
        path = self.source / 'assets/word-report-base.docx'
        with ZipFile(path) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        xml = 'word/numbering.xml'
        ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        node = ET.fromstring(parts[xml])

        def check_numbering():
            parts[xml] = ET.tostring(node)
            with ZipFile(path, 'w') as archive:
                for name, data in parts.items():
                    archive.writestr(name, data)
            return self.check_cli()[0]

        # A separate bullet list does not change the heading styles.
        bullet = ET.Element(ns+'abstractNum', {ns+'abstractNumId':'99'})
        level = ET.SubElement(bullet, ns+'lvl', {ns+'ilvl':'0'})
        ET.SubElement(level, ns+'lvlText', {ns+'val':'□'})
        node.insert(0, bullet)
        self.assertEqual(check_numbering(), 0)
        # The active override replaces its corresponding abstract level.
        link = node.find(ns+'num')
        override = ET.SubElement(link, ns+'lvlOverride', {ns+'ilvl':'0'})
        lvl = ET.SubElement(override, ns+'lvl', {ns+'ilvl':'0'})
        ET.SubElement(lvl, ns+'lvlText', {ns+'val':'第%1章\\u3000'})
        ET.SubElement(lvl, ns+'suff', {ns+'val':'nothing'})
        self.assertEqual(check_numbering(), 1)
        link.remove(override)
        link.find(ns+'abstractNumId').set(ns+'val','500')
        self.assertEqual(check_numbering(), 1)

    def put_json(self, raw):
        (self.source / 'edge.json').write_text(raw, encoding='utf-8')

    def check_cli(self):
        # A real UTF-8 stream catches surrogates that StringIO would silently accept.
        buffer = io.BytesIO()
        output = io.TextIOWrapper(buffer, encoding='utf-8', errors='strict')
        errors = io.StringIO()
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code = setup.main(['check', '--skills-dir', str(self.target)])
            output.flush()
            text = buffer.getvalue().decode('utf-8')
        finally:
            output.close()
        self.assertEqual(errors.getvalue(), '')
        self.assertNotIn('Traceback', text)
        self.assertFalse(self.target.exists(), 'check must remain read-only')
        return code, json.loads(text)

    def assert_json_problem(self, raw, message):
        self.put_json(raw)
        before = setup.inventory(self.source)
        manifest, problems = setup.package_check()
        self.assertEqual(manifest, before)
        self.assertTrue(problems, 'invalid JSON was accepted')
        self.assertIn('edge.json', problems[0])
        self.assertIn(message.lower(), problems[0].lower())
        code, result = self.check_cli()
        self.assertEqual((code, result['status']), (1, 'problem'))
        self.assertEqual(result['package_problems'], problems)
        self.assertEqual(setup.inventory(self.source), before)

    def test_accepts_container_depth_128_including_empty_leaf(self):
        for kind in ('array', 'object', 'mixed'):
            for leaf, wrappers in (('0', 128), ('[]', 127), ('{}', 127)):
                with self.subTest(kind=kind, leaf=leaf):
                    self.put_json(nested_json(wrappers, kind, leaf))
                    self.assertEqual(setup.package_check()[1], [])
        self.assertEqual(self.check_cli()[0], 0)

    def test_rejects_container_depth_129_including_empty_leaf(self):
        for kind in ('array', 'object', 'mixed'):
            for leaf, wrappers in (('0', 129), ('[]', 128), ('{}', 128)):
                with self.subTest(kind=kind, leaf=leaf):
                    self.assert_json_problem(nested_json(wrappers, kind, leaf), '128')

    def test_extreme_json_is_a_package_problem(self):
        self.assert_json_problem(nested_json(20000), 'JSON')

    def test_decoder_recursion_error_is_a_package_problem(self):
        self.put_json('{}')
        with patch.object(setup.json, 'loads', side_effect=RecursionError('decoder limit')):
            manifest, problems = setup.package_check()
        self.assertIsNotNone(manifest)
        self.assertTrue(problems)
        self.assertIn('Invalid JSON in ', problems[0])
        self.assertIn('decoder limit', problems[0])

    def test_rejects_lone_surrogates_in_values_and_keys(self):
        for code in ('d800', 'dbff', 'dc00', 'dfff'):
            for raw in ('"\\u' + code + '"', '{"\\u' + code + '": 0}',
                        '{"nested": ["prefix\\u' + code + 'suffix"]}'):
                with self.subTest(raw=raw):
                    self.assert_json_problem(raw, 'surrogate')

    def test_duplicate_surrogate_key_cannot_break_output_encoding(self):
        self.put_json(r'{"\ud800": 1, "\ud800": 2}')
        code, result = self.check_cli()
        self.assertEqual((code, result['status']), (1, 'problem'))

    def test_unicode_pairs_bom_and_syntax_characters_in_strings_remain_valid(self):
        for raw in ('\ufeff{"中文😀": "café é 日本語"}',
                    r'{"\ud83d\ude00": "\ud840\udc00"}',
                    json.dumps({'text': '[{"' * 200 + '\\ud800'})):
            with self.subTest(raw=raw[:60]):
                self.put_json(raw)
                self.assertEqual(self.check_cli()[0], 0)

    def test_existing_strict_json_rejections_remain_package_problems(self):
        for raw in ('{"x":1,"x":2}', '[NaN]', '[Infinity]', '[-Infinity]', '[1e9999]', '{'):
            with self.subTest(raw=raw):
                self.assert_json_problem(raw, 'JSON')

    def test_main_catches_recursion_from_command_dispatch(self):
        with patch.object(setup, 'check', side_effect=RecursionError('dispatch recursion')):
            code, result = self.check_cli()
        self.assertEqual((code, result['status']), (2, 'error'))
        self.assertIn('dispatch recursion', result['message'])

    def test_main_catches_serialization_recursion(self):
        cyclic = []
        cyclic.append(cyclic)
        with patch.object(setup, 'check', return_value=({'data': cyclic}, 0)):
            code, result = self.check_cli()
        self.assertEqual((code, result['status']), (2, 'error'))

    def test_main_can_report_surrogate_bearing_error_message(self):
        with patch.object(setup, 'check', side_effect=ValueError('bad \ud800 input')):
            code, result = self.check_cli()
        self.assertEqual((code, result['status']), (2, 'error'))
        self.assertIn('bad', result['message'])

    def test_main_preserves_normal_unicode_output(self):
        with patch.object(setup, 'check', return_value=({'status': 'ok', 'text': '中文😀'}, 0)):
            code, result = self.check_cli()
        self.assertEqual((code, result['text']), (0, '中文😀'))

    def test_discovery_rejects_missing_description_before_metadata(self):
        for value in ('', '   ', '>-', '|\n  ', '""', "'   '", '# placeholder', 'null',
                      '~', '[]', '{}', '>-\n  ', '\n  ""', '# comment\n  null', '\n  - item',
                      '"未闭合\n  仍未闭合', '"\n  "', '>2-\n  ', '|-2\n  ', '>0\n  invalid',
                      '\n  >-', '# description\n  | # empty\n  '):
            with self.subTest(value=value):
                front = self.front.replace('Fixture', value + '\nmetadata:\n  version: "4.0.0"')
                self.entry.write_text(front, encoding='utf-8')
                code, report = self.check_cli()
                self.assertEqual(code, 1)
                self.assertIn('description', ' '.join(report['package_problems']))

    def test_discovery_requires_matching_name_quotes_and_unique_keys(self):
        for front in (self.front.replace(setup.NAME, '"' + setup.NAME),
                      self.front.replace(setup.NAME, "' " + setup.NAME + "'"),
                      self.front.replace(setup.NAME, setup.NAME + "'"),
                      self.front.replace('description:', 'name: another\ndescription:'),
                      self.front.replace('Fixture', 'Fixture\ndescription: second')):
            with self.subTest(front=front):
                self.entry.write_text(front, encoding='utf-8')
                self.assertEqual(self.check_cli()[0], 1)

    def test_discovery_allows_quoted_and_block_descriptions(self):
        for value in ('"研究 #1" # note', "'技术汇报'", '>-\n  第一行\n  第二行',
                      '| # header\n  研究与汇报', '以问题为起点\n  整理材料', '\n  "研究 #2"',
                      '"研究\n  与汇报" # note', "'用户''s\n  技术分析'", '>2-\n  研究与报告',
                      '|+2 # header\n  研究与报告', '>2\n  研究与报告', '"123"',
                      '"材料: 调研"', '检索 https://example.org', '研究：技术报告',
                      '\n  >-\n  Note: text', '# description\n  |-\n    Note: text'):
            with self.subTest(value=value):
                front = self.front.replace(setup.NAME, "'" + setup.NAME + "' # name")
                self.entry.write_text(front.replace('Fixture', value), encoding='utf-8')
                self.assertEqual(self.check_cli()[0], 0)

    def test_review_discovery_rejects_nonscalar_or_empty_descriptions(self):
        for value in ('123', '-3.5', 'null', '语言: 中文', '\n  zh: 调研', r'"\t\n"',
                      r'"\u0020"', '|2\n  ', '>-2\n 不足两格'):
            with self.subTest(value=value):
                self.entry.write_text(self.front.replace('Fixture', value), encoding='utf-8')
                self.assertEqual(self.check_cli()[0], 1)

    def test_review_discovery_detects_duplicate_quoted_keys(self):
        for extra in ('"description": another', "'name': duplicate"):
            with self.subTest(extra=extra):
                self.entry.write_text(self.front.replace('Fixture', 'Fixture\n' + extra), encoding='utf-8')
                self.assertEqual(self.check_cli()[0], 1)

    def test_inline_balanced_parentheses_and_titles(self):
        for tail in ('', ' "a title (with parentheses)"', " 'a title'", ' (a title)'):
            with self.subTest(tail=tail):
                text = '[ref](references/a(b(c)).md' + tail + ')'
                self.assertEqual(list(setup.markdown_destinations(text)), ['references/a(b(c)).md'])

    def test_inline_escaped_parentheses_and_escape_parity(self):
        examples = (
            (r'[x](references/a\(b\).md)', 'references/a(b).md'),
            (r'[x](references/a\).md)', 'references/a).md'),
            (r'[x](references/a\(.md)', 'references/a(.md'),
            (r'![x](references/a(b\)c).svg)', 'references/a(b)c).svg'),
            (r'[x](references/a\\(b).md)', 'references/a\\(b).md'),
        )
        for text, expected in examples:
            with self.subTest(text=text):
                self.assertEqual(list(setup.markdown_destinations(text)), [expected])

    def test_angle_destinations_and_reference_definitions(self):
        text = ('[angle](<references/a (b).md> "title")\n'
                '[ref][id]\n[id]: references/a(b(c)).md "title"\n'
                r'[escaped]: references/a\(b\).md' + '\n'
                '[space]: <references/a (b).md>\n')
        self.assertEqual(list(setup.markdown_destinations(text)), [
            'references/a (b).md', 'references/a(b(c)).md',
            'references/a(b).md', 'references/a (b).md'])

    def test_code_examples_remain_excluded(self):
        text = ('`[inline](missing(a).md)`\n'
                '``[wide](missing(b).md)``\n'
                '```markdown\n[fenced](missing(c).md)\n[id]: missing(d).md\n```\n'
                '~~~\n[fenced](missing(e).md)\n~~~\n'
                '    [indent](missing(f).md)\n\t[tab](missing(g).md)\n'
                '[real](references/a(b).md)\n')
        self.assertEqual(list(setup.markdown_destinations(text)), ['references/a(b).md'])

    def test_package_resolves_parentheses_relative_paths_and_encoded_destinations(self):
        reference = self.source / 'references/a(b).md'
        reference.parent.mkdir(exist_ok=True)  # Required references may already create it.
        reference.write_text('[back](../SKILL.md)\n', encoding='utf-8')
        self.entry.write_text(self.front + '\n'.join((
            '[bare](references/a(b).md)', r'[escaped](references/a\(b\).md)',
            '[angle](<references/a(b).md>)', '[encoded](references/a%28b%29.md#anchor)',
            '[ref][id]', r'[id]: references/a\(b\).md "title"',
            '[url](https://example.invalid/a(b))', '[anchor](#local)',
            '`[example](missing(a).md)`')), encoding='utf-8')
        self.assertEqual(setup.package_check()[1], [])
        self.assertEqual(self.check_cli()[0], 0)

    def test_missing_parenthesized_target_is_reported_in_full(self):
        self.entry.write_text(self.front + '[x](references/missing(a(b)).md)', encoding='utf-8')
        problems = setup.package_check()[1]
        self.assertEqual(problems, [
            'Missing/outside package link in SKILL.md: references/missing(a(b)).md'])

    def test_unbalanced_or_unclosed_inline_links_are_not_truncated_destinations(self):
        for text in ('[x](references/a(b.md)', '[x](references/a(b).md',
                     '[x](<references/a(b).md)', '[x](references/a(b).md "unclosed)'):
            with self.subTest(text=text):
                self.assertEqual(list(setup.markdown_destinations(text)), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
