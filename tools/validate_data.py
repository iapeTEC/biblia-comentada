#!/usr/bin/env python3
"""Validate generated catalog and chapter files."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"


class MarkupValidator(HTMLParser):
    VOID_ELEMENTS = {"br", "hr", "img", "meta", "link", "input"}

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            raise ValueError(f"HTML malformado: fechamento </{tag}> com pilha {self.stack[-4:]}")
        self.stack.pop()

    def finish(self) -> None:
        if self.stack:
            raise ValueError(f"HTML malformado: tags abertas {self.stack[-8:]}")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_html(value: str, location: str) -> None:
    parser = MarkupValidator()
    try:
        parser.feed(value)
        parser.finish()
    except ValueError as error:
        raise ValueError(f"{location}: {error}") from error


def main() -> None:
    catalog = load(DATA_DIR / "catalog.json")
    report = load(DATA_DIR / "build-report.json")
    assert not report["warnings"], report["warnings"][:10]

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
        introduction = load(DATA_DIR / book["id"] / "introducao.json")
        validate_html(introduction["html"], f"{book['name']} introdução")
        for image in introduction["images"]:
            assert (PROJECT_DIR / image["src"]).exists(), image["src"]
            totals["images"] += 1

        assert len(book["chapters"]) > 0
        totals["chapters"] += len(book["chapters"])
        book_commented_verses = 0
        book_comments = 0

        for meta in book["chapters"]:
            chapter = load(DATA_DIR / book["id"] / f"{meta['number']}.json")
            verse_numbers = [verse["number"] for verse in chapter["verses"]]
            assert verse_numbers == list(range(1, len(verse_numbers) + 1))
            assert len(chapter["verses"]) == meta["verses"]
            assert chapter["book"]["id"] == book["id"]
            assert chapter["chapter"] == meta["number"]
            totals["verses"] += len(chapter["verses"])

            covered: set[int] = set()
            for comment in chapter["comments"]:
                assert comment["verses"]
                assert all(1 <= verse <= len(chapter["verses"]) for verse in comment["verses"])
                validate_html(comment["html"], f"{book['name']} {chapter['chapter']} comentário {comment['id']}")
                covered.update(comment["verses"])
            assert len(covered) == meta["commentedVerses"]
            book_commented_verses += len(covered)
            book_comments += len(chapter["comments"])
            totals["comments"] += len(chapter["comments"])
            totals["commentedVerses"] += len(covered)

            for extra in chapter["extras"]:
                validate_html(extra["html"], f"{book['name']} {chapter['chapter']} {extra['title']}")
            totals["extras"] += len(chapter["extras"])

            for image in chapter["images"]:
                assert (PROJECT_DIR / image["src"]).exists(), image["src"]
                assert all(1 <= verse <= len(chapter["verses"]) for verse in image["verses"])
                totals["images"] += 1

        assert book_commented_verses == book["commentedVerses"]
        assert book_comments == book["commentEntries"]

    assert totals["books"] == 4
    assert totals["chapters"] == 89
    print(json.dumps(totals, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
