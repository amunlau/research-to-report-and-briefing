#!/usr/bin/env python3
"""Review report questions, Chinese phrasing, spacing, Word numbering and subsection breaks. Read-only."""
import argparse
import json
from pathlib import Path
import re
import sys
import zipfile

from chinese_text import ChineseReview, mask_literals
from inspect_pptx import MAX_MEMBERS, Package, local

HAN = r'[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\U00020000-\U000323AF]'
GAP = re.compile(r'[ \u00a0\u2002-\u200a\u202f\u3000]+')
LETTER = re.compile(r'[A-Za-zＡ-Ｚａ-ｚ]')
MODEL = re.compile(r'[A-Za-z][A-Za-z0-9_.-]*(?: [0-9]+(?:\.[0-9]+)*)?$')
CHAPTER = re.compile(r'^\s*(?:#{1,6}\s+)?(?:\*{2})?第[一二三四五六七八九十百零〇\d]+[章节篇部]$')
MAX_HITS = 500


# Ordinary spaces and tabs are valid. Preserve nonbreaking unit/number
# separators outside numbering and distinguish actual checkbox bullets.
UNUSUAL = re.compile(r'[\u00a0\u1680\u2000-\u200b\u202f\u205f\u25a1\u3000\ufeff\ufffd]')
NUMBER_PREFIX = re.compile(
    r'^(?:#{1,6} *)?(?:第[一二三四五六七八九十百零〇\d]+[章节篇部]|(?:图|表)?\d+(?:[.．-]\d+)*[、.)）]?) *$')


def check_spacing(report, text, loc):
    numbering = 'level' in loc
    plain = text if numbering else mask_literals(text)
    for match in UNUSUAL.finditer(plain):
        char, i = match[0], match.start()
        if char not in ('\u3000', '\ufffd'):
            if numbering:
                if char == '□' and plain.strip() == '□':
                    continue
            else:
                prefix = plain[max(0, i-80):i].split('\n')[-1].lstrip()
                after = plain[i+1:i+2]
                embedded_box = (char == '□' and prefix[-1:].isalnum() and after.isalnum())
                if not embedded_box and not NUMBER_PREFIX.fullmatch(prefix):
                    continue
                if (char in ('\u00a0', '\u2009', '\u202f') and prefix.isdecimal()
                        and re.match(r'[\dA-Za-z°%‰µμΩ℃]', after)):
                    continue  # Likely a digit group or a nonbreaking measurement.
        report['count'] += 1
        if report['count'] <= MAX_HITS:
            report['findings'].append(dict(code='report_spacing', position=i+1,
                                           character='U+%04X' % ord(char), **loc))
        else:
            report['truncated'] = True


def numbering_spacing(pkg, report):
    part = 'word/numbering.xml'
    if part not in pkg.names:
        return
    root = pkg.xml(part)
    if root is None or local(root.tag) != 'numbering':
        raise ValueError('Unreadable Word numbering.')
    ns = root.tag[:-len('numbering')]
    for definition in root:
        kind = local(definition.tag)
        if kind not in ('abstractNum', 'num'):
            continue
        for level in definition.iter(ns+'lvl'):
            label = level.find(ns+'lvlText')
            index = level.get(ns+'ilvl', '')
            if label is None or not re.fullmatch('[0-8]', index):
                continue
            check_spacing(report, label.get(ns+'val',''), dict(
                part=part, definition=kind, id=definition.get(ns+kind+'Id'), level=int(index)+1))


def gaps(text):
    """1-based position of each gap. Never join lines or rewrite content."""
    plain = mask_literals(text)
    for gap in GAP.finditer(plain):
        i, j = gap.span()
        if not i or j == len(plain):
            continue
        left, right = plain[i-1], plain[j]
        if left in '章节篇部' and CHAPTER.fullmatch(plain, 0, i):
            continue  # The chapter-number separator is required even before a Latin title.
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
            headings = {}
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
                report['pagination'] = pagination(root, styles, heading_levels=headings)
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
                    elif tag not in ('del', 'moveFrom', 'pPr', 'rPr'):
                        stack.extend(reversed(item))
                loc = dict(part=part, paragraph=n)
                if n in headings:
                    loc['heading_level'] = headings[n]
                style = para.find('{*}pPr/{*}pStyle')
                if style is not None:
                    loc['style'] = next((v for k,v in style.attrib.items() if local(k)=='val'), '')
                yield loc, ''.join(pieces)

        numbering_spacing(pkg, report['report_spacing'])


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
    parser.add_argument('--role', choices=('report', 'speech'), default='report',
                        help='Use speech for a standalone spoken script to allow oral questions.')
    args = parser.parse_args()
    path = args.file
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        ext = path.suffix.lower()
        if ext not in ('.docx', '.txt', '.md', '.markdown'):
            raise ValueError('Expected docx, UTF-8 txt or Markdown.')
        report = {'report_spacing': dict(count=0, findings=[], truncated=False)}
        rows = word_paragraphs(path, report) if ext == '.docx' else plain_lines(path)
        findings, count = [], 0
        chinese = ChineseReview()
        for loc, line in rows:
            if ext in ('.md', '.markdown') and line.lstrip().startswith('>'):
                continue
            check_spacing(report['report_spacing'], line, loc)
            title = None
            if args.role == 'report':
                title = bool('heading_level' in loc or re.fullmatch(
                    r'(?i)title|subtitle|frontheading|caption|tableheading|toc\d+|(?:heading|标题)\s*\d*|题注',
                    loc.get('style', '')) or re.match(
                        r'^\s*(?:#{1,6}\s+|(?:图|表)\d+|第[一二三四五六七八九十百零〇\d]+[章节]|\d+(?:\.\d+)+\s+)', line))
            chinese.scan(line, formal_title=title, **loc)
            for offset in gaps(line):
                count += 1
                if count <= MAX_HITS:
                    findings.append(dict(code='mixed_spacing', position=offset, **loc))
        report.update(role=args.role, chinese_review=chinese.summary(), findings=findings, count=count, truncated=count > MAX_HITS,
                      limits=['count只统计原生文字的中英文空格候选。位置从1计，按段落或文本行定位。',
                              '中文报告按段或行在chinese_review中提示首处疑似问句。标题或正文分类为推测，口语稿用--role speech。',
                              'report_spacing另列全角空格、替代符与可识别的异常编号分隔。编号定义含未使用级别，需核实实际应用。',
                              '不判断引文、专名和排版意图，不查自动间距、图片、域结果更新或实际渲染。'])
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print('review_text: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
