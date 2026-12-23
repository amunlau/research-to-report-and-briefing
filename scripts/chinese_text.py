"""Read-only Chinese review candidates shared by document and slide readers.

Never replace a term or infer that an event, causal relation or title is correct.
Offsets refer to the input paragraph, including any masked spans.
"""
import re

HAN = r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]'
HAS_HAN = re.compile(HAN)
MAX_HINTS = 500
# Restrict protection to identifiable literals. Avoid joining unrelated runs at a mask.
PROTECTED = re.compile(
    r'\x60[^\x60\n]*\x60|\$[^$\n]{1,600}\$(?!\d)|“[^”\n]*”|「[^」\n]*」|"[^"\n]*"'
    r'|(?:https?://|www\.|[A-Za-z]:[\\/]|\\\\|(?<![\w.+-])[\w.+-]+@)[^\s，。；！？]*|\]\([^\n)]*\)'
    r'|[({\[（][\s\d,+./eE:;−×*-]+[)}\]）]')


def mask_literals(text):
    """Preserve character offsets and resume scanning after Chinese punctuation."""
    return PROTECTED.sub(lambda m: '\0' * len(m[0]), text)


NUMBER = r'[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?'
GROUPED = re.compile(r'(?<![A-Za-z0-9_.,])' + NUMBER + r'(?![A-Za-z0-9_.,])')
# Standalone chart/table measurements count only in a Chinese document.
BARE = re.compile(r'[-+−]?' + NUMBER + r'(?:%|‰|[ \u00a0\u202f]+(?:[kKMGT]i?[Bb](?:/s)?|[kMGT]?Hz|[pnuμµm]?s|[kM]?W|℃))?')
SPACE = r'[ \u00a0\u2002-\u200a\u202f\u3000]+'
# Do not consume the digits. Distinct gaps can occur on either side of a number.
# Protect headings such as "1 方法" and identifiers such as "PCIe 5.0".
NUMBER_GAP = re.compile(
    r'(?<=' + HAN + r')' + SPACE + r'(?=[0-9])|'
    r'(?<![A-Za-z0-9_.])(?P<number>[0-9]+(?:\.[0-9]+)?)(?P<gap>' + SPACE + r')(?=' + HAN + r')')
# Initial numerals often label headings. Only flag a gap before a likely classifier.
CLASSIFIER = re.compile(r'条(?!件|款|目|形)|台(?!账|阶)|个(?!人|体)|颗|套(?!件)|组(?!合|件|织)|次(?!序|级)|块|字节|帧')
CAPTION = re.compile(r'^\s*(?:图|表|附图|附表)\s*[0-9]+(?:[.－–-][0-9]+)*')
RULES = (
    ('number_grouping', GROUPED, '核实是计数还是列表、外文记数或原文。中文计数通常连写，精确量不舍入。'),
    ('number_gap', NUMBER_GAP, '复核中文与普通数字的空格。保留编号缩进、单位、公式和专名。'),
    ('compressed_label', re.compile(r'(?<![升降边])(?:沿|拍)[前后](?:占用|余量|状态)(?!率)'),
     '核对采样时刻、对象和单位。区分实际存量、剩余空间与端口读数。'),
    ('unclear_transfer', re.compile(r'(?:本拍|该拍|数据|报文|接口|信号|本周期|接收端|发送端|队列|握手|FIFO)'
                                    r'[^，。！？\n]{0,14}?移交'),
     '回查该处实际发生的事件。握手、接收、写入和所有权转移可能不同，勿批量替换。'),
    ('decrease_factor', re.compile(r'(?:降低|下降|缩短|减少)(?:了|约|近|了约)?[0-9一二两三四五六七八九十百.]{1,12}倍'),
     '核对原值和新值，区分减少了多少和降至原来的几分之一，不能猜测基准。'),
    ('verb_pair', re.compile(r'降低了?(?:处理|运行|计算|响应|等待|传输|测试|部署|加工|采购)?时间(?:与|和|及|、)[^，。！？、\n]{0,6}成本'),
     '检查共用谓语是否分别适合两个宾语。可按原意区分缩短时间与降低成本。'),
    ('double_comparison', re.compile(r'(?:至少|不低于|不少于) *(?:≥|>=)|(?:至多|不高于|不超过) *(?:≤|<=)'),
     '比较词与符号可能重复，核对端点及不等号方向。'),
    ('repeated_word', re.compile(r'(因此|同时|进行|通过|可以|用于|采用|需要|其中|以及)\1'),
     '检查是否误重复，保留有意引用。'),
    ('han_punctuation', re.compile(r'(?<=' + HAN + r')[,;:!?](?=' + HAN + r')'),
     '中文之间出现半角标点，核对是否为代码、固定名称或受保护原文。'),
    ('noun_chain', re.compile(r'对(?:于)?[^，。；！？\n]{1,24}的(?:读取|写入|传输|更新|分发|解析|处理)进行'),
     '检查能否直接写出动作，保留原条件、主体和处理对象。'),
)


