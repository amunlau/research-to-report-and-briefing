#!/usr/bin/env python3
"""Review native PPTX layout signals. Only an explicit --apply plan can write a new .pptx."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib
from xml.parsers import expat

from audit_content import read_json, InputError
from pptx_typography import Typography
from inspect_pptx import (Package, child, file_sha256, geometry, inspect, local, owns_output,
                          reject_xml_declaration, texts, write_exclusive)


LIMITS = [
    "只定位候选，不能认定设计有误或听众已经理解。经内容与实际渲染复核后再决定是否修改。",
    "几何只查可测顶层形状。原生文本含组内及表格，字号查直接属性及本地默认，颜色只统计显式纯RGB。",
    "不还原母版继承、旋转、动画、图像和独立图表内部或真实换行。框容量为粗估，逻辑角色和空格需复核。",
    "question_title与question_text提示各级题目和正文中的疑似直接问句。角色为推测，两类均须复核，口播备注排除此项。",
    "文字检查最多列500条，比较前4000种短标签，最多展示64种文字色。",
    "仅统计显式纯色 RGB 矩形。文本框相交不是字形压盖。重复结构可以用于比较或连续推导。",
    "默认跳过隐藏页，页号仍按文件顺序。结果不代替实际放映路线走读。",
]
MAX_REPAIR = 256 * 1024 * 1024
MAX_TEXT_BOXES = 300
MAX_PAIRS = 40


def shape_id(node):
    nv = child(node, 'nvSpPr')
    ident = child(nv, 'cNvPr') if nv is not None else None
    return ident.get('id') if ident is not None else None


def flat_fill(shape):
    props = child(shape, 'spPr')
    if props is None:
        return None
    preset, fill = child(props, 'prstGeom'), child(props, 'solidFill')
    if preset is None or preset.get('prst') not in ('rect', 'roundRect') or fill is None:
        return None
    if len(fill) != 1 or local(fill[0].tag) != 'srgbClr' or len(fill[0]):
        return None
    color = fill[0].get('val', '')
    return fill[0] if re.fullmatch('[0-9A-Fa-f]{6}', color) else None


def narrow(box, canvas):
    _, _, w, h = box
    return ((w <= canvas[0] * .018 and h >= canvas[1] * .12) or
            (h <= canvas[1] * .018 and w >= canvas[0] * .12))


def intersection(a, b):
    x, y, w, h = a
    u, v, i, j = b
    area = max(0, min(x+w, u+i) - max(x, u)) * max(0, min(y+h, v+j) - max(y, v))
    return area / min(w*h, i*j)


def selected_pages(spec, count):
    """Use file page numbers, including hidden slides, before filtering visibility."""
    if spec is None:
        return None
    result = set()
    last = 0
    for item in spec.split(','):
        match = re.fullmatch(r'([1-9][0-9]{0,5})(?:-([1-9][0-9]{0,5}))?', item.strip())
        if not match:
            raise ValueError('Expected page numbers or ranges, e.g. --pages 2-3,7.')
        start, end = int(match[1]), int(match[2] or match[1])
        if not last < start <= end <= count:
            raise ValueError('Use ascending, non-overlapping page ranges within the file.')
        result.update(range(start, end + 1))
        last = end
    return result


def scan(archive, inventory, expect_notes, page_spec=None):
    selected = selected_pages(page_spec, len(inventory['slides']))
    package = Package(archive)
    canvas = inventory['canvas']['emu']
    if not canvas or min(canvas) <= 0:
        raise ValueError('Invalid canvas.')
    cw, ch = canvas
    findings, pages, strips = [], [], []
    layouts, repeated_notes = defaultdict(list), defaultdict(list)
    palette = Counter()
    typography = Typography(findings)

    def flag(code, order, ids, detail, **other):
        findings.append(dict(code=code, page=order, shape_ids=ids, detail=detail, **other))

    for slide in inventory['slides']:
        p = slide['order']
        if slide['hidden'] or (selected is not None and p not in selected):
            continue
        root = package.xml(slide['part'])
        if root is None:
            raise ValueError('Slide XML unreadable.')
        tree = next(x for x in root.iter() if local(x.tag) == 'spTree')
        typography.page(p, tree, slide['notes'], canvas)
        native, text_boxes, bars = [], [], []
        fills = defaultdict(list)
        measured = 0
        for node in tree:
            kind = local(node.tag)
            if kind not in ('sp', 'pic', 'graphicFrame'):
                continue
            box, reason = geometry(node)
            if reason or min(box[2:]) <= 0:
                continue
            x, y, w, h = box
            measured += 1
            has_text = kind == 'sp' and bool(''.join(texts(node)).strip())
            size = (round(w/cw*20), round(h/ch*20))
            if has_text or kind != 'sp':
                native.append((kind, round(x/cw*20), round(y/ch*20), *size))
            if kind != 'sp':
                continue
            sid = shape_id(node)
            if has_text:
                text_boxes.append((sid, box))
            color = flat_fill(node)
            if color is None:
                continue
            rgb = color.get('val').upper()
            palette[rgb] += 1
            r, g, b = bytes.fromhex(rgb)
            if r >= 230 and g >= 100 and b < 115 and r >= g - 10:
                flag('warm_fill', p, [sid], '复核高亮暖色是否表达数据或状态，纯装饰可收敛。', rgb=rgb)
            if not has_text and narrow(box, canvas):
                bars.append(sid)
                flag('edge_strip', p, [sid], '核实是否为窄装饰条，保护图表、标尺、连线和分组语义。',
                     rgb=rgb, box_emu=box)
            visible = max(0, min(x+w, cw)-max(x, 0)) * max(0, min(y+h, ch)-max(y, 0))
            if visible >= .12*cw*ch or visible and (w >= .99*cw or h >= .99*ch):
                flag('large_fill', p, [sid], '检查通栏、整高或大色块，试用开放对齐或共享底面。',
                     rgb=rgb, fraction=round(visible/(cw*ch), 4))
            if min(size) >= 2:
                fills[size].append((sid, rgb, x, y))
        if bars:
            strips.append(p)
        for members in fills.values():
            if len(members) < 3:
                continue
            alignment = max(max(Counter(round(row[i]/dim*50) for row in members).values())
                            for i, dim in [(2, cw), (3, ch)])
            if alignment >= 2:
                colors = Counter(row[1] for row in members)
                flag('peer_panels', p, [row[0] for row in members],
                     '近似等大且有对齐的色块，检查是否机械分卡、同级异色或末项降格。', colors=dict(colors))
        pairs = 0
        if len(text_boxes) <= MAX_TEXT_BOXES:
            for i, (sid, box) in enumerate(text_boxes):
                for prev, earlier in text_boxes[:i]:
                    ratio = intersection(box, earlier)
                    if ratio >= .10:
                        pairs += 1
                        if pairs <= MAX_PAIRS:
                            flag('text_box_intersection', p, [prev, sid], '查看真实字形，确认压盖后重分列宽或错排标签。',
                                 smaller_box_ratio=round(ratio, 3))
        if len(text_boxes) > MAX_TEXT_BOXES or pairs > MAX_PAIRS:
            flag('pair_limit', p, [], '文本框过多已跳过两两比较，或仅列出前 40 个候选，需人工复核。')
        if len(native) >= 3:
            layouts[tuple(sorted(native))].append(p)
        spoken = ''.join(slide['notes']['text'].split())
        if expect_notes and not spoken:
            flag('missing_notes', p, [], '未提取到讲稿，核实本页是否需要口播。')
        if len(spoken) >= 20:
            repeated_notes[spoken].append(p)
        pages.append(dict(page=p, slide_id=slide['slide_id'], part=slide['part'],
                          measured=measured, text_boxes=len(text_boxes), strip_ids=bars,
                          unmeasured=slide['geometry']['unmeasured_top_level'],
                          nested=slide['geometry']['nested_objects_unmeasured'],
                          bounds=slide['geometry']['out_of_bounds_hints']))
    for code, hits, detail in [
            ('repeated_strips', [strips] if len(strips) >= 2 else [], '多页窄条，结合缩略图确认是否重复装饰。'),
            ('repeated_layout', [v for v in layouts.values() if len(v) >= 3], '多页粗略布局相同，检查是否服务稳定比较。'),
            ('repeated_notes', [v for v in repeated_notes.values() if len(v) >= 2], '多页备注相同，核对是否仍贴合实际画面。')]:
        for seq in hits:
            findings.append(dict(code=code, pages=seq, detail=detail))
    return dict(input=inventory['input'], page_filter=page_spec, typography=typography.summary(),
                chinese_review=typography.chinese.summary(), visible_pages=pages, fill_counts=dict(palette),
                findings=findings, limits=LIMITS, warnings=inventory['warnings'])


def byte_ranges(data, root, wanted):
    """Map selected ET nodes to original UTF-8 spans, preserving prefixes and untouched bytes."""
    data.decode('utf-8-sig')
    if b'\0' in data:
        raise ValueError('Only UTF-8 slide XML is supported for edits.')
    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = reject_xml_declaration
    parser.EntityDeclHandler = reject_xml_declaration
    iterator, stack, ranges = iter(root.iter()), [], {}

    def start(name, attrs):
        node = next(iterator)
        if name.split(':')[-1] != local(node.tag):
            raise ValueError('Ambiguous XML mapping.')
        stack.append((node, parser.CurrentByteIndex))

    def end(name):
        node, begin = stack.pop()
        if node not in wanted:
            return
        pos = parser.CurrentByteIndex
        if data[begin:pos].endswith(b'/>') and local(node.tag) == 'srgbClr':
            stop = pos
        elif data.startswith(b'</', pos):
            stop = data.index(b'>', pos) + 1
        else:
            raise ValueError('Unsupported XML element boundary.')
        ranges[node] = (begin, stop)

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(data, True)
    if set(ranges) != set(wanted):
        raise ValueError('Incomplete XML mapping.')
    return ranges


def numeric_id(value):
    """Compare OOXML unsigned IDs by value, including zero-padded references."""
    raw = (value or '').strip()
    if re.fullmatch(r'\+?[0-9]+', raw):
        return raw.lstrip('+0') or '0'
    return raw


def change_slide(data, root, changes, canvas):
    tree = next(x for x in root.iter() if local(x.tag) == 'spTree')
    if any(local(x.tag) in {'timing', 'AlternateContent', 'transition', 'control', 'oleObj'}
           for x in root.iter()):
        raise ValueError('Complex or animated slide. Edit in the authoring tool.')
    ids = Counter(numeric_id(n.get('id')) for n in root.iter() if local(n.tag) == 'cNvPr')
    shapes = {shape_id(n): n for n in tree if local(n.tag) == 'sp'}
    edits = {}
    for sid, change in changes.items():
        node = shapes.get(sid)
        if node is None or ids[sid] != 1:
            raise ValueError('Expected one top-level shape with ID ' + sid)
        box, why = geometry(node)
        fill = flat_fill(node)
        if why or min(box[2:]) <= 0 or fill is None or ''.join(texts(node)).strip():
            raise ValueError('Only empty, unrotated, flat RGB rectangles are eligible.')
        if any(local(x.tag) == 'spLocks' and any(
                value.lower() not in ('0', 'false', 'off') for value in x.attrib.values())
               for x in node.iter()):
            raise ValueError('Locked shape. Preserve authoring restrictions.')
        if any(local(x.tag) in {'ph', 'hlinkClick', 'hlinkHover', 'extLst', 'fld', 'blip', 'audioFile',
                                'videoFile', 'custGeom', 'contentPart', 'txLink', 'sym'}
               or any(local(a) in {'descr', 'title', 'macro', 'action', 'hidden'} for a in x.attrib)
               for x in node.iter()):
            raise ValueError('Protected shape metadata or content.')
        if any((local(x.tag) in {'stCxn', 'endCxn'} and numeric_id(x.get('id')) == sid)
               or any(local(a).lower() in {'spid', 'shapeid'} and numeric_id(v) == sid for a, v in x.items())
               for x in root.iter()):
            raise ValueError('Referenced shape. Preserve its connections.')
        if change['action'] == 'remove_strip':
            if not narrow(box, canvas):
                raise ValueError('Only narrow strips may be removed.')
            edits[node] = None
        else:
            edits[fill] = change['rgb']
    spans = byte_ranges(data, root, edits)
    for node, (start, end) in sorted(spans.items(), key=lambda e: e[1][0], reverse=True):
        replacement = b''
        if edits[node] is not None:
            original = data[start:end]
            match = re.search(rb"""\sval\s*=\s*['"]([a-fA-F0-9]{6})['"]""", original)
            if not match or match[1].decode() != node.get('val'):
                raise ValueError('Unexpected RGB encoding.')
            replacement = original[:match.start(1)] + edits[node].encode('ascii') + original[match.end(1):]
        data = data[:start] + replacement + data[end:]
    return data


