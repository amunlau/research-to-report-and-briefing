"""Semantic review hints for directly formatted PPTX text. No renderer or writes."""
from collections import Counter, defaultdict
import re
from unicodedata import east_asian_width

from inspect_pptx import child, geometry, local
from review_text import gaps
from chinese_text import ChineseReview, direct_question

SCALE = (40, 20, 16, 14, 12, 10)
MAX_HINTS = 500


def nested(node, *tags):
    for tag in tags:
        if node is None:
            return None
        node = child(node, tag)
    return node


def title_candidate(obj, cell, spans, first):
    """Classify a visible question for review. Never skip it based on style or position."""
    if cell:
        return cell['row'] == 1 or cell['column'] == 1
    placeholder = nested(obj, 'nvSpPr', 'nvPr', 'ph')
    if placeholder is not None and placeholder.get('type') in ('title', 'ctrTitle', 'subTitle'):
        return True
    meta = nested(obj, 'nvSpPr', 'cNvPr')
    name = meta.get('name','') if meta is not None else ''
    if first and re.search(r'标题|题名|页面主题|目录项|图题|表题|title|heading', name, re.I):
        return True
    if placeholder is not None and placeholder.get('type') == 'body':
        return False
    return any((pt or 0) >= 20 or (bold and (pt or 0) >= 14)
               for text, pt, bold, _ in spans if text.strip())


def measure_body(body):
    """Report only known run/paragraph/local-list formatting, never invent inherited values."""
    for i, para in enumerate((el for el in body if local(el.tag) == 'p'), 1):
        options = child(para, 'pPr')
        level = options.get('lvl','0') if options is not None else '0'
        defaults = [nested(options, 'defRPr')]
        if level in tuple('012345678'):
            defaults.append(nested(body, 'lstStyle', 'lvl%dpPr' % (int(level)+1), 'defRPr'))
        defaults.append(nested(body, 'lstStyle', 'defPPr', 'defRPr'))
        spans = []
        for run in para:
            if local(run.tag) == 'br':
                spans.append(('\n', None, None, None))
                continue
            if local(run.tag) not in ('r', 'fld'):
                continue
            t = child(run, 't')
            if t is None or not t.text:
                continue
            props = [r for r in [child(run,'rPr')] + defaults if r is not None]
            raw = next((r.get('sz') for r in props if 'sz' in r.attrib), '')
            pt = int(raw)/100 if re.fullmatch('[0-9]{1,6}',raw) else None
            b = next((r.get('b') for r in props if 'b' in r.attrib), '')
            bold = True if b in ('true','1','on') else False if b in ('false','0','off') else None
            fill = next((f for r in props for f in r if local(f.tag).endswith('Fill')), None)
            color = nested(fill,'srgbClr')
            rgb = color.get('val','') if color is not None and not len(color) else ''
            spans.append((t.text, pt, bold, rgb.upper() if re.fullmatch('[a-fA-F0-9]{6}',rgb) else None))
        if spans:
            yield i, spans


def text_bodies(tree):
    for obj in tree.iter():
        tag = local(obj.tag)
        if tag not in ('sp','graphicFrame'):
            continue
        nv = nested(obj, 'nvSpPr' if tag == 'sp' else 'nvGraphicFramePr', 'cNvPr')
        sid = nv.get('id') if nv is not None else None
        if tag == 'sp':
            body = child(obj, 'txBody')
            if body is not None:
                yield sid, obj, body, {}
        else:
            for row, tr in enumerate(obj.iterfind('.//{*}tbl/{*}tr'),1):
                for col, tc in enumerate(tr.findall('{*}tc'),1):
                    body = child(tc, 'txBody')
                    if body is not None and not any(tc.get(m) in ('1','true') for m in ('hMerge','vMerge')):
                        yield sid, None, body, dict(row=row, column=col)


