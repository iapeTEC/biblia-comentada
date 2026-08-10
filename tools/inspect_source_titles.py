#!/usr/bin/env python3
"""Report which PDF/XML page matches each canonical book title."""

from __future__ import annotations

import argparse
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from book_metadata import BOOKS


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = value.upper().replace("’", "'").replace("‘", "'")
    return re.sub(r"[^A-Z0-9]+", " ", value).strip()


def page_text(page: ET.Element) -> str:
    elements = sorted(
        page.findall("text"),
        key=lambda item: (
            int(item.attrib.get("top", "0")),
            int(item.attrib.get("left", "0")),
        ),
    )
    return normalize(" ".join("".join(item.itertext()) for item in elements))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml_dir", type=Path)
    args = parser.parse_args()

    pages_by_volume: dict[int, list[tuple[int, str]]] = {}
    for volume in sorted({book["volume"] for book in BOOKS}):
        root = ET.parse(args.xml_dir / f"vol{volume}.xml").getroot()
        pages_by_volume[volume] = [
            (int(page.attrib["number"]), page_text(page))
            for page in root.findall("page")
        ]

    failures = 0
    for book in BOOKS:
        pattern = re.compile(book["heading"])
        matches = [
            page_number
            for page_number, text in pages_by_volume[book["volume"]]
            if pattern.search(text)
        ]
        status = "OK" if len(matches) == 1 else "CHECK"
        if status != "OK":
            failures += 1
        print(f"{status:5} vol.{book['volume']} {book['id']:<23} {matches}")

    if failures:
        raise SystemExit(f"{failures} títulos precisam de ajuste")


if __name__ == "__main__":
    main()