def prepare(archive, inventory, plan):
    if not isinstance(plan, dict) or set(plan) != {'sha256', 'changes'} or plan['sha256'] != inventory['input']['sha256']:
        raise ValueError('Invalid plan or stale PPTX fingerprint.')
    if not isinstance(plan['changes'], list) or not plan['changes']:
        raise ValueError('No explicit changes.')
    members = archive.infolist()
    if sum(entry.file_size for entry in members) > MAX_REPAIR:
        raise ValueError('Repair is limited to 256 MiB uncompressed.')
    if any('_xmlsignatures/' in item.filename.lower() or item.filename.lower().endswith('vbaproject.bin')
           for item in members):
        raise ValueError('Signed or macro-enabled content cannot be patched.')
    slides = inventory['slides']
    refs = Counter(row['part'] for row in slides)
    by_part = defaultdict(dict)
    for edit in plan['changes']:
        if not isinstance(edit, dict):
            raise ValueError('Invalid change.')
        p, sid, action = edit.get('page'), edit.get('shape_id'), edit.get('action')
        fields = {'page', 'shape_id', 'action'}
        if action == 'recolor':
            fields.add('rgb')
            if not isinstance(edit.get('rgb'), str) or not re.fullmatch('[A-Fa-f0-9]{6}', edit['rgb']):
                raise ValueError('Expected six RGB digits.')
        elif action != 'remove_strip':
            raise ValueError('Unknown repair action.')
        if (set(edit) != fields or type(p) is not int or not 1 <= p <= len(slides)
                or not isinstance(sid, str) or not re.fullmatch('[1-9][0-9]*', sid)):
            raise ValueError('Invalid page, shape ID or fields.')
        slide = slides[p-1]
        part = slide['part']
        if slide['hidden'] or refs[part] != 1 or sid in by_part[part]:
            raise ValueError('Hidden page or duplicate target.')
        by_part[part][sid] = edit
    package = Package(archive)
    updated = {}
    for part, changes in by_part.items():
        root = package.xml(part)
        if root is None:
            raise ValueError('Cannot parse slide.')
        if any('comment' in rel['type'].lower() for rel in package.relationships(part).values()):
            raise ValueError('Preserve comment anchors. Edit this slide in the authoring tool.')
        updated[part] = change_slide(archive.read(part), root, changes, inventory['canvas']['emu'])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        for item in members:
            name = item.filename
            output.writestr(name, updated[name] if name in updated else archive.read(item))
    return buffer.getvalue()


