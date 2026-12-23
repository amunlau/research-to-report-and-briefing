"""Read-only DOCX subsection break clues. No page-count inference or layout engine."""
import re

from inspect_pptx import local


def pagination(document, styles, *, heading_levels=None):
    """Inspect direct body paragraphs. Keep ordinals consistent with review_text."""
    ns = document.tag[:-len('document')]
    body = document.find(ns + 'body')
    if body is None:
        raise ValueError('Word document has no body.')

    def attr(node, name='val', fallback=None):
        return node.get(ns + name, fallback) if node is not None else fallback

    def prop(node, name):
        return node.find(ns + name) if node is not None else None

    definitions = {}
    default_id = None
    defaults = None
    if styles is not None:
        defaults = styles.find(f'{ns}docDefaults/{ns}pPrDefault/{ns}pPr')
        for style in styles.findall(ns + 'style'):
            key = attr(style, 'styleId')
            if key and attr(style, 'type') == 'paragraph':
                definitions[key] = style
                if attr(style, 'default') in ('1', 'true', 'on'):
                    default_id = key

    def formatting(ppr):
        key = attr(prop(ppr, 'pStyle'), fallback=default_id)
        layers = [ppr]
        names, visited = [], set()
        while key:
            if key in visited or len(visited) >= 64:
                raise ValueError('Invalid or excessively deep paragraph style inheritance.')
            visited.add(key)
            style = definitions.get(key)
            name = attr(prop(style, 'name'))
            names.extend((name or '', key))
            layers.append(prop(style, 'pPr'))
            key = attr(prop(style, 'basedOn'))
        layers.append(defaults)

        def setting(name):
            for layer in layers:
                field = prop(layer, name)
                if field is not None:
                    return attr(field, fallback='1')
            return None

        outline = setting('outlineLvl')
        level = None
        if outline is not None and re.fullmatch('[0-8]', outline):
            level = int(outline) + 1
        elif outline is None:
            for name in names:
                match = re.fullmatch(r'(?:heading|标题)\s*([1-9])', name, re.I)
                if match:
                    level = int(match[1])
                    break
        enabled = ('1', 'true', 'on')
        return (level, setting('pageBreakBefore') in enabled,
                setting('keepNext') in enabled, setting('keepLines') in enabled)

    def events(paragraph):
        # Skip deleted content and nested text boxes. Word's cached layout marker
        # lastRenderedPageBreak is not an instruction to insert a manual break.
        todo = list(reversed(paragraph))
        while todo:
            node = todo.pop()
            tag = local(node.tag)
            if tag in ('pPr', 'del', 'moveFrom', 'p', 'txbxContent'):
                continue
            if tag == 'br' and attr(node, 'type') == 'page':
                yield 'break'
            elif tag in ('drawing', 'pict', 'object') or (tag == 't' and (node.text or '').strip()):
                yield 'content'
            else:
                todo.extend(reversed(node))

    starts = subheads = run = 0
    longest = dict(paragraph=None, length=0)
    unbroken = dict(count=0, first_paragraph=None)
    examples = []
    pending = set()
    top = set(body)
    order = {p: i for i, p in enumerate(document.iter(ns + 'p'), 1) if p in top}
    for paragraph in body:
        if paragraph not in order:
            if local(paragraph.tag) in ('tbl', 'sdt', 'customXml', 'altChunk'):
                pending.clear()
                run = 0
            continue
        i = order[paragraph]
        props = prop(paragraph, 'pPr')
        level, force, keep, together = formatting(props)
        if level and heading_levels is not None:
            heading_levels[i] = level
        if force:
            pending.add('pageBreakBefore')
        content = False
        for event in events(paragraph):
            if event == 'break':
                pending.add('manualPageBreak')
                continue
            if not content and level and level > 1:
                subheads += 1
                if pending:
                    starts += 1
                    if len(examples) < 500:
                        examples.append(dict(paragraph=i, level=level, reasons=sorted(pending)))
            content = True
            pending.clear()
        if content and not level and together:
            if not unbroken['count']:
                unbroken['first_paragraph'] = i
            unbroken['count'] += 1
        run = run + 1 if content and not level and keep else 0
        if run > longest['length']:
            longest = dict(paragraph=i-run+1, length=run)
        section = prop(props, 'sectPr')
        if section is not None:
            kind = attr(prop(section, 'type'), fallback='nextPage')
            if kind in ('nextPage', 'oddPage', 'evenPage'):
                pending.add('section:' + kind)
            run = 0

    return dict(subheadings=subheads, forced_starts=starts, examples=examples,
                truncated=starts > len(examples), longest_kept_body_run=longest,
                non_heading_keep_lines=unbroken,
                limits=['仅查word/document.xml正文顶层可识别的二至九级标题。段号按主文档XML中全部段落从1计。',
                        '显式分页、分节和连续与下段同页只提示复核。模板例外、内容控件、自然换页及页底留白需核对成品。'])