def capacity(obj, body, measures):
    """Estimate horizontal Chinese text height, avoiding rotated and inherited frames."""
    box, why = geometry(obj)
    bp = child(body, 'bodyPr')
    if why or not min(box[2:]) or (bp is not None and bp.get('vert','horz') != 'horz'):
        return None
    def inset(key, default):
        raw = bp.get(key,'') if bp is not None else ''
        return int(raw)/12700 if re.fullmatch('[0-9]{1,12}',raw) else default
    width = box[2]/12700 - inset('lIns',7.2) - inset('rIns',7.2)
    height = box[3]/12700 - inset('tIns',3.6) - inset('bIns',3.6)
    needed = 0
    if width <= 0 or height <= 0:
        return 'negative_space'
    for _, spans in measures:
        length = line = 0
        for text, pt, _, _ in spans:
            if text == '\n':
                needed += line
                length = line = 0
                continue
            if not pt:
                continue  # Known runs alone can already exceed the available height.
            for char in text:
                w = pt * (1 if east_asian_width(char) in ('W','F') else .5)
                if w + length > width and length:
                    needed += line
                    length = line = 0
                length += w
                line = max(line,pt)
        needed += line
    if needed > height * 1.1:
        return 'estimated_height'
    return None


class Typography:
    def __init__(self, findings):
        self.findings = findings
        self.chinese = ChineseReview()
        self.count = 0
        self.sizes = Counter()
        self.colors = Counter()
        self.labels = defaultdict(dict)
        self.peers = defaultdict(list)
        self.unknown = 0

    def hint(self, code, message, **loc):
        self.count += 1
        if self.count <= MAX_HINTS:
            self.findings.append(dict(code=code, detail=message, **loc))

    def spacing(self, text, **loc):
        self.chinese.scan(text, **loc)
        for offset in gaps(text):
            self.hint('mixed_spacing','检查中英文边界空格，保留英文内部、公式和受保护原文。',
                      position=offset, **loc)

    def page(self, p, tree, notes, canvas):
        for i,line in enumerate(notes.get('paragraphs',[]),1):
            self.spacing(line, scope='notes', page=p, paragraph=i, shape_ids=[])
        aligned = defaultdict(list)
        top_level = set(tree)
        blocks = []
        display = []
        for sid, obj, body, cell in text_bodies(tree):
            loc = dict(page=p, shape_ids=[sid], scope='slide', **cell)
            measures = list(measure_body(body))
            if not measures:
                continue
            chars = 0
            used = Counter()
            for i,spans in measures:
                text = ''.join(t[0] for t in spans)
                addr = dict(paragraph=i, **loc)
                self.spacing(text, **addr)
                pos = direct_question(text)
                if pos is not None:
                    heading = title_candidate(obj, cell, spans, i == measures[0][0])
                    self.hint('question_title' if heading else 'question_text',
                              '疑似直接提问。核对标题层级和正文，改为主题、依据或有据判断。口头提问可放在备注中。',
                              position=pos, **addr)
                sizes, colors = Counter(), Counter()
                bold = count = 0
                for value, pt, weight, rgb in spans:
                    n = len(''.join(value.split()))
                    if not n:
                        continue
                    count += n
                    if pt is None:
                        self.unknown += n
                    else:
                        sizes[pt] += n
                    if rgb:
                        colors[rgb] += n
                    if weight is True:
                        bold += n
                if not count:
                    continue
                chars += count
                self.sizes.update(sizes)
                self.colors.update(colors)
                used.update(sizes)
                for rgb in colors:
                    r,g,b = bytes.fromhex(rgb)
                    if r >= 230 and g >= 100 and b < 115 and r >= g-10:
                        self.hint('warm_text','复核鲜亮暖色文字的逻辑用途。',rgb=rgb,**addr)
                if 40 in sizes:
                    display.append(addr)
                if count >= 30 and sizes and max(sizes) <= 12:
                    if bold/count > .15:
                        self.hint('body_bold','长段加粗较多，先区分结构性标签和正文。', ratio=round(bold/count,3),**addr)
                    if sizes[10] >= count/2:
                        self.hint('dense_text','长段主要用10pt，核对是否应恢复12pt后重排。',**addr)
                if '\n' in text and len(text)>12 and 0<len(text.rsplit('\n',1)[1].strip())<=2:
                    self.hint('short_tail','显式换行后仅余一两个字符，查看实际断行。',**addr)
                if count <= 24 and text.strip() and len(sizes)==1 and len(colors)<=1:
                    label = text.strip()
                    key = (next(iter(sizes)), next(iter(colors),None))
                    if len(self.labels)<4000 or label in self.labels:
                        self.labels[label].setdefault(key,addr)
                if cell and (cell['row']==1 or cell['column']==1) and len(sizes)==1:
                    axis = 'row' if cell['row']==1 else 'column'
                    self.peers[p,sid,axis].append((next(iter(sizes)),addr))
            if obj is not None and chars:
                # Only compare short, directly bold labels in identically sized frames.
                if (obj in top_level and len(measures) == 1 and chars <= 24 and len(used) == 1
                        and sum(used.values()) == chars
                        and all(b for t, _, b, _ in measures[0][1] if t.strip())):
                    box, why = geometry(obj)
                    if not why:
                        x, y, w, h = (round(v / 12700) for v in box)
                        for key in (('row', y, w, h), ('column', x, w, h)):
                            aligned[key].append((next(iter(used)), loc))
                if nested(body,'bodyPr','normAutofit') is not None:
                    self.hint('autofit','检查自动缩字和实际显示字号。',**loc)
                risk = capacity(obj,body,measures)
                if risk:
                    self.hint('text_capacity','按本地框宽和字号粗估空间不足，核实真实换行、边距和压盖。',
                              reason=risk,**loc)
            for pt in used:
                if pt not in SCALE:
                    self.hint('tiny_text' if pt<10 else 'nonstandard_size',
                              '复核非默认字号，排除上下标、公式和明确模板。',size_pt=pt,**loc)
            if chars:
                blocks.append((chars,used))
        for group in aligned.values():
            if len(group) >= 3 and len({pt for pt, _ in group}) > 1:
                self.hint('peer_text_style','同排或同列短标题字号有差异，确认是否同级。', page=p,
                          examples=[dict(size_pt=pt, **addr) for pt, addr in group[:8]])
        if sum(n-u[40] for n,u in blocks)>100 or len(display)>1:
            for addr in display:
                self.hint('display_on_content','确认40pt仅用于独立大标题。',**addr)
        if sum(n for n,_ in blocks)>=100 and sum(u[10] for _,u in blocks) > .4*sum(n for n,_ in blocks):
            self.hint('dense_page','10pt占本页文字较多，检查是否整体缩小。',page=p,shape_ids=[])

        # Only unrotated top-level objects share the slide coordinate system.
        extents = []
        for obj in tree:
            if local(obj.tag) == 'grpSp':
                return
            if local(obj.tag) not in ('sp','pic','graphicFrame'):
                continue
            if local(obj.tag)=='sp' and not any(local(t.tag)=='t' for t in obj.iter()):
                continue
            box, why = geometry(obj)
            if why:
                return
            extents.append((box[1]+box[3])/canvas[1])
        if len(extents)>=3 and max(extents)<.65:
            self.hint('upper_cluster','可测主体集中在上方，复核下部留白是否有用。',page=p,shape_ids=[])

    def summary(self):
        for variants in self.labels.values():
            known_rgb = {rgb for _,rgb in variants if rgb}
            if len({pt for pt,_ in variants})>1 or len(known_rgb)>1:
                self.hint('label_style','相同短标签的字号或颜色不同，确认是否同一逻辑角色。',
                          examples=[dict(size_pt=pt,rgb=rgb,**addr) for (pt,rgb),addr in list(variants.items())[:4]])
        for group in self.peers.values():
            if len(group)>=3 and len({pt for pt,_ in group})>1:
                self.hint('table_peer_size','同行表头或首列标签字号有差异，检查分级和局部缩字。',
                          examples=[dict(size_pt=pt,**addr) for pt,addr in group[:8]])
        hues = [rgb for rgb in self.colors if max(bytes.fromhex(rgb))-min(bytes.fromhex(rgb))>=45]
        if len(hues)>4:
            self.hint('text_palette','复查多种彩色字是否有稳定用途，近似色和模板色需结合原图判断。',
                      rgb=hues[:16])
        return dict(scale_pt=SCALE, size_chars={str(int(k)) if k.is_integer() else str(k):v for k,v in self.sizes.items()},
                    unknown_size_chars=self.unknown, rgb_chars=dict(self.colors.most_common(64)),
                    hint_count=self.count, truncated=self.count>MAX_HINTS)