def review(path, expect_notes, plan=None, page_spec=None):
    if path.suffix.lower() != '.pptx' or not path.is_file():
        raise ValueError('Expected an existing .pptx.')
    inv, status = inspect(path, include_text=True)
    if status:
        raise ValueError('Resolve structural errors first with inspect_pptx.py.')
    with zipfile.ZipFile(path) as archive:
        report = scan(archive, inv, expect_notes, page_spec)
        payload = prepare(archive, inv, plan) if plan is not None else None
    if file_sha256(path) != inv['input']['sha256']:
        raise ValueError('PPTX changed during review.')
    return report, payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pptx', type=Path, required=True)
    parser.add_argument('--expect-notes', action='store_true')
    parser.add_argument('--pages', help='Read-only focus on ascending file pages, e.g. 2-3,7')
    parser.add_argument('--apply', type=Path, help='Explicit page/shape edits bound to input SHA-256')
    parser.add_argument('--out', type=Path, help='New .pptx only, requires --apply')
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    if args.pages is not None and args.apply:
        parser.error('--pages is read-only. Omit it when applying a plan.')
    if bool(args.apply) != bool(args.out) or (args.out and args.out.suffix.lower() != '.pptx'):
        parser.error('Use --apply PLAN together with --out NEW.pptx.')
    try:
        plan = read_json(args.apply)[0] if args.apply else None
        if args.apply and plan is None:
            raise ValueError('Expected a repair plan.')
        report, payload = review(args.pptx, args.expect_notes, plan, args.pages)
        if args.out:
            expected = hashlib.sha256(payload).hexdigest()
            identity = write_exclusive(args.out, payload)
            try:
                post, _ = review(args.out, args.expect_notes)
            except BaseException:
                try:
                    if owns_output(args.out, identity) and file_sha256(args.out) == expected:
                        if owns_output(args.out, identity):
                            args.out.unlink()
                except OSError:
                    pass  # Preserve the original review error.
                raise
            if post['input']['sha256'] != expected:
                raise ValueError('Output changed during verification. Preserved the current file.')
            report = dict(changes=plan['changes'], before=report, after=post)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, InputError, ValueError, RuntimeError, KeyError, EOFError,
            expat.ExpatError, zipfile.BadZipFile, zlib.error) as exc:
        print('review_pptx: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
