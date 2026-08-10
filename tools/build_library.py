#!/usr/bin/env python3
"""Build all 66 books from the seven commentary volumes.

The intermediate JSON keeps private ``_sourcePages`` fields so the image pass can
place illustrations beside the right commentary.  ``translate_library.py`` removes
those fields before anything is copied to the public ``data`` directory.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Iterable

from book_metadata import BOOKS
from build_data import (
    Line,
    Paragraph,
    clean_summary,
    clean_text,
    lines_to_paragraphs,
    parse_xml,
)


PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_XML_DIR = Path("/tmp/bible-commentary-xml")
DEFAULT_BIBLE_DIR = PROJECT_DIR / "vendor" / "biblia-livre"
DEFAULT_OUTPUT_DIR = Path("/tmp/bible-commentary-build/data-en")

VERSE_MARKER_RE = re.compile(
    r"^(?P<refs>\d+(?:\s*[\u2013\u2014-]\s*\d+)?"
    r"(?:\s*,\s*\d+(?:\s*[\u2013\u2014-]\s*\d+)?)*)\.\s*"
)
SECTION_RE = re.compile(
    r"^(?:ELLEN G\. WHITE COMMENTS|ADDITIONAL NOTES?(?:\s+ON\s+.+)?)\s*$",
    re.IGNORECASE,
)
CHAPTER_RE = re.compile(
    r"^(?:C\s*HAPTER|CHATER)\s+(\d+)\s*$",
    re.IGNORECASE,
)
PSALM_RE = re.compile(r"^PSALM\s+(\d+)(?:\s*INTRODUCTION.*)?$", re.IGNORECASE)


def write_json(path: Path, value: object, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        rendered = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    else:
        rendered = json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
    path.write_text(rendered, encoding="utf-8")


def page_span(lines: Iterable[Line]) -> list[int]:
    pages = [line.page for line in lines]
    return [min(pages), max(pages)] if pages else []


def first_fragment_is_emphasized(paragraph: Paragraph) -> bool:
    for fragment in sorted(paragraph.lines[0].fragments, key=lambda item: item.left):
        if fragment.text.strip():
            return fragment.bold or fragment.italic
    return False


def is_section_title(value: str) -> bool:
    return bool(SECTION_RE.match(clean_text(value)))


def paragraph_html(paragraphs: Iterable[Paragraph]) -> str:
    output: list[str] = []
    for paragraph in paragraphs:
        plain = paragraph.plain
        if is_section_title(plain):
            output.append(f"<h3>{html.escape(plain.title())}</h3>")
        elif plain.upper().startswith("NOTE ") and len(plain) < 100:
            output.append(f"<h4>{paragraph.as_html()}</h4>")
        else:
            output.append(f"<p>{paragraph.as_html()}</p>")
    return "".join(output)


def chapter_number(line: Line, psalms: bool) -> int | None:
    match = (PSALM_RE if psalms else CHAPTER_RE).match(clean_text(line.plain))
    return int(match.group(1)) if match else None


def expand_references(reference: str, valid_verses: set[int]) -> list[int]:
    values: list[int] = []
    for part in reference.split(","):
        part = part.strip()
        range_match = re.fullmatch(r"(\d+)\s*[\u2013\u2014-]\s*(\d+)", part)
        if range_match:
            start, end = (int(value) for value in range_match.groups())
            values.extend(range(start, end + 1))
        elif part.isdigit():
            values.append(int(part))
    return sorted(set(values) & valid_verses)


def start_at_book_content(lines: list[Line], book: dict) -> list[Line]:
    """Discard anything earlier on a shared PDF page than this book's title."""
    page_lines = [
        (index, line)
        for index, line in enumerate(lines)
        if line.page == book["sourcePage"]
    ]
    if not page_lines:
        raise RuntimeError(f"{book['name']}: página inicial ausente no XML")

    introduction = next(
        (index for index, line in page_lines if line.plain.upper() == "INTRODUCTION"),
        None,
    )
    if introduction is not None:
        return lines[introduction:]
    return lines[page_lines[0][0] :]


def split_volume_books(lines: list[Line], books: list[dict]) -> dict[str, list[Line]]:
    result: dict[str, list[Line]] = {}
    for index, book in enumerate(books):
        end_page = books[index + 1]["sourcePage"] if index + 1 < len(books) else sys.maxsize
        selected = [
            line
            for line in lines
            if book["sourcePage"] <= line.page < end_page
        ]
        result[book["id"]] = start_at_book_content(selected, book)
    return result


def find_single_chapter_start(lines: list[Line]) -> int:
    outline = max(
        (index for index, line in enumerate(lines) if re.match(r"^\d+\.\s*OUTLINE\.?$", line.plain, re.I)),
        default=-1,
    )
    for index in range(outline + 1, len(lines)):
        line = lines[index]
        # Most KJV chapter synopses begin with a verse number.  Third John is
        # the lone volume in this set whose synopsis begins directly with
        # "He commendeth...", so indentation is the reliable common signal.
        if 108 <= line.left <= 125:
            return index
    raise RuntimeError("não foi possível localizar o resumo do livro de um capítulo")