# Shared by reports and slide text. Speaker notes are deliberately excluded.
LEADING_LABEL = re.compile(
    r'^\s*(?:#{1,6}\s+)?(?:[-+*]\s+|\*{2})?'
    r'(?:第[一二三四五六七八九十百零〇\d]+[章节篇部]|[一二三四五六七八九十]+、|'
    r'[（(][一二三四五六七八九十\d]+[)）]|(?:图|表)?\d+(?:[.．-]\d+)*[.、]?)?\s*')
QUESTION_WORD = re.compile(
    r'为什么|为何|如何|怎样|怎么|(?<!任)何[时处]|哪[些种个里项一]|能否|是否|可否|有何|'
    r'什么|多少|谁|几[个次条项种]|有没有|能不能|是不是|要不要')
INDIRECT = re.compile(
    r'分析|研究|考察|检验|验证|评估|说明|解释|展示|描述|判断|确定|确认|检查|检测|介绍|识别|核实|核对|交代|弄清|'
    r'决定|取决|表明|指出|给出|了解|探讨|比较|讨论|明确|取舍|关注|包括|在于|反映')


def direct_question(text):
    """Return a one-based cue position, or None. Keep embedded questions in statements."""
    plain = mask_literals(text)
    for part in re.finditer(r'[^。！；!\r\n]+', plain):
        line = part[0]
        punct = re.search(r'？|\?(?=$|[\s”’」』）)。，])', line)
        if punct:
            return part.start() + punct.start() + 1
        offset = LEADING_LABEL.match(line).end()
        clause = line[offset:].rstrip(' \t*.')
        if not clause:
            continue
        start = part.start() + offset + 1
        if re.search(r'[吗呢]$', clause) or re.match(r'(?:why|how|what|when|where|which|who)\b', clause, re.I):
            return start
        if len(clause) > 100 or not HAS_HAN.search(clause):
            continue
        cue = QUESTION_WORD.search(clause)
        if cue is None or cue.start() > 40:
            continue
        prefix, rest = clause[:cue.start()], clause[cue.end():]
        # “一次握手能说明什么” asks for the result. “本节说明如何采样” introduces it.
        # A technical noun such as “吞吐量分析” can itself be the subject.
        subject = re.fullmatch(r'[^，。]{1,18}(?:分析|研究|评估|验证|检测|记录)', prefix)
        introduces = prefix.startswith(('本', '下文', '我们', '先', '需要', '用于'))
        asks_result = re.search(r'(?:能|可以|能够)(?:说明|解释|验证|证明)$', prefix)
        if INDIRECT.search(prefix) and not asks_result and (not subject or introduces):
            continue
        if re.search(
                r'取决于|由.{1,24}决定|尚待|仍待|尚需|有待|仍需|尚不|尚无|未定|未知|不确定|尚未|无法确定|'
                r'的(?:条件|依据|判据|方法|影响|标准|分析|判断|验证|评估)$', rest):
            continue
        # 几个/几条 can denote an indefinite quantity rather than a question.
        if cue[0].startswith('几'):
            if prefix.endswith(('这','那','前','后','以','以下','最近','其中','其他','其余','只有','仅有','完成')):
                continue
            if not prefix and rest.startswith(('常见','常用','典型','不同','主要','可选')):
                continue
        return start + cue.start()
    return None


class ChineseReview:
    def __init__(self):
        self.has_chinese = False
        self.count = 0
        self.items = []

    def _add(self, code, pos, detail, location):
        self.count += 1
        if self.count <= MAX_HINTS:
            self.items.append(dict(code=code, position=pos, detail=detail, **location))

    def scan(self, text, *, formal_title=None, **location):
        start = len(self.items)
        if formal_title is not None and HAS_HAN.search(text):
            position = direct_question(text)
            if position is not None:
                self._add('question_title' if formal_title else 'question_text', position,
                          '疑似直接提问。标题直述主题或有据观点，正文写清事实、方法或待验证事项。核对原文及指定例外。',
                          location)
        # A hard break is an offset, never an implicit separator inside a number.
        for line in re.finditer(r'[^\r\n\t]+', text):
            plain = mask_literals(line[0])
            bare = bool(BARE.fullmatch(plain.strip()))
            if not bare:
                if not HAS_HAN.search(plain):
                    continue
                self.has_chinese = True
            first = re.match(r'^\s*(?:#{1,6}\s+)?(?:\*{2})?', plain).end()
            caption = CAPTION.match(plain)
            for code, pattern, detail in RULES:
                for match in pattern.finditer(plain):
                    index = match.start()
                    if code == 'number_gap' and match['number']:
                        if index == first and not CLASSIFIER.match(plain, match.end('gap')):
                            continue
                        if caption and match.start('gap') == caption.end():
                            continue
                        index = match.start('gap')
                    self._add(code, line.start() + index + 1, detail, location)
        if len(self.items) > start + 1:
            self.items[start:] = sorted(self.items[start:], key=lambda item: item['position'])

    def summary(self):
        count = self.count if self.has_chinese else 0
        return dict(count=count, findings=self.items if count else [], truncated=count > MAX_HINTS,
                    limits=['中文复核线索单独计数，最多列500项，字符位置从1计。仅在所查范围有中文时提示独立分组数字。',
                            '仅作定位，原文、代码、公式和表格可能误报或漏报。逐段核对标题、动作、证据和衔接，零命中不表示通过。'])
