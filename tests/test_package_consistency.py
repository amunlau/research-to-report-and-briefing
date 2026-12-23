"""Cross-file checks against the directory under test, including exported Git trees."""
import ast
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(relative):
    return (ROOT / relative).read_text(encoding='utf-8')


class PackageConsistency(unittest.TestCase):
    def test_current_version_and_configuration_origin(self):
        front = read('SKILL.md').split('---', 2)[1]
        version = re.search(r'^  version: "([^"]+)"$', front, re.M)[1]
        assignments = ast.parse(read('scripts/project_memory.py')).body
        origins = [ast.literal_eval(node.value) for node in assignments
                   if isinstance(node, ast.Assign) and any(
                       isinstance(t, ast.Name) and t.id == 'VERSION' for t in node.targets)]
        self.assertEqual(origins, [version])
        for path in ('README.md', 'CHANGELOG.md', 'CONTRIBUTING.md', 'docs/setup-codex.md',
                     'docs/setup-claude-code.md', 'docs/validation.md', 'references/release-history.md'):
            with self.subTest(path=path):
                self.assertEqual(re.findall(r'^当前版本：\*\*v([^*]+)\*\*', read(path), re.M), [version])
        for path in ('CHANGELOG.md', 'references/release-history.md'):
            self.assertRegex(read(path), r'(?m)^## v' + re.escape(version) + r'(?:$|：)')

    def test_host_guides_and_chinese_defaults(self):
        version = re.search(r'^  version: "([^"]+)"$', read('SKILL.md'), re.M)[1]
        for path in ('docs/setup-codex.md', 'docs/setup-claude-code.md'):
            self.assertIn(f'当前工作区的包内标识为`{version}`', read(path))
        profile = json.loads(read('assets/preference-profile.example.json'))
        self.assertEqual(profile['language'], 'zh-CN')
        self.assertEqual(profile['writing']['report_format']['title_separator'], 'space_or_tab_only')
        self.assertIn('no_direct_questions_by_default', profile['headings'])
        templates = json.loads(read('assets/memory-templates.json'))['templates']
        for key in ('standards', 'quality'):
            self.assertIn('疑问句', templates[key])
            self.assertIn('半角空格或Tab', templates[key])

    def test_chinese_fixture_preserves_paragraph_boundaries(self):
        cases = {c['id']: c for c in json.loads(read('tests/chinese-writing/inputs.json'))['cases']}
        self.assertEqual(cases['Z06']['material'].splitlines()[:2], ['### 方案比较', '**减少访存**'])

    def test_case_inputs_have_matching_expectations(self):
        def case_ids(path):
            cases = json.loads(read(path))['cases']
            ids = list(cases) if isinstance(cases, dict) else [item['id'] for item in cases]
            self.assertTrue(ids)
            self.assertEqual(len(ids), len(set(ids)))
            return set(ids)
        suites = list((ROOT / 'tests').glob('*/*inputs.json'))
        self.assertTrue(suites)
        for src in suites:
            with self.subTest(suite=src.name, folder=src.parent.name):
                dst = src.with_name(src.name.replace('inputs.json', 'expectations.json'))
                self.assertEqual(case_ids(src), case_ids(dst))

    def test_internal_heading_links(self):
        # The repo links to simple, unique headings. Ignore fenced examples.
        documents = {}
        for path in ROOT.rglob('*.md'):
            if '.git' in path.relative_to(ROOT).parts:
                continue
            body = re.sub(r'(?ms)^```[^\n]*\n.*?^```[ \t]*$', '', read(path))
            anchors = {re.sub(r'[^\w -]', '', title.lower()).replace(' ', '-')
                       for title in re.findall(r'^#+ (.+)$', body, re.M)}
            documents[path.resolve()] = (body, anchors)
        for path, (body, _) in documents.items():
            for relative, anchor in re.findall(r'\]\(([^#:)]*?\.md)?#([^)]+)\)', body):
                dest = (path.parent / relative).resolve() if relative else path
                with self.subTest(file=path.name, link=(relative, anchor)):
                    self.assertIn(dest, documents)
                    self.assertIn(anchor, documents[dest][1])


if __name__ == '__main__':
    unittest.main()
