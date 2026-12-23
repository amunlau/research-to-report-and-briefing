#!/usr/bin/env python3
"""Review mixed-script spacing in Word or UTF-8 text and subsection breaks in DOCX. Read-only."""
import argparse
import json
from pathlib import Path
import re
import sys
import zipfile

from inspect_pptx import MAX_MEMBERS, Package, local

HAN = r'[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\U00020000-\U000323AF]'
GAP = re.compile(r'[ \u00a0\u2002-\u200a\u202f\u3000]+')
LETTER = re.compile(r'[A-Za-zＡ-Ｚａ-ｚ]')
MODEL = re.compile(r'[A-Za-z][A-Za-z0-9_.-]*(?: [0-9]+(?:\.[0-9]+)*)?$')
# Leave obvious paths, literal code and links to manual inspection.
LITERAL = re.compile(r'`[^`\n]*`|(?:https?://|www\.|[A-Za-z]:[\\/]|\\\\|(?<![\w.+-])[\w.+-]+@)\S+|\]\([^)\n]*\)')
MAX_HITS = 500


def gaps(text):
    """1-based position of each gap. Never join lines or rewrite content."""
    plain = LITERAL.sub(lambda m: '\0' * len(m[0]), text)
    for gap in GAP.finditer(plain):
        i, j = gap.span()
        if not i or j == len(plain):
            continue
        left, right = plain[i-1], plain[j]
        if ((re.match(HAN, left) and LETTER.match(right))
                or (re.match(HAN, right) and
                    (LETTER.match(left) or (left.isascii() and left.isdigit()
                                           and MODEL.search(plain[max(0, i-96):i]))))):
            yield i+1


def word_paragraphs(path, report):
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > MAX_MEMBERS:
            raise ValueError('Too many package members.')
        pkg = Package(archive)
        if pkg.errors or 'word/document.xml' not in pkg.names:
            raise ValueError('Missing or ambiguous Word parts.')
        for part in sorted(pkg.names):
            if not re.fullmatch(r'word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml', part):
                continue
            root = pkg.xml(part)
            if root is None or local(root.tag) not in {'document','hdr','ftr','footnotes','endnotes'}:
                raise ValueError('Unreadable Word XML: ' + part)
            if part == 'word/document.xml':
                from word_pagination import pagination
                styles = pkg.xml('word/styles.xml', required=False)
                if pkg.errors or (styles is not None and local(styles.tag) != 'styles'):
                    raise ValueError('Unreadable Word styles.')
                report['pagination'] = pagination(root, styles)
            for n, para in enumerate((p for p in root.iter() if local(p.tag) == 'p'), 1):
                # A text box has its own paragraphs. Do not splice it into its anchor.
                stack, pieces = list(reversed(para)), []
                while stack:
                    item = stack.pop()
                    tag = local(item.tag)
                    if tag == 't':
                        pieces.append(item.text or '')
                    elif tag in ('tab', 'br', 'cr', 'p', 'instrText', 'fldChar'):
                        pieces.append('\n')
                    elif tag not in ('del', 'moveFrom'):
                        stack.extend(reversed(item))
                yield dict(part=part, paragraph=n), ''.join(pieces)


def plain_lines(path):
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('Text exceeds 32 MiB.')
    fence = ''
    with path.open(encoding='utf-8-sig') as f:
        for i, line in enumerate(f, 1):
            marker = re.match(r'^\s*(```+|~~~+)', line)
            if marker and path.suffix.lower() != '.txt':
                token = marker[1]
                if not fence:
                    fence = token
                elif token.startswith(fence) and not line[marker.end():].strip():
                    fence = ''
                continue
            if not fence:
                yield dict(line=i), line


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', type=Path, required=True)
    path = parser.parse_args().file
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        ext = path.suffix.lower()
        if ext not in ('.docx', '.txt', '.md', '.markdown'):
            raise ValueError('Expected docx, UTF-8 txt or Markdown.')
        report = {}
        rows = word_paragraphs(path, report) if ext == '.docx' else plain_lines(path)
        findings, count = [], 0
        for loc, line in rows:
            for offset in gaps(line):
                count += 1
                if count <= MAX_HITS:
                    findings.append(dict(code='mixed_spacing', position=offset, **loc))
        report.update(findings=findings, count=count, truncated=count > MAX_HITS,
                      limits=['count只统计原生文字的中英文空格候选。位置从1计，按段落或文本行定位。',
                              '不判断引文、专名和排版意图，不查自动间距、图片、域结果更新或实际渲染。'])
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print('review_text: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
