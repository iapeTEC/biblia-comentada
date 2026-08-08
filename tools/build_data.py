#!/usr/bin/env python3
"""Build the static data used by Bíblia Comentada.

The script combines the verse text from Bíblia Livre with the commentary extracted
from volume 5 of the Seventh-day Adventist Bible Commentary.  It intentionally uses
the PDF's font information to retain headings, emphasis and paragraph boundaries.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PDF = PROJECT_DIR.parent / "Vol 5 - Mateus a João .pdf"
DEFAULT_BIBLE_DIR = PROJECT_DIR / "vendor" / "biblia-livre"
DEFAULT_OUTPUT_DIR = PROJECT_DIR / "data"
DEFAULT_ASSET_DIR = PROJECT_DIR / "assets" / "images"

BOOKS = [
    {
        "id": "mateus",
        "name": "Mateus",
        "english": "MATTHEW",
        "abbrev": "Mt",
        "bible": "MAT.json",
        "chapters": 28,
    },
    {
        "id": "marcos",
        "name": "Marcos",
        "english": "MARK",
        "abbrev": "Mc",
        "bible": "MRK.json",
        "chapters": 16,
    },
    {
        "id": "lucas",
        "name": "Lucas",
        "english": "LUKE",
        "abbrev": "Lc",
        "bible": "LUK.json",
        "chapters": 24,
    },
    {
        "id": "joao",
        "name": "João",
        "english": "JOHN",
        "abbrev": "Jo",
        "bible": "JHN.json",
        "chapters": 21,
    },
]

IMAGE_SPECS = [
    {
        "page": 258,
        "file": "portico-real.webp",
        "book": "mateus",
        "chapter": None,
        "verses": [],
        "caption": "Royal Stoa — Pórtico Real do templo de Herodes",
        "alt": "Reconstrução do Pórtico Real do templo de Herodes",
    },
    {
        "page": 261,
        "file": "mundo-romano.webp",
        "book": "mateus",
        "chapter": None,
        "verses": [],
        "caption": "The Roman World at the Birth of Jesus",
        "alt": "Mapa do mundo romano na época do nascimento de Jesus",
    },
    {
        "page": 278,
        "file": "palestina-herodes.webp",
        "book": "mateus",
        "chapter": 2,
        "verses": [1],
        "caption": "Palestine Under Herod the Great",
        "alt": "Mapa da Palestina sob Herodes, o Grande",
    },
    {
        "page": 316,
        "file": "palestina-ministerio-jesus.webp",
        "book": "mateus",
        "chapter": 5,
        "verses": [1],
        "caption": "Palestine During the Ministry of Jesus",
        "alt": "Mapa da Palestina durante o ministério de Jesus",
    },
    {
        "page": 562,
        "file": "jerusalem-tempo-de-cristo.webp",
        "book": "mateus",
        "chapter": 27,
        "verses": [18],
        "caption": "Jerusalem in the Time of Christ",
        "alt": "Mapa de Jerusalém no tempo de Cristo",
    },
]

SECTION_RE = re.compile(
    r"^(?:ADDITIONAL NOTES? ON CHAPTER \d+|ELLEN G\. WHITE COMMENTS)\s*$",
    re.IGNORECASE,
)
CHAPTER_RE = re.compile(r"^CHAPTER\s+(\d+)\s*$", re.IGNORECASE)
VERSE_MARKER_RE = re.compile(
    r"^(?P<refs>\d+(?:\s*[\u2013\u2014-]\s*\d+)?(?:\s*,\s*\d+)*)\.\s*"
)


@dataclass
class Fragment:
    top: int
    left: int
    height: int
    text: str
    bold: bool
    italic: bool

    @property
    def baseline(self) -> int:
        return self.top + self.height


@dataclass
class Line:
    page: int
    fragments: list[Fragment] = field(default_factory=list)

    @property
    def top(self) -> int:
        return min(fragment.top for fragment in self.fragments)

    @property
    def baseline(self) -> int:
        values = sorted(fragment.baseline for fragment in self.fragments)
        return values[len(values) // 2]

    @property
    def left(self) -> int:
        return min(fragment.left for fragment in self.fragments)

    @property
    def plain(self) -> str:
        values: list[str] = []
        previous: Fragment | None = None
        for fragment in sorted(self.fragments, key=lambda item: item.left):
            if previous is not None and needs_fragment_gap(previous, fragment):
                values.append(" ")
            values.append(fragment.text)
            previous = fragment
        return clean_text("".join(values))

    @property
    def starts_bold_italic(self) -> bool:
        for fragment in sorted(self.fragments, key=lambda item: item.left):
            if fragment.text.strip():
                return fragment.bold and fragment.italic
        return False

    def as_html(self) -> str:
        chunks: list[str] = []
        previous: Fragment | None = None
        for fragment in sorted(self.fragments, key=lambda item: item.left):
            if previous is not None and needs_fragment_gap(previous, fragment):
                chunks.append(" ")
            value = html.escape(fragment.text, quote=False)
            if fragment.bold:
                value = f"<strong>{value}</strong>"
            if fragment.italic:
                value = f"<em>{value}</em>"
            chunks.append(value)
            previous = fragment
        return re.sub(r"\s+", " ", "".join(chunks)).strip()


@dataclass
class Paragraph:
    lines: list[Line] = field(default_factory=list)

    @property
    def page_start(self) -> int:
        return self.lines[0].page

    @property
    def page_end(self) -> int:
        return self.lines[-1].page

    @property
    def plain(self) -> str:
        return join_line_text(line.plain for line in self.lines)

    @property
    def starts_bold_italic(self) -> bool:
        return self.lines[0].starts_bold_italic

    def as_html(self) -> str:
        return join_line_html(self.lines)


def clean_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value)
    value = value.replace("\u00ad", "").replace("\ufeff", "")
    value = re.sub(r"[\t\r\n ]+", " ", value)
    value = re.sub(r"(?<=[,;])(?=[A-Za-zÀ-ÿ])", " ", value)
    return value.strip()


def needs_fragment_gap(previous: Fragment, current: Fragment) -> bool:
    previous_text = previous.text
    current_text = current.text
    if not previous_text or not current_text:
        return False
    if previous_text[-1].isspace() or current_text[0].isspace():
        return False
    if current_text[0] in ".,;:!?)]}":
        return False
    style_changed = previous.bold != current.bold or previous.italic != current.italic
    return style_changed and previous_text.rstrip().endswith((".", "?", "!", ":", ";"))


def join_line_text(values: Iterable[str]) -> str:
    result = ""
    for value in values:
        value = clean_text(value)
        if not value:
            continue
        separator = ""
        if result and not result.endswith(("-", "\u2013", "\u2014", "/")):
            separator = " "
        result += separator + value
    return clean_text(result)


def join_line_html(lines: Iterable[Line]) -> str:
    result = ""
    previous_plain = ""
    for line in lines:
        value = line.as_html()
        if not value:
            continue
        separator = ""
        if result and not previous_plain.endswith(("-", "\u2013", "\u2014", "/")):
            separator = " "
        result += separator + value
        previous_plain = line.plain
    return re.sub(r"\s+", " ", result).strip()


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def make_xml(pdf_path: Path, xml_path: Path) -> None:
    print(f"Extraindo texto e estilos de {pdf_path.name}...")
    run(
        [
            "pdftohtml",
            "-f",
            "258",
            "-l",
            "1110",
            "-xml",
            "-hidden",
            "-nodrm",
            "-i",
            str(pdf_path),
            str(xml_path),
        ]
    )


def parse_xml(xml_path: Path) -> list[Line]:
    root = ET.parse(xml_path).getroot()
    fonts: dict[str, str] = {}
    lines: list[Line] = []

    for page_element in root.findall("page"):
        page_number = int(page_element.attrib["number"])
        for font in page_element.findall("fontspec"):
            fonts[font.attrib["id"]] = font.attrib.get("family", "")

        page_lines: list[Line] = []
        for element in page_element.findall("text"):
            top = int(element.attrib.get("top", "0"))
            if top > 1105:
                continue
            text_value = "".join(element.itertext())
            if not text_value or not text_value.strip():
                continue
            family = fonts.get(element.attrib.get("font", ""), "")
            fragment = Fragment(
                top=top,
                left=int(element.attrib.get("left", "0")),
                height=int(element.attrib.get("height", "0")),
                text=text_value,
                bold=(element.find(".//b") is not None or "Bold" in family),
                italic=(element.find(".//i") is not None or "Italic" in family),
            )

            if page_lines:
                current = page_lines[-1]
                same_line = (
                    abs(fragment.baseline - current.baseline) <= 6
                    or abs(fragment.top - current.top) <= 7
                )
                if same_line:
                    current.fragments.append(fragment)
                    continue
            page_lines.append(Line(page=page_number, fragments=[fragment]))

        footnote_start = next(
            (
                index
                for index, line in enumerate(page_lines)
                if "Nichol, F. D. (1978)." in line.plain
            ),
            None,
        )
        if footnote_start is not None:
            page_lines = page_lines[:footnote_start]

        lines.extend(page_lines)

    return lines


def is_centered_heading(line: Line) -> bool:
    plain = line.plain
    letters = re.sub(r"[^A-Za-z]", "", plain)
    return bool(letters) and plain == plain.upper() and line.left > 220


def should_start_paragraph(previous: Line, current: Line) -> bool:
    if CHAPTER_RE.match(previous.plain) or SECTION_RE.match(previous.plain):
        return True
    if is_centered_heading(previous):
        return True
    if CHAPTER_RE.match(current.plain) or SECTION_RE.match(current.plain):
        return True
    if is_centered_heading(current):
        return True
    if current.left >= 150:
        return True
    if current.page == previous.page and current.baseline - previous.baseline > 31:
        return True
    return False


def lines_to_paragraphs(lines: list[Line]) -> list[Paragraph]:
    paragraphs: list[Paragraph] = []
    current: Paragraph | None = None

    for line in lines:
        plain = line.plain
        if not plain or re.fullmatch(r"\d+", plain):
            continue
        if current is None or should_start_paragraph(current.lines[-1], line):
            current = Paragraph(lines=[line])
            paragraphs.append(current)
        else:
            current.lines.append(line)

    return [paragraph for paragraph in paragraphs if paragraph.plain]


def paragraph_html(paragraphs: Iterable[Paragraph]) -> str:
    output: list[str] = []
    for paragraph in paragraphs:
        plain = paragraph.plain
        if is_section_title(plain):
            output.append(f"<h3>{html.escape(title_case_section(plain))}</h3>")
        elif plain.upper().startswith("NOTE ") and len(plain) < 80:
            output.append(f"<h4>{paragraph.as_html()}</h4>")
        else:
            output.append(f"<p>{paragraph.as_html()}</p>")
    return "".join(output)


def is_section_title(value: str) -> bool:
    return bool(SECTION_RE.match(value))


def title_case_section(value: str) -> str:
    if value.upper() == "ELLEN G. WHITE COMMENTS":
        return "Comentários de Ellen G. White"
    match = re.search(r"CHAPTER\s+(\d+)", value, re.IGNORECASE)
    if match:
        return f"Notas adicionais sobre o capítulo {match.group(1)}"
    return value.title()


def expand_references(reference: str, maximum: int) -> list[int]:
    values: list[int] = []
    for part in reference.split(","):
        part = part.strip()
        range_match = re.fullmatch(r"(\d+)\s*[\u2013\u2014-]\s*(\d+)", part)
        if range_match:
            start, end = (int(value) for value in range_match.groups())
            values.extend(range(start, end + 1))
        elif part.isdigit():
            values.append(int(part))
    return sorted({value for value in values if 1 <= value <= maximum})


def clean_summary(summary: str, maximum_verse: int) -> str:
    def repair_number(match: re.Match[str]) -> str:
        value = match.group(0)
        number = int(value)
        shortened = int(value[:-1]) if len(value) > 1 else number
        if number > maximum_verse and shortened <= maximum_verse:
            return str(shortened)
        return value

    return re.sub(r"\b\d{2,3}\b", repair_number, summary)


def split_book_lines(all_lines: list[Line]) -> dict[str, list[Line]]:
    starts: list[tuple[int, dict]] = []
    for index, line in enumerate(all_lines):
        for book in BOOKS:
            expected = f"The Gospel According to ST. {book['english']}"
            if clean_text(line.plain).lower() == expected.lower():
                starts.append((index, book))
                break

    unique_starts: list[tuple[int, dict]] = []
    seen: set[str] = set()
    for item in starts:
        if item[1]["id"] not in seen:
            unique_starts.append(item)
            seen.add(item[1]["id"])

    if len(unique_starts) != len(BOOKS):
        found = [item[1]["id"] for item in unique_starts]
        raise RuntimeError(f"Não foi possível localizar todos os livros no PDF: {found}")

    result: dict[str, list[Line]] = {}
    for position, (start, book) in enumerate(unique_starts):
        end = unique_starts[position + 1][0] if position + 1 < len(unique_starts) else len(all_lines)
        result[book["id"]] = all_lines[start + 1 : end]
    return result


def split_chapters(book: dict, lines: list[Line]) -> tuple[list[Line], dict[int, list[Line]]]:
    starts: list[tuple[int, int]] = []
    for index, line in enumerate(lines):
        match = CHAPTER_RE.match(line.plain)
        if match:
            chapter_number = int(match.group(1))
            if 1 <= chapter_number <= book["chapters"]:
                starts.append((index, chapter_number))

    ordered: list[tuple[int, int]] = []
    expected = 1
    for item in starts:
        if item[1] == expected:
            ordered.append(item)
            expected += 1
    if len(ordered) != book["chapters"]:
        raise RuntimeError(
            f"{book['name']}: esperados {book['chapters']} capítulos; encontrados {len(ordered)}"
        )

    introduction = lines[: ordered[0][0]]
    chapters: dict[int, list[Line]] = {}
    for position, (start, number) in enumerate(ordered):
        end = ordered[position + 1][0] if position + 1 < len(ordered) else len(lines)
        chapters[number] = lines[start + 1 : end]
    return introduction, chapters


def intro_data(book: dict, lines: list[Line]) -> dict:
    paragraphs = lines_to_paragraphs(lines)
    while paragraphs and paragraphs[0].plain.upper() == "INTRODUCTION":
        paragraphs.pop(0)

    images = [
        public_image(spec)
        for spec in IMAGE_SPECS
        if spec["book"] == book["id"] and spec["chapter"] is None
    ]
    pages = [line.page for line in lines]
    return {
        "book": {key: book[key] for key in ("id", "name", "abbrev")},
        "title": f"Introdução a {book['name']}",
        "commentaryLanguage": "en",
        "html": paragraph_html(paragraphs),
        "images": images,
        "sourcePages": [min(pages), max(pages)] if pages else [],
    }


def parse_chapter(book: dict, chapter_number: int, lines: list[Line], bible_chapter: dict) -> tuple[dict, list[str]]:
    paragraphs = lines_to_paragraphs(lines)
    image_titles = {
        clean_text(spec["caption"]).lower()
        for spec in IMAGE_SPECS
        if spec["book"] == book["id"] and spec["chapter"] == chapter_number
    }
    paragraphs = [paragraph for paragraph in paragraphs if paragraph.plain.lower() not in image_titles]
    maximum_verse = len(bible_chapter["verses"])
    warnings: list[str] = []
    summary: list[Paragraph] = []
    comments: list[dict] = []
    extras: list[dict] = []
    current_comment: dict | None = None
    current_extra: dict | None = None
    commentary_started = False

    def flush_comment() -> None:
        nonlocal current_comment
        if current_comment is None:
            return
        paragraphs_for_comment = current_comment.pop("paragraphs")
        current_comment["html"] = paragraph_html(paragraphs_for_comment)
        current_comment["sourcePages"] = [
            min(item.page_start for item in paragraphs_for_comment),
            max(item.page_end for item in paragraphs_for_comment),
        ]
        comments.append(current_comment)
        current_comment = None

    def flush_extra() -> None:
        nonlocal current_extra
        if current_extra is None:
            return
        items = current_extra.pop("paragraphs")
        current_extra["html"] = paragraph_html(items)
        current_extra["sourcePages"] = [
            min(item.page_start for item in items),
            max(item.page_end for item in items),
        ] if items else []
        extras.append(current_extra)
        current_extra = None

    for paragraph in paragraphs:
        plain = paragraph.plain
        if is_section_title(plain):
            flush_comment()
            flush_extra()
            commentary_started = True
            current_extra = {
                "id": "ellen-white" if plain.upper() == "ELLEN G. WHITE COMMENTS" else "notas-adicionais",
                "title": title_case_section(plain),
                "paragraphs": [],
            }
            continue

        if current_extra is not None:
            current_extra["paragraphs"].append(paragraph)
            continue

        marker = VERSE_MARKER_RE.match(plain) if paragraph.starts_bold_italic else None
        if marker:
            verses = expand_references(marker.group("refs"), maximum_verse)
            if verses:
                commentary_started = True
                flush_comment()
                current_comment = {
                    "id": f"{book['abbrev'].lower()}-{chapter_number}-{len(comments) + 1}",
                    "label": marker.group("refs").replace("-", "–"),
                    "verses": verses,
                    "paragraphs": [paragraph],
                }
                continue
            warnings.append(f"Marcador fora da faixa na página {paragraph.page_start}: {plain[:70]}")

        if current_comment is not None:
            current_comment["paragraphs"].append(paragraph)
        elif not commentary_started:
            summary.append(paragraph)
        else:
            warnings.append(f"Parágrafo sem seção na página {paragraph.page_start}: {plain[:70]}")

    flush_comment()
    flush_extra()

    summary_value = clean_summary(join_line_text(item.plain for item in summary), maximum_verse)
    images = [
        public_image(spec)
        for spec in IMAGE_SPECS
        if spec["book"] == book["id"] and spec["chapter"] == chapter_number
    ]

    pages = [line.page for line in lines]
    data = {
        "book": {key: book[key] for key in ("id", "name", "abbrev")},
        "chapter": chapter_number,
        "summary": summary_value,
        "verses": [
            {"number": verse["number"], "text": clean_text(verse["text"])}
            for verse in bible_chapter["verses"]
        ],
        "comments": comments,
        "extras": extras,
        "images": images,
        "source": {
            "commentary": "Seventh-day Adventist Bible Commentary, vol. 5",
            "commentaryLanguage": "en",
            "bible": "Bíblia Livre",
            "pdfPages": [min(pages), max(pages)] if pages else [],
        },
    }
    return data, warnings


def public_image(spec: dict) -> dict:
    return {
        "src": f"assets/images/{spec['file']}",
        "caption": spec["caption"],
        "alt": spec["alt"],
        "verses": spec["verses"],
        "sourcePage": spec["page"],
    }


def write_json(path: Path, value: object, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    else:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
    path.write_text(text, encoding="utf-8")


def extract_images(pdf_path: Path, asset_dir: Path) -> None:
    asset_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="biblia-images-") as temp_name:
        temp_dir = Path(temp_name)
        for spec in IMAGE_SPECS:
            prefix = temp_dir / f"page-{spec['page']}"
            run(
                [
                    "pdfimages",
                    "-f",
                    str(spec["page"]),
                    "-l",
                    str(spec["page"]),
                    "-j",
                    str(pdf_path),
                    str(prefix),
                ]
            )
            candidates = [path for path in temp_dir.glob(f"page-{spec['page']}*") if path.is_file()]
            if not candidates:
                raise RuntimeError(f"Imagem não encontrada na página {spec['page']}")
            source = max(candidates, key=lambda path: path.stat().st_size)
            destination = asset_dir / spec["file"]
            if shutil.which("cwebp"):
                run(
                    [
                        "cwebp",
                        "-quiet",
                        "-q",
                        "82",
                        "-resize",
                        "1400",
                        "0",
                        str(source),
                        "-o",
                        str(destination),
                    ]
                )
            else:
                destination = destination.with_suffix(source.suffix)
                shutil.copy2(source, destination)


def load_bible(book: dict, bible_dir: Path) -> dict:
    path = bible_dir / book["bible"]
    if not path.exists():
        raise FileNotFoundError(f"Texto bíblico ausente: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if len(value.get("chapters", [])) != book["chapters"]:
        raise RuntimeError(f"Quantidade inválida de capítulos em {path.name}")
    return value


def build(pdf_path: Path, xml_path: Path, bible_dir: Path, output_dir: Path, asset_dir: Path) -> None:
    all_lines = parse_xml(xml_path)
    by_book = split_book_lines(all_lines)
    catalog_books: list[dict] = []
    report = {"warnings": [], "books": {}}

    for book in BOOKS:
        bible = load_bible(book, bible_dir)
        introduction_lines, chapters = split_chapters(book, by_book[book["id"]])
        write_json(output_dir / book["id"] / "introducao.json", intro_data(book, introduction_lines))

        commented_verses = 0
        comment_count = 0
        extra_count = 0
        chapter_meta: list[dict] = []

        for chapter_number in range(1, book["chapters"] + 1):
            chapter, warnings = parse_chapter(
                book,
                chapter_number,
                chapters[chapter_number],
                bible["chapters"][chapter_number - 1],
            )
            write_json(output_dir / book["id"] / f"{chapter_number}.json", chapter)
            covered = {verse for comment in chapter["comments"] for verse in comment["verses"]}
            commented_verses += len(covered)
            comment_count += len(chapter["comments"])
            extra_count += len(chapter["extras"])
            chapter_meta.append(
                {
                    "number": chapter_number,
                    "verses": len(chapter["verses"]),
                    "commentedVerses": len(covered),
                }
            )
            report["warnings"].extend(f"{book['name']} {chapter_number}: {item}" for item in warnings)

        catalog_books.append(
            {
                "id": book["id"],
                "name": book["name"],
                "abbrev": book["abbrev"],
                "chapters": chapter_meta,
                "commentedVerses": commented_verses,
                "commentEntries": comment_count,
                "hasIntroduction": True,
            }
        )
        report["books"][book["id"]] = {
            "chapters": book["chapters"],
            "commentedVerses": commented_verses,
            "commentEntries": comment_count,
            "extraSections": extra_count,
        }

    catalog = {
        "title": "Bíblia Comentada",
        "edition": "Primeira parte · Evangelhos",
        "bible": {
            "name": "Bíblia Livre",
            "language": "pt-BR",
            "license": "Domínio público",
        },
        "commentary": {
            "name": "Seventh-day Adventist Bible Commentary",
            "volume": 5,
            "language": "en",
        },
        "books": catalog_books,
    }
    write_json(output_dir / "catalog.json", catalog)
    write_json(output_dir / "build-report.json", report, pretty=True)
    extract_images(pdf_path, asset_dir)

    print(json.dumps(report["books"], ensure_ascii=False, indent=2))
    print(f"Avisos: {len(report['warnings'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF)
    parser.add_argument("--xml", type=Path, help="Reutiliza um XML gerado pelo pdftohtml")
    parser.add_argument("--bible-dir", type=Path, default=DEFAULT_BIBLE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSET_DIR)
    args = parser.parse_args()

    if not args.pdf.exists():
        raise FileNotFoundError(args.pdf)

    if args.xml:
        xml_path = args.xml
        if not xml_path.exists():
            raise FileNotFoundError(xml_path)
        build(args.pdf, xml_path, args.bible_dir, args.output, args.assets)
        return

    with tempfile.TemporaryDirectory(prefix="biblia-commentary-") as temp_name:
        xml_path = Path(temp_name) / "vol5.xml"
        make_xml(args.pdf, xml_path)
        build(args.pdf, xml_path, args.bible_dir, args.output, args.assets)


if __name__ == "__main__":
    main()
