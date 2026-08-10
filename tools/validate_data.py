#!/usr/bin/env python3
"""Validate the complete bilingual static library before publication."""

from __future__ import annotations

import argparse
import json
from html.parser import HTMLParser
from pathlib import Path

from book_metadata import BOOKS


PROJECT_DIR = Path(__file__).resolve().parents[1]
PRIVATE_KEYS = {"sourcePage", "sourcePages", "pdfPages"}


class MarkupValidator(HTMLParser):
    VOID_ELEMENTS = {"br", "hr", "img", "meta", "link", "input"}

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        return

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            raise ValueError(f"fechamento </{tag}> com pilha {self.stack[-4:]}")
        self.stack.pop()

    def finish(self) -> None:
        if self.stack:
            raise ValueError(f"tags abertas {self.stack[-8:]}")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_html(value: str, location: str) -> None:
    parser = MarkupValidator()
    try:
        parser.feed(value)
        parser.finish()
    except ValueError as error:
        raise ValueError(f"{location}: HTML malformado: {error}") from error


def validate_bilingual(
    value: object,
    location: str,
    *,
    html: bool = False,
    allow_empty: bool = False,
) -> None:
    assert isinstance(value, dict), f"{location}: campo bilíngue ausente"
    assert set(value) == {"en", "pt"}, f"{location}: idiomas inválidos: {set(value)}"
    for language in ("en", "pt"):
        text = value[language]
        assert isinstance(text, str), f"{location}/{language}: texto inválido"
        if not allow_empty:
            assert text.strip(), f"{location}/{language}: tradução vazia"
        if html:
            validate_html(text, f"{location}/{language}")


def reject_private(value: object, location: str = "data") -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            reject_private(item, f"{location}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            assert not key.startswith("_"), f"{location}: chave privada {key}"
            assert key not in PRIVATE_KEYS, f"{location}: metadado de origem {key}"
            reject_private(item, f"{location}.{key}")
    elif isinstance(value, str):
        assert "PDF p." not in value, f"{location}: referência pública ao PDF"


def validate_image(image: dict, asset_root: Path, location: str, verse_limit: int | None) -> None:
    validate_bilingual(image.get("caption"), f"{location} legenda")
    validate_bilingual(image.get("alt"), f"{location} alt")
    source = image.get("src")
    assert isinstance(source, str) and source.startswith("assets/commentary/"), source
    assert (asset_root / source).is_file(), source
    if verse_limit is not None:
        assert all(1 <= verse <= verse_limit for verse in image.get("verses", [])), location


def validate(data_dir: Path, asset_root: Path) -> dict[str, int]:
    catalog = load(data_dir / "catalog.json")
    report = load(data_dir / "build-report.json")
    reject_private(catalog, "catalog")
    reject_private(report, "relatório")
    assert not report["warnings"], report["warnings"][:10]
    assert [book["id"] for book in catalog["books"]] == [book["id"] for book in BOOKS]

    totals = {
        "books": len(catalog["books"]),
        "chapters": 0,
        "verses": 0,
        "comments": 0,
        "commentedVerses": 0,
        "extras": 0,
        "images": 0,
    }

    for book in catalog["books"]:
        introduction_path = data_dir / book["id"] / "introducao.json"
        introduction = load(introduction_path)
        reject_private(introduction, str(introduction_path))
        validate_bilingual(introduction.get("title"), f"{book['name']} título")
        validate_bilingual(introduction.get("html"), f"{book['name']} introdução", html=True)
        for image in introduction.get("images", []):
            validate_image(image, asset_root, f"{book['name']} introdução", None)
            totals["images"] += 1

        assert book["chapters"], book["name"]
        totals["chapters"] += len(book["chapters"])
        book_commented_verses = 0
        book_comments = 0

        for meta in book["chapters"]:
            chapter_path = data_dir / book["id"] / f"{meta['number']}.json"
            chapter = load(chapter_path)
            reject_private(chapter, str(chapter_path))
            verse_numbers = [verse["number"] for verse in chapter["verses"]]
            assert verse_numbers == list(range(1, len(verse_numbers) + 1)), chapter_path
            assert len(chapter["verses"]) == meta["verses"], chapter_path
            assert chapter["book"]["id"] == book["id"], chapter_path
            assert chapter["chapter"] == meta["number"], chapter_path
            validate_bilingual(
                chapter.get("summary"),
                f"{book['name']} {chapter['chapter']} resumo",
                allow_empty=True,
            )
            for verse in chapter["verses"]:
                allow_empty = book["id"] == "apocalipse" and chapter["chapter"] == 12 and verse["number"] == 18
                validate_bilingual(
                    verse.get("text"),
                    f"{book['name']} {chapter['chapter']}:{verse['number']} texto bíblico",
                    allow_empty=allow_empty,
                )
                if allow_empty:
                    assert not verse["text"]["en"], "Apocalipse 12:18 deve ficar ausente na numeração KJV"
                    assert verse["text"]["pt"].strip(), "Apocalipse 12:18 em português está vazio"
            totals["verses"] += len(chapter["verses"])

            covered: set[int] = set()
            comment_ids: set[str] = set()
            for comment in chapter["comments"]:
                assert comment["id"] not in comment_ids, comment["id"]
                comment_ids.add(comment["id"])
                assert comment["verses"], comment["id"]
                assert all(1 <= verse <= len(chapter["verses"]) for verse in comment["verses"]), comment["id"]
                validate_bilingual(
                    comment.get("html"),
                    f"{book['name']} {chapter['chapter']} comentário {comment['id']}",
                    html=True,
                )
                covered.update(comment["verses"])
            assert len(covered) == meta["commentedVerses"], chapter_path
            book_commented_verses += len(covered)
            book_comments += len(chapter["comments"])
            totals["comments"] += len(chapter["comments"])
            totals["commentedVerses"] += len(covered)

            for extra in chapter["extras"]:
                validate_bilingual(extra.get("title"), f"{book['name']} {chapter['chapter']} extra")
                validate_bilingual(
                    extra.get("html"),
                    f"{book['name']} {chapter['chapter']} {extra['id']}",
                    html=True,
                )
            totals["extras"] += len(chapter["extras"])

            for image in chapter.get("images", []):
                validate_image(
                    image,
                    asset_root,
                    f"{book['name']} {chapter['chapter']} imagem",
                    len(chapter["verses"]),
                )
                totals["images"] += 1

        assert book_commented_verses == book["commentedVerses"], book["name"]
        assert book_comments == book["commentEntries"], book["name"]

    assert totals["books"] == 66, totals
    assert totals["chapters"] == 1189, totals
    # Bíblia Livre includes the traditional verse set and, after repairing the
    # upstream Psalm 46:3 merge, totals 31,103 individually addressable verses.
    assert totals["verses"] == 31103, totals
    assert totals["comments"] >= 24000, totals
    assert totals["images"] == 190, totals
    return totals


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=PROJECT_DIR / "data")
    parser.add_argument("--asset-root", type=Path, default=PROJECT_DIR)
    args = parser.parse_args()
    totals = validate(args.data_dir, args.asset_root)
    print(json.dumps(totals, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