def split_chapters(
    book: dict,
    lines: list[Line],
    expected: int,
) -> tuple[list[Line], dict[int, list[Line]], list[int]]:
    if expected == 1:
        start = find_single_chapter_start(lines)
        return lines[:start], {1: lines[start:]}, []

    occurrences: dict[int, list[int]] = {}
    psalms = book["id"] == "salmos"
    for index, line in enumerate(lines):
        number = chapter_number(line, psalms)
        if number is not None and 1 <= number <= expected:
            occurrences.setdefault(number, []).append(index)

    # Psalm 53 appears twice in the source: the first heading precedes an
    # accidental duplicate of Psalm 52, and the last one begins the real Psalm
    # 53.  Selecting the last duplicate while ending the previous chapter at
    # the first occurrence cleanly excludes the repeated pages.  The rule is
    # harmless for ordinary, unique headings.
    found = {number: indexes[-1] for number, indexes in occurrences.items()}

    if 1 not in found:
        raise RuntimeError(f"{book['name']}: capítulo 1 não localizado")

    introduction = lines[: found[1]]
    present = sorted(found)
    chapters: dict[int, list[Line]] = {}
    for number in range(1, expected + 1):
        if number not in found:
            chapters[number] = []
            continue
        later = [item for item in present if item > number]
        end = occurrences[later[0]][0] if later else len(lines)
        chapters[number] = lines[found[number] + 1 : end]
    return introduction, chapters, sorted(set(range(1, expected + 1)) - set(found))


