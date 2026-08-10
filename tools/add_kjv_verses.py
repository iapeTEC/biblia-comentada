#!/usr/bin/env python3
"""Add the public-domain King James Version to the generated chapter files.

The source is the ``eng-kjv2006`` USFM archive distributed by eBible.org.  Run
this after ``translate_library.py`` so each verse contains independent ``pt``
and ``en`` text without sending Bible verses through machine translation.
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path

from book_metadata import BOOKS


PROJECT_DIR = Path(__file__).resolve().parents[1]
EXPECTED_ENGLISH_VERSES = 31_102
EXPECTED_PORTUGUESE_VERSES = 31_103
KJV_NUMBERING_GAP = ("REV", 12, 18)

CHAPTER_RE = re.compile(r"^\\c\s+(\d+)\b")
VERSE_RE = re.compile(r"^\\v\s+(\d+)\s+(.+)$")
NOTE_RE = re.compile(r"\\(?:f|x)\s.*?\\(?:f|x)\*", re.DOTALL)
WORD_RE = re.compile(r"\\\+?w\s+([^|\\]+?)\|[^\\]*?\\\+?w\*")
MARKER_RE = re.compile(r"\\\+?[a-z][a-z0-9-]*\*?", re.IGNORECASE)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def clean_usfm(value: str) -> str:
    value = NOTE_RE.sub("", value)
    value = WORD_RE.sub(r"\1", value)
    value = MARKER_RE.sub("", value)
    value = value.replace("¶", " ")
    value = re.sub(r"\s+", " ", value).strip()
    if "\\" in value or "|strong=" in value:
        raise ValueError(f"marcador USFM não removido: {value[:160]}")
    return value


def parse_book(source: str, member: str) -> tuple[str, dict[int, dict[int, str]]]:
    identifier = re.search(r"^\\id\s+([A-Z0-9]{3})\b", source, re.MULTILINE)
    if identifier is None:
        raise ValueError(f"{member}: identificador USFM ausente")

    code = identifier.group(1)
    chapters: dict[int, dict[int, str]] = {}
    chapter_number: int | None = None
    for raw_line in source.splitlines():
        line = raw_line.strip()
        chapter_match = CHAPTER_RE.match(line)
        if chapter_match:
            chapter_number = int(chapter_match.group(1))
            chapters.setdefault(chapter_number, {})
            continue

        verse_match = VERSE_RE.match(line)
        if verse_match is None:
            continue
        if chapter_number is None:
            raise ValueError(f"{member}: versículo antes do capítulo")
        verse_number = int(verse_match.group(1))
        text = clean_usfm(verse_match.group(2))
        if not text:
            raise ValueError(f"{member} {chapter_number}:{verse_number}: texto vazio")
        if verse_number in chapters[chapter_number]:
            raise ValueError(f"{member} {chapter_number}:{verse_number}: versículo duplicado")
        chapters[chapter_number][verse_number] = text
    return code, chapters


def load_archive(path: Path) -> dict[str, dict[int, dict[int, str]]]:
    result: dict[str, dict[int, dict[int, str]]] = {}
    with zipfile.ZipFile(path) as archive:
        members = sorted(name for name in archive.namelist() if name.endswith(".usfm"))
        if len(members) != 66:
            raise ValueError(f"esperados 66 livros USFM; encontrados {len(members)}")
        for member in members:
            source = archive.read(member).decode("utf-8-sig")
            code, chapters = parse_book(source, member)
            if code in result:
                raise ValueError(f"livro duplicado no arquivo: {code}")
            result[code] = chapters
    return result


def english_text_count(kjv: dict[str, dict[int, dict[int, str]]]) -> int:
    return sum(
        len(verses)
        for chapters in kjv.values()
        for verses in chapters.values()
    )


def add_kjv(data_dir: Path, kjv: dict[str, dict[int, dict[int, str]]], dry_run: bool) -> dict:
    catalog_path = data_dir / "catalog.json"
    catalog = load_json(catalog_path)
    books_by_id = {book["id"]: book for book in BOOKS}
    missing: list[tuple[str, int, int]] = []
    portuguese_count = 0
    english_count = 0

    for catalog_book in catalog["books"]:
        metadata = books_by_id[catalog_book["id"]]
        code = Path(metadata["bible"]).stem
        chapters = kjv.get(code)
        if chapters is None:
            raise ValueError(f"KJV ausente para {code} ({metadata['name']})")

        if len(chapters) != len(catalog_book["chapters"]):
            raise ValueError(
                f"{metadata['name']}: capítulos locais={len(catalog_book['chapters'])}, "
                f"KJV={len(chapters)}"
            )

        for chapter_meta in catalog_book["chapters"]:
            chapter_number = int(chapter_meta["number"])
            chapter_path = data_dir / metadata["id"] / f"{chapter_number}.json"
            document = load_json(chapter_path)
            kjv_verses = chapters[chapter_number]

            for verse in document["verses"]:
                verse_number = int(verse["number"])
                current = verse["text"]
                portuguese = current["pt"] if isinstance(current, dict) else current
                english = kjv_verses.get(verse_number, "")
                if not english:
                    missing.append((code, chapter_number, verse_number))
                verse["text"] = {"pt": portuguese, "en": english}
                portuguese_count += bool(portuguese.strip())
                english_count += bool(english.strip())

            local_numbers = {int(verse["number"]) for verse in document["verses"]}
            unexpected = sorted(set(kjv_verses) - local_numbers)
            if unexpected:
                raise ValueError(
                    f"{metadata['name']} {chapter_number}: KJV tem versículos locais ausentes {unexpected}"
                )
            if not dry_run:
                write_json(chapter_path, document)

    if portuguese_count != EXPECTED_PORTUGUESE_VERSES:
        raise ValueError(f"total português inesperado: {portuguese_count}")
    if english_count != EXPECTED_ENGLISH_VERSES:
        raise ValueError(f"total KJV inesperado: {english_count}")
    if missing != [KJV_NUMBERING_GAP]:
        raise ValueError(f"lacunas KJV inesperadas: {missing}")

    catalog["bible"] = {
        "name": {
            "pt": "Bíblia Livre",
            "en": "King James Version (KJV)",
        },
        "languages": ["pt-BR", "en"],
        "license": {
            "pt": "Domínio público",
            "en": "Public domain",
        },
        "englishSource": "eBible.org eng-kjv2006",
    }
    if not dry_run:
        write_json(catalog_path, catalog)

    return {
        "books": len(catalog["books"]),
        "portugueseVerses": portuguese_count,
        "englishVerses": english_count,
        "kjvNumberingGaps": len(missing),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=PROJECT_DIR / "data")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    kjv = load_archive(args.archive)
    source_count = english_text_count(kjv)
    if source_count != EXPECTED_ENGLISH_VERSES:
        raise ValueError(f"arquivo KJV contém {source_count} versículos; esperado {EXPECTED_ENGLISH_VERSES}")
    report = add_kjv(args.data_dir, kjv, args.dry_run)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
