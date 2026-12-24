"""Write ``main.docx`` from ``main.tex``, so the Word version has the same text and numbers.

    pip install python-docx pymupdf
    tectonic --keep-intermediates main.tex
    python paper/build_docx.py

It understands only the LaTeX that this paper uses and stops at anything else. Figures are
cut out of ``main.pdf``; the bibliography comes from ``main.bbl``.
"""

from __future__ import annotations

import argparse
import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
FONT = "Times New Roman"
COLUMN_INCHES = 3.5
ROMAN = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")
FIGURE_ALT = {
    "fig:architecture": "Diagram of the engine: a sample generator sends programs to the API, which stores them in the "
    "database and the priority queue. Workers take them from the queue, run each test in a fresh sandbox, and write "
    "results to the database, from which pass@k is computed. A recovery sweeper also updates the database.",
    "fig:load": "Line chart of false timeouts against 1 to 16 workers. The wall-clock limit rises to 100 percent, the "
    "CPU-time limit to about 65 percent, and confirmed timeouts stay at zero.",
}
MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def braces(text: str, start: int) -> tuple[str, int]:
    """Content of the group that opens at ``start``, and the position after it."""
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{" and text[index - 1] != "\\":
            depth += 1
        elif text[index] == "}" and text[index - 1] != "\\":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    raise ValueError(f"Unclosed group: {text[start:start + 60]}")


def argument(text: str, command: str) -> str:
    return braces(text, text.index(command + "{") + len(command))[0]


class Paper:
    def __init__(self, build: Path) -> None:
        macros = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{(.*)\}", (HERE / "generated" / "macros.tex").read_text("utf-8")))
        macros["sys"] = "CodeJudge"
        source = (HERE / "main.tex").read_text("utf-8")
        source = re.sub(r"(?<!\\)%.*", "", source)
        head, body = source.split("\\begin{document}")
        self.title = argument(body, "\\title")
        self.authors = argument(body, "\\author")
        body = re.sub(r"\\(\w+)(\{\})?", lambda m: macros[m[1]].replace("{,}", ",") if m[1] in macros else m[0], body)
        self.body = body[body.index("\\maketitle") + 10 : body.index("\\bibliographystyle")]
        bibliography = (build / "main.bbl").read_text("utf-8")
        entries = re.split(r"\\bibitem\{(\w+)\}", bibliography.split("\\end{thebibliography}")[0])[1:]
        self.references = [
            re.sub(r"\s+", " ", entry.replace("\\BIBentryALTinterwordspacing", "").replace("\\BIBentrySTDinterwordspacing", "")
                   .replace("\\hskip 1em plus 0.5em minus 0.4em\\relax", "").replace("\\newblock", "")).strip()
            for entry in entries[1::2]
        ]
        self.numbers = {key: index for index, key in enumerate(entries[::2], start=1)}
        self.labels = self.find_labels()
        self.pdf = pymupdf.open(build / "main.pdf")
        self.document = Document()
        self.setup()

    def find_labels(self) -> dict[str, str]:
        labels: dict[str, str] = {}
        section = subsection = figure = table = 0
        current = ""
        for match in re.finditer(r"\\(section|subsection)\{|\\begin\{(figure|table)\*?\}|\\label\{([^}]+)\}", self.body):
            if match[1] == "section":
                section, subsection = section + 1, 0
                current = ROMAN[section]
            elif match[1] == "subsection":
                subsection += 1
                current = f"{ROMAN[section]}-{chr(64 + subsection)}"
            elif match[2] == "figure":
                figure += 1
            elif match[2] == "table":
                table += 1
            elif match[3]:
                kind = match[3].split(":")[0]
                labels[match[3]] = {"fig": str(figure), "tab": ROMAN[table]}.get(kind, current)
        return labels

    # Styles and page layout

    def setup(self) -> None:
        styles = self.document.styles

        def style(name: str, size: float, *, base: str | None = None, **options: Any) -> Any:
            item = styles[name] if name in [s.name for s in styles] else styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            if base:
                item.base_style = styles[base]
            item.font.name, item.font.size = FONT, Pt(size)
            fonts = item.element.get_or_add_rPr().get_or_add_rFonts()
            for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                fonts.attrib.pop(qn(attribute), None)
            fonts.set(qn("w:eastAsia"), FONT)
            item.font.color.rgb = RGBColor(0, 0, 0)
            item.font.bold = options.get("bold", False)
            item.font.italic = options.get("italic", False)
            item.font.small_caps = options.get("small_caps", False)
            layout = item.paragraph_format
            layout.space_before, layout.space_after = Pt(options.get("before", 0)), Pt(options.get("after", 0))
            layout.line_spacing = 1.0
            layout.alignment = options.get("align", WD_ALIGN_PARAGRAPH.JUSTIFY)
            layout.first_line_indent = Inches(options.get("indent", 0))
            layout.keep_with_next = options.get("keep", False)
            return item

        center, left = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT
        style("Normal", 10)
        style("Body Text", 10, indent=0.17)
        style("Title", 24, align=center, after=10)
        borders = styles["Title"].element.pPr.find(qn("w:pBdr"))
        if borders is not None:
            styles["Title"].element.pPr.remove(borders)
        style("Author", 11, base="Normal", align=center)
        style("Affiliation", 10, base="Normal", align=center)
        style("Abstract", 9, base="Normal", bold=True, indent=0.17, after=4)
        style("Heading 1", 10, small_caps=True, align=center, before=9, after=4, keep=True)
        style("Heading 2", 10, italic=True, align=left, before=6, after=3, keep=True)
        style("Table Caption", 8, base="Normal", align=center, before=8, after=4, keep=True)
        style("Figure Caption", 8, base="Normal", before=3, after=8)
        style("Table Text", 8, base="Normal", align=left)
        style("List Bullet", 10)
        style("Reference", 8, base="Normal", after=1)

        numbering = self.document.part.numbering_part.element
        definitions = {
            90: [("upperRoman", "%1.", "Heading1", 0, 0), ("upperLetter", "%2.", "Heading2", 0, 0)],
            91: [("decimal", "[%1]", None, 360, 360)],
            92: [("bullet", "\u2022", None, 360, 200)],
        }
        for number, levels in definitions.items():
            xml = "".join(
                f'<w:lvl w:ilvl="{index}"><w:start w:val="1"/><w:numFmt w:val="{kind}"/>'
                + (f'<w:pStyle w:val="{linked}"/>' if linked else "")
                + f'<w:suff w:val="{"space" if linked else "tab"}"/><w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/>'
                f'<w:pPr><w:ind w:left="{indent}" w:hanging="{hanging}"/></w:pPr></w:lvl>'
                for index, (kind, text, linked, indent, hanging) in enumerate(levels)
            )
            abstract = parse_xml(
                f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{number}"><w:multiLevelType w:val="multilevel"/>{xml}</w:abstractNum>'
            )
            numbering.insert(0, abstract)
            numbering.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{number}"><w:abstractNumId w:val="{number}"/></w:num>'))
        for name, number, level in (("Heading 1", 90, 0), ("Heading 2", 90, 1), ("Reference", 91, 0), ("List Bullet", 92, 0)):
            properties = styles[name].element.get_or_add_pPr()
            for old in properties.findall(qn("w:numPr")):
                properties.remove(old)
            self.number(properties, number, level)
            if number in (91, 92):
                # The style's own indent would override the one of the numbering level.
                styles[name].paragraph_format.left_indent = Pt(18)
                styles[name].paragraph_format.first_line_indent = Pt(-18 if number == 91 else -10)

        self.page(self.document.sections[0], columns=1)
        # python-docx's template leaves out this required attribute.
        self.document.settings.element.find(qn("w:zoom")).set(qn("w:percent"), "100")
        core = self.document.core_properties
        core.title = self.title
        core.author = ", ".join(re.findall(r"\\IEEEauthorblockN\{([^}]*)\}", self.authors))
        core.comments = ""
        core.created = core.modified = datetime.now(timezone.utc)

    @staticmethod
    def number(properties: Any, number: int, level: int) -> None:
        item = properties.get_or_add_numPr()
        item.get_or_add_ilvl().val = level
        item.get_or_add_numId().val = number

    @staticmethod
    def page(section: Any, columns: int) -> None:
        section.page_width, section.page_height = Inches(8.5), Inches(11)
        section.top_margin, section.bottom_margin = Inches(0.75), Inches(1)
        section.left_margin = section.right_margin = Inches(0.625)
        setting = section._sectPr.find(qn("w:cols"))
        if setting is None:
            setting = OxmlElement("w:cols")
            section._sectPr.append(setting)
        setting.set(qn("w:num"), str(columns))
        setting.set(qn("w:space"), "360")

    # Text

    def cite(self, keys: str) -> str:
        numbers = sorted(self.numbers[key.strip()] for key in keys.split(","))
        groups: list[list[int]] = []
        for number in numbers:
            if groups and number == groups[-1][-1] + 1:
                groups[-1].append(number)
            else:
                groups.append([number])
        parts = [f"[{g[0]}]\u2013[{g[-1]}]" if len(g) > 2 else ", ".join(f"[{n}]" for n in g) for g in groups]
        return ", ".join(parts)

    def runs(self, paragraph: Any, text: str, **format: Any) -> None:
        """Add LaTeX text to a paragraph."""

        def add(value: str, **extra: Any) -> None:
            if not value:
                return
            run = paragraph.add_run(value)
            for name, setting in {**format, **extra}.items():
                if name == "mono":
                    run.font.name = "Courier New"
                else:
                    setattr(run.font, name, setting)

        def plain(value: str) -> str:
            for old, new in (
                ("``", "\u201c"), ("''", "\u201d"), ("---", "\u2014"), ("--", "\u2013"), ("'", "\u2019"),
                ("\\,", "\u00a0"), ("~", "\u00a0"), ("\\%", "%"), ("\\ ", " "), ("\\_", "_"), ("\\&", "&"), ("{}", ""),
            ):
                value = value.replace(old, new)
            for accent, letter, new in (("'", "c", "\u0107"), ("v", "s", "\u0161"), ('"', "o", "\u00f6")):
                value = value.replace(f"{{\\{accent}{letter}}}", new).replace(f"\\{accent}{{{letter}}}", new)
            value = re.sub(r"[{}]", "", value)
            if "\\" in value:
                raise ValueError(f"Unknown LaTeX: {value}")
            return value

        text = re.sub(r"\s+", " ", text)
        # Accents contain characters that the patterns below would misread.
        text = text.replace("\\'{c}", "\u0107").replace("{\\'c}", "\u0107").replace('\\"{o}', "\u00f6").replace('{\\"o}', "\u00f6")
        position = 0
        for match in re.finditer(r"\\(textbf|emph|textit|texttt|cite|ref|label|url)(?=\{)|\$([^$]*)\$", text):
            if match.start() < position:
                continue
            add(plain(text[position : match.start()]))
            if match[1] is None:
                math = match[2].replace("\\pm", "\u00b1")
                for part in re.findall(r"[a-zA-Z]+|[^a-zA-Z]+", math):
                    add(part, **({"italic": True} if part.isalpha() else {}))
                position = match.end()
                continue
            content, position = braces(text, match.end())
            if match[1] == "textbf":
                self.runs(paragraph, content, **{**format, "bold": True})
            elif match[1] in ("emph", "textit"):
                self.runs(paragraph, content, **{**format, "italic": True})
            elif match[1] == "texttt":
                add(plain(content), mono=True)
            elif match[1] == "cite":
                add(self.cite(content))
            elif match[1] == "ref":
                add(self.labels[content])
            elif match[1] == "url":
                add(content)
        add(plain(text[position:]))

    def paragraph(self, text: str, style: str, **format: Any) -> Any:
        item = self.document.add_paragraph(style=style)
        self.runs(item, text.strip(), **format)
        return item

    def caption(self, kind: str, label: str, text: str) -> None:
        item = self.document.add_paragraph(style=f"{kind} Caption")
        number = self.labels[label]
        item.add_run("TABLE " if kind == "Table" else "Fig. ")
        field = parse_xml(
            f'<w:fldSimple {nsdecls("w")} w:instr=" SEQ {kind} \\* {"ROMAN" if kind == "Table" else "ARABIC"} ">'
            f"<w:r><w:t>{number}</w:t></w:r></w:fldSimple>"
        )
        item._p.append(field)
        if kind == "Table":
            item.add_run().add_break()
            self.runs(item, text, small_caps=True)
        else:
            self.runs(item, ".\u2002" + text)

    # Blocks

    def front(self) -> None:
        self.paragraph(self.title, "Title")
        blocks = self.authors.split("\\and")
        table = self.document.add_table(rows=1, cols=len(blocks))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for cell, block in zip(table.rows[0].cells, blocks):
            cell.paragraphs[0].style = self.document.styles["Author"]
            self.runs(cell.paragraphs[0], argument(block, "\\IEEEauthorblockN"))
            for line in argument(block, "\\IEEEauthorblockA").split("\\\\"):
                self.runs(cell.add_paragraph(style="Affiliation"), line.strip())
        self.document.add_paragraph(style="Affiliation")
        self.page(self.document.add_section(WD_SECTION.CONTINUOUS), columns=2)

    def equation(self, number: int) -> None:
        def text(value: str, plain: bool = False) -> str:
            properties = '<m:rPr><m:nor/></m:rPr>' if plain else ""
            return (
                f'<m:r>{properties}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'
                f'<m:t xml:space="preserve">{value}</m:t></m:r>'
            )

        def binomial(top: str, bottom: str) -> str:
            return (
                '<m:d><m:e><m:f><m:fPr><m:type m:val="noBar"/></m:fPr>'
                f"<m:num>{text(top)}</m:num><m:den>{text(bottom)}</m:den></m:f></m:e></m:d>"
            )

        item = self.document.add_paragraph(style="Normal")
        item.paragraph_format.space_before = item.paragraph_format.space_after = Pt(5)
        stops = item.paragraph_format.tab_stops
        stops.add_tab_stop(Inches(COLUMN_INCHES / 2), WD_TAB_ALIGNMENT.CENTER)
        stops.add_tab_stop(Inches(COLUMN_INCHES), WD_TAB_ALIGNMENT.RIGHT)
        item.add_run("\t")
        equals, wrong = " = 1 \u2212 ", "n \u2212 c"
        item._p.append(
            parse_xml(
                f'<m:oMath xmlns:m="{MATH}" {nsdecls("w")}>{text("pass@", True)}{text("k")}{text(equals)}'
                f'{binomial(wrong, "k")}{text(" / ")}{binomial("n", "k")}{text(",")}</m:oMath>'
            )
        )
        item.add_run(f"\t({number})")

    def figure(self, block: str) -> None:
        label = argument(block, "\\label")
        number = self.labels[label]
        for page in self.pdf:
            hits = [pymupdf.Rect(b[:4]) for b in page.get_text("blocks") if b[4].startswith(f"Fig. {number}.")]
            if hits:
                break
        else:
            raise ValueError(f"Fig. {number} is not in the PDF")
        # Figures float to the top of a column, so everything above the caption belongs to them.
        left = 48 if hits[0].x0 < 300 else 310
        zone = pymupdf.Rect(left, 40, left + 256, hits[0].y0 - 2)
        parts = [pymupdf.Rect(d["rect"]) for d in page.get_drawings()] + [pymupdf.Rect(b[:4]) for b in page.get_text("blocks")]
        area = pymupdf.Rect()
        for part in parts:
            if zone.contains(part):
                area |= part
        area = area + (-3, -3, 3, 3)
        image = page.get_pixmap(clip=area, dpi=400).tobytes("png")
        item = self.document.add_paragraph(style="Normal")
        item.alignment = WD_ALIGN_PARAGRAPH.CENTER
        item.paragraph_format.keep_with_next = True
        item.paragraph_format.space_before = Pt(6)
        width = min(area.width / 72, COLUMN_INCHES)
        shape = item.add_run().add_picture(io.BytesIO(image), width=Inches(width))
        shape._inline.docPr.set("descr", FIGURE_ALT[label])
        self.caption("Figure", label, argument(block, "\\caption"))

    def table(self, block: str) -> None:
        label = argument(block, "\\label")
        self.caption("Table", label, argument(block, "\\caption"))
        inner = block[block.index("\\toprule") + 8 : block.index("\\bottomrule")]
        header, rows = inner.split("\\midrule")
        rows = (HERE / "generated" / f"{argument(rows, chr(92) + 'rows')}.tex").read_text("utf-8")
        spec = re.search(r"\\begin\{tabular\}\{@\{\}(\w+)@\{\}\}", block)
        assert spec is not None
        aligns = spec[1]

        def split(source: str) -> list[list[str]]:
            source = re.sub(r"\\cmidrule(\(\w+\))?\{[\d-]+\}", "", source)
            return [[cell.strip() for cell in re.split(r"(?<!\\)&", line)] for line in source.split("\\\\") if line.strip()]

        head, data = split(header), split(rows)
        table = self.document.add_table(rows=0, cols=len(aligns))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        longest = [0.0] * len(aligns)
        spans: list[tuple[int, int, float]] = []

        def length(value: str) -> float:
            return max(pymupdf.get_text_length(line.replace("\u00b1", "+"), fontname="tiro", fontsize=8) for line in value.split("\n"))

        for index, line in enumerate([*head, *data]):
            row = table.add_row()
            properties = row._tr.get_or_add_trPr()
            properties.append(OxmlElement("w:cantSplit"))
            if index < len(head):
                properties.append(OxmlElement("w:tblHeader"))
            column = 0
            for value in line:
                span = re.match(r"\\multicolumn\{(\d)\}\{c\}", value)
                width = int(span[1]) if span else 1
                cell = row.cells[column]
                if span:
                    cell = cell.merge(row.cells[column + width - 1])
                    value = braces(value, span.end())[0]
                    self.border(cell, bottom=4)
                item = cell.paragraphs[0]
                item.style = self.document.styles["Table Text"]
                item.alignment = (
                    WD_ALIGN_PARAGRAPH.CENTER if span
                    else WD_ALIGN_PARAGRAPH.RIGHT if aligns[column] == "r" else WD_ALIGN_PARAGRAPH.LEFT
                )
                item.paragraph_format.keep_with_next = index < len(head) + len(data) - 1
                # An interval goes below its value, or the table would not fit into a column.
                value, _, bounds = value.partition(" [")
                self.runs(item, value)
                if bounds:
                    item.add_run().add_break()
                    item.add_run("[" + bounds)
                if span:
                    spans.append((column, column + width, length(item.text)))
                else:
                    longest[column] = max(longest[column], length(item.text))
                column += width
            for cell in row.cells:
                self.border(cell, top=8 if index == 0 else 4 if index == len(head) else 0, bottom=8 if index == len(head) + len(data) - 1 else 0)
        # Every column fits its longest entry, and the space that is left is shared equally.
        padding, available = 5.0, COLUMN_INCHES * 72
        needed = [size + padding for size in longest]
        for start, end, size in spans:
            missing = max(0.0, size + padding - sum(needed[start:end]))
            needed[start:end] = [size_ + missing / (end - start) for size_ in needed[start:end]]
        if sum(needed) > available:
            scale = (available - padding * len(needed)) / (sum(needed) - padding * len(needed))
            size = Pt(max(7, int(8 * scale * 2) / 2))
            for run in (run for row in table.rows for cell in row.cells for item in cell.paragraphs for run in item.runs):
                run.font.size = size
            needed = [(value - padding) * size.pt / 8 + padding for value in needed]
        spare = (available - sum(needed)) / len(needed)
        table.autofit = False
        widths = [Pt(value + spare) for value in needed]
        for index, width in enumerate(widths):
            table.columns[index].width = width
        for row in table.rows:
            for cell in row._tr.tc_lst:
                cell.width = Pt(sum(width.pt for width in widths[cell.grid_offset : cell.grid_offset + cell.grid_span]))
        margins = parse_xml(
            f'<w:tblCellMar {nsdecls("w")}><w:left w:w="40" w:type="dxa"/><w:right w:w="40" w:type="dxa"/></w:tblCellMar>'
        )
        look = table._tbl.tblPr.find(qn("w:tblLook"))
        table._tbl.tblPr.append(margins) if look is None else look.addprevious(margins)
        self.document.add_paragraph(style="Normal").paragraph_format.line_spacing = Pt(6)

    @staticmethod
    def border(cell: Any, **sides: int) -> None:
        properties = cell._tc.get_or_add_tcPr()
        borders = properties.find(qn("w:tcBorders"))
        if borders is None:
            borders = OxmlElement("w:tcBorders")
            properties.append(borders)
        for side in ("top", "bottom"):
            if sides.get(side):
                old = borders.find(qn(f"w:{side}"))
                if old is not None:
                    borders.remove(old)
                line = parse_xml(f'<w:{side} {nsdecls("w")} w:val="single" w:sz="{sides[side]}" w:space="0" w:color="000000"/>')
                borders.insert(0, line) if side == "top" else borders.append(line)

    def convert(self) -> None:
        self.front()
        pattern = re.compile(
            r"\\begin\{(abstract|IEEEkeywords|itemize|figure|table|equation)(\*?)\}(.*?)\\end\{\1\2\}"
            r"|\\(section|subsection)(\*?)(?=\{)",
            re.S,
        )
        position, continued = 0, False
        while True:
            match = pattern.search(self.body, position)
            text = self.body[position : match.start() if match else len(self.body)]
            text = re.sub(r"\\label\{[^}]*\}", "", text)
            for index, part in enumerate(re.split(r"\n\s*\n", text)):
                if part.strip():
                    item = self.paragraph(part, "Body Text")
                    if continued and index == 0:
                        item.paragraph_format.first_line_indent = Pt(0)
            continued = False
            if match is None:
                break
            position = match.end()
            kind, content = match[1], match[3]
            if match[4]:
                title, position = braces(self.body, match.end())
                item = self.paragraph(title, "Heading 1" if match[4] == "section" else "Heading 2")
                if match[5]:
                    self.number(item._p.get_or_add_pPr(), 0, 0)
            elif kind in ("abstract", "IEEEkeywords"):
                item = self.document.add_paragraph(style="Abstract")
                self.runs(item, "Abstract---" if kind == "abstract" else "Index Terms---", italic=True)
                self.runs(item, content.strip())
            elif kind == "itemize":
                for entry in content.split("\\item")[1:]:
                    self.paragraph(entry, "List Bullet")
            elif kind == "equation":
                self.equation(1)
                continued = True
            elif kind == "figure":
                self.figure(content)
            else:
                self.table(content)
        heading = self.paragraph("References", "Heading 1")
        self.number(heading._p.get_or_add_pPr(), 0, 0)
        for reference in self.references:
            self.paragraph(reference, "Reference")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--build", type=Path, default=HERE, help="Folder with main.pdf and main.bbl")
    args = parser.parse_args()
    paper = Paper(args.build)
    paper.convert()
    paper.document.save(HERE / "main.docx")


if __name__ == "__main__":
    main()