def load_bible(book: dict, bible_dir: Path) -> dict:
    path = bible_dir / book["bible"]
    if not path.exists():
        raise FileNotFoundError(f"Texto bíblico ausente: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    chapters = value.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        raise RuntimeError(f"Estrutura bíblica inválida: {path}")
    # The upstream Bíblia Livre JSON accidentally joins Psalm 46:3 to verse 2
    # and consequently omits number 3.  Repair the split during generation so
    # navigation and commentary links retain the canonical verse numbering.
    if book["id"] == "salmos":
        verses = chapters[45]["verses"]
        if [verse["number"] for verse in verses] == [1, 2, 4, 5, 6, 7, 8, 9, 10, 11]:
            joined = verses[1]["text"]
            before, separator, after = joined.partition(";Ainda que suas águas")
            if not separator:
                raise RuntimeError("não foi possível reparar Salmos 46:2–3")
            verses[1]["text"] = before + ";"
            verses.insert(2, {"number": 3, "text": "Ainda que suas águas" + after})
    return value


def intro_data(book: dict, lines: list[Line]) -> dict:
    paragraphs = lines_to_paragraphs(lines)
    while paragraphs and paragraphs[0].plain.upper() in {
        "INTRODUCTION",
        book["englishName"].upper(),
    }:
        paragraphs.pop(0)
    return {
        "book": {key: book[key] for key in ("id", "name", "englishName", "abbrev")},
        "title": {"en": f"Introduction to {book['englishName']}", "pt": ""},
        "html": {"en": paragraph_html(paragraphs), "pt": ""},
        "images": [],
        "_sourcePages": page_span(lines),
    }


def parse_chapter(
    book: dict,
    chapter_number_value: int,
    lines: list[Line],
    bible_chapter: dict,
) -> tuple[dict, list[str]]:
    paragraphs = lines_to_paragraphs(lines)
    valid_verses = {int(verse["number"]) for verse in bible_chapter["verses"]}
    maximum_verse = max(valid_verses)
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
        items = current_comment.pop("paragraphs")
        current_comment["html"] = {"en": paragraph_html(items), "pt": ""}
        current_comment["_sourcePages"] = [
            min(item.page_start for item in items),
            max(item.page_end for item in items),
        ]
        comments.append(current_comment)
        current_comment = None

    def flush_extra() -> None:
        nonlocal current_extra
        if current_extra is None:
            return
        items = current_extra.pop("paragraphs")
        current_extra["html"] = {"en": paragraph_html(items), "pt": ""}
        current_extra["_sourcePages"] = [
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
                "id": "ellen-white" if plain.upper() == "ELLEN G. WHITE COMMENTS" else f"extra-{len(extras) + 1}",
                "title": {"en": clean_text(plain).title(), "pt": ""},
                "paragraphs": [],
            }
            continue

        if current_extra is not None:
            current_extra["paragraphs"].append(paragraph)
            continue

        marker = None
        if paragraph.lines[0].left >= 145 and first_fragment_is_emphasized(paragraph):
            marker = VERSE_MARKER_RE.match(plain)
        if marker:
            verses = expand_references(marker.group("refs"), valid_verses)
            if verses:
                commentary_started = True
                flush_comment()
                current_comment = {
                    "id": f"{book['id']}-{chapter_number_value}-{len(comments) + 1}",
                    "label": marker.group("refs").replace("-", "–"),
                    "verses": verses,
                    "paragraphs": [paragraph],
                }
                continue
            warnings.append(f"marcador fora da faixa p. {paragraph.page_start}: {plain[:80]}")

        if current_comment is not None:
            current_comment["paragraphs"].append(paragraph)
        elif not commentary_started:
            summary.append(paragraph)
        else:
            warnings.append(f"parágrafo solto p. {paragraph.page_start}: {plain[:80]}")

    flush_comment()
    flush_extra()

    summary_value = clean_summary(
        " ".join(item.plain for item in summary).strip(),
        maximum_verse,
    )
    return {
        "book": {key: book[key] for key in ("id", "name", "englishName", "abbrev")},
        "chapter": chapter_number_value,
        "summary": {"en": summary_value, "pt": ""},
        "verses": [
            {"number": verse["number"], "text": clean_text(verse["text"])}
            for verse in bible_chapter["verses"]
        ],
        "comments": comments,
        "extras": extras,
        "images": [],
        "_sourcePages": page_span(lines),
    }, warnings


def build(xml_dir: Path, bible_dir: Path, output_dir: Path, pretty: bool) -> dict:
    catalog_books: list[dict] = []
    report: dict = {"warnings": [], "missingChapterHeadings": {}, "books": {}}

    for volume in range(1, 8):
        xml_path = xml_dir / f"vol{volume}.xml"
        if not xml_path.exists():
            raise FileNotFoundError(f"XML do volume ausente: {xml_path}")
        print(f"Lendo volume {volume}...", flush=True)
        lines = parse_xml(xml_path)
        books = [book for book in BOOKS if book["volume"] == volume]
        by_book = split_volume_books(lines, books)

        for book in books:
            bible = load_bible(book, bible_dir)
            expected = len(bible["chapters"])
            introduction, chapters, missing = split_chapters(book, by_book[book["id"]], expected)
            if missing:
                report["missingChapterHeadings"][book["id"]] = missing
            write_json(output_dir / book["id"] / "introducao.json", intro_data(book, introduction), pretty)

            chapter_meta: list[dict] = []
            comment_count = 0
            commented_verses = 0
            extra_count = 0
            for number in range(1, expected + 1):
                chapter, warnings = parse_chapter(
                    book,
                    number,
                    chapters[number],
                    bible["chapters"][number - 1],
                )
                write_json(output_dir / book["id"] / f"{number}.json", chapter, pretty)
                covered = {verse for comment in chapter["comments"] for verse in comment["verses"]}
                chapter_meta.append({
                    "number": number,
                    "verses": len(chapter["verses"]),
                    "commentedVerses": len(covered),
                    "commentEntries": len(chapter["comments"]),
                })
                comment_count += len(chapter["comments"])
                commented_verses += len(covered)
                extra_count += len(chapter["extras"])
                report["warnings"].extend(
                    f"{book['name']} {number}: {warning}" for warning in warnings
                )

            catalog_books.append({
                "id": book["id"],
                "name": book["name"],
                "englishName": book["englishName"],
                "abbrev": book["abbrev"],
                "chapters": chapter_meta,
                "commentedVerses": commented_verses,
                "commentEntries": comment_count,
                "hasIntroduction": bool(introduction),
            })
            report["books"][book["id"]] = {
                "chapters": expected,
                "commentedVerses": commented_verses,
                "commentEntries": comment_count,
                "extraSections": extra_count,
            }
            print(
                f"  {book['name']}: {expected} capítulos, {comment_count} comentários, "
                f"{commented_verses} versículos cobertos",
                flush=True,
            )

    catalog = {
        "title": "Bíblia Comentada",
        "edition": "Comentário completo · Gênesis a Apocalipse",
        "bible": {
            "name": "Bíblia Livre",
            "language": "pt-BR",
            "license": "Domínio público",
        },
        "commentary": {
            "name": "Seventh-day Adventist Bible Commentary",
            "languages": ["pt-BR", "en"],
        },
        "books": catalog_books,
    }
    write_json(output_dir / "catalog.json", catalog, pretty)
    write_json(output_dir / "build-report.json", report, True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--xml-dir", type=Path, default=DEFAULT_XML_DIR)
    parser.add_argument("--bible-dir", type=Path, default=DEFAULT_BIBLE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    report = build(args.xml_dir, args.bible_dir, args.output_dir, args.pretty)
    print(
        f"Concluído: {len(report['books'])} livros; "
        f"{len(report['warnings'])} avisos de estrutura.",
        flush=True,
    )


if __name__ == "__main__":
    main()
