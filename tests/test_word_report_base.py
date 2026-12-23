"""Structural checks on the clean, reusable Word style base. No Office dependency."""
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ASSETS = Path(__file__).resolve().parents[1] / "assets"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class WordReportBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prefs = json.loads((ASSETS / "preference-profile.example.json").read_text(encoding="utf-8"))
        cls.fmt = prefs["writing"]["report_format"]
        with ZipFile(ASSETS / "word-report-base.docx") as doc:
            cls.parts = {name: ET.fromstring(doc.read(name)) for name in doc.namelist()}
            cls.has_comments = bool(doc.comment) or any(item.comment for item in doc.infolist())
        cls.styles = {s.get(W + "styleId"): s for s in cls.parts["word/styles.xml"].findall(W + "style")}
        cls.section = cls.parts["word/document.xml"].find(".//" + W + "sectPr")

    def check_attrs(self, node, path, **expected):
        element = node.find("/".join(W + tag for tag in path.split("/")))
        self.assertIsNotNone(element, path)
        for attr, value in expected.items():
            self.assertEqual(element.get(W + attr), str(value), (path, attr))

    def test_empty_portable_package(self):
        self.assertEqual(self.fmt["word_base"], "assets/word-report-base.docx")
        self.assertFalse(self.has_comments)
        allowed = {"[Content_Types].xml", "_rels/.rels", "word/_rels/document.xml.rels",
                   "word/document.xml", "word/styles.xml", "word/numbering.xml", "word/settings.xml"}
        for name, root in self.parts.items():
            if name not in allowed:
                self.assertRegex(name, r"^word/(header|footer)[0-9]+\.xml$")
            for link in root.iter():
                self.assertNotEqual(link.get("TargetMode"), "External")
            # The only text in a blank base is a PAGE field and its cached number.
            text = [part.strip() for part in root.itertext() if part.strip()]
            if name.startswith("word/footer"):
                self.assertEqual(text[:1], ["PAGE"], name)
                self.assertTrue(all(value.isdecimal() for value in text[1:]), name)
            else:
                self.assertFalse(text, name)

    def test_layout_and_body(self):
        self.check_attrs(self.section, "pgSz", w=11906, h=16838)
        self.check_attrs(self.section, "pgMar", left=1800, right=1800, top=1440, bottom=1440,
                         header=851, footer=850)
        self.check_attrs(self.section, "docGrid", type="lines", linePitch=326)
        normal = self.styles["Normal"]
        self.check_attrs(normal, "pPr/snapToGrid", val=1)
        self.check_attrs(normal, "pPr/spacing", lineRule="auto", line=360, before=0, after=0)
        self.check_attrs(normal, "pPr/ind", firstLineChars=200, firstLine=480)
        self.check_attrs(normal, "pPr/jc", val="both")
        self.check_attrs(normal, "rPr/sz", val=24)
        self.check_attrs(normal, "rPr/rFonts", eastAsia="宋体", ascii="Times New Roman", hAnsi="Times New Roman")
        self.check_attrs(normal, "rPr/color", val="000000")

    def test_subsection_and_body_flow(self):
        self.assertIs(self.fmt["pagination"]["subsection_page_break_before"], False)
        for key in ("allow_shared_pages", "allow_multi_page_subsections"):
            self.assertIs(self.fmt["pagination"][key], True)
        defaults = self.parts["word/styles.xml"].find(f"{W}docDefaults/{W}pPrDefault/{W}pPr")

        def enabled(key, flag):
            layers = []
            seen = set()
            while key:
                self.assertNotIn(key, seen)
                seen.add(key)
                style = self.styles[key]
                layers.append(style.find(W + "pPr"))
                base = style.find(W + "basedOn")
                key = base.get(W + "val") if base is not None else None
            for layer in layers + [defaults]:
                item = layer.find(W + flag) if layer is not None else None
                if item is not None:
                    return item.get(W + "val", "1") not in ("0", "off", "false")
            return False

        for key in ("Normal", "NoIndent", "Heading2", "Heading3", "Heading4"):
            self.assertFalse(enabled(key, "pageBreakBefore"), key)
            self.assertEqual(enabled(key, "keepNext"), key.startswith("Heading"), key)
            self.assertEqual(enabled(key, "keepLines"), key.startswith("Heading"), key)

    def test_heading_numbering_links(self):
        numbering = self.parts["word/numbering.xml"]
        for i, label in enumerate(("第%1章", "%1.%2", "%1.%2.%3", "%1.%2.%3.%4")):
            key = "Heading" + str(i + 1)
            style = self.styles[key]
            self.check_attrs(style, "rPr/rFonts", eastAsia="黑体")
            self.check_attrs(style, "rPr/sz", val=28 if i == 0 else 24)
            self.check_attrs(style, "pPr/spacing", before=480 if i < 2 else 240,
                             after=360 if i == 0 else 120, line=240)
            self.check_attrs(style, "pPr/outlineLvl", val=i)
            self.check_attrs(style, "pPr/numPr/ilvl", val=i)
            num = style.find(f"{W}pPr/{W}numPr/{W}numId").get(W + "val")
            num_def = numbering.find(f"{W}num[@{W}numId='{num}']/{W}abstractNumId").get(W + "val")
            level = numbering.find(f"{W}abstractNum[@{W}abstractNumId='{num_def}']/{W}lvl[@{W}ilvl='{i}']")
            self.check_attrs(level, "pStyle", val=key)
            self.assertEqual(level.find(W + "lvlText").get(W + "val"), label)
            self.check_attrs(level, "suff", val="space")

    def test_captions_and_table(self):
        self.assertEqual(self.fmt["caption_language"], "body_primary_language")
        self.assertEqual(self.fmt["caption_languages_per_item"], 1)
        for key in ("Caption", "TableHeading", "TableText"):
            self.check_attrs(self.styles[key], "rPr/sz", val=21)
            self.check_attrs(self.styles[key], "pPr/ind", firstLineChars=0)
        table = self.styles["ReportTable"]
        for edge in ("top", "bottom"):
            self.check_attrs(table, "tblPr/tblBorders/" + edge, val="single", sz=12)
        for edge in ("left", "right", "insideH", "insideV"):
            self.check_attrs(table, "tblPr/tblBorders/" + edge, val="nil")
        self.check_attrs(table, "tblStylePr", type="firstRow")
        self.check_attrs(table, "tblStylePr/tcPr/tcBorders/bottom", val="single", sz=8)

    def test_odd_even_headers_and_page_fields(self):
        self.assertIsNotNone(self.parts["word/settings.xml"].find(W + "evenAndOddHeaders"))
        links = {rel.get("Id"): rel.get("Target") for rel in self.parts["word/_rels/document.xml.rels"]}
        for kind in ("header", "footer"):
            refs = self.section.findall(W + kind + "Reference")
            self.assertEqual({ref.get(W + "type") for ref in refs}, {"default", "even"})
            for ref in refs:
                part = self.parts["word/" + links[ref.get(R + "id")]]
                self.check_attrs(part, "p/pPr/pStyle", val=kind.title())
                self.check_attrs(self.styles[kind.title()], "rPr/sz", val=18)
                if kind == "footer":
                    self.assertEqual(part.find(".//" + W + "instrText").text.strip(), "PAGE")


if __name__ == '__main__':
    unittest.main()
