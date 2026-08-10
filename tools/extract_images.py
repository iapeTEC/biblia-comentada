#!/usr/bin/env python3
"""Extract, optimize, caption, and place all embedded commentary images."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from book_metadata import BOOKS, VOLUMES
from build_data import Line, clean_text, parse_xml


PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PDF_DIR = PROJECT_DIR.parent
DEFAULT_XML_DIR = Path("/tmp/bible-commentary-xml")
DEFAULT_DATA_DIR = Path("/tmp/bible-commentary-build/data-en")
DEFAULT_ASSET_DIR = Path("/tmp/bible-commentary-build/assets/commentary")

MANUAL_CAPTIONS = {
    (5, 258): "Royal Stoa",
    (5, 261): "The Roman World at the Birth of Jesus",
    (5, 278): "Palestine Under Herod the Great",
    (5, 316): "Palestine During the Ministry of Jesus",
    (5, 562): "Jerusalem in the Time of Christ",
}
KEYWORDS = {
    "ancient", "assyria", "babylon", "campaign", "church", "city", "empire",
    "events", "exodus", "historical", "israel", "jerusalem", "jesus", "journey",
    "judah", "kingdom", "map", "ministry", "palestine", "paul", "plan", "roman",
    "servitude", "temple", "time", "world",
}
OBVIOUS_CAPTION_RE = re.compile(
    r"^(?:Events (?:Leading|Associated)|Paul[’']s|Rome After|Corinth During|During Paul|"
    r"Third Missionary|The Church (?:at|Before)|Island of|Paul[’']s Arrest|Diagram of|"
    r"From Birth|Ministry of|Palestine|Jerusalem|Royal Stoa|The Roman World|"
    r"Herod[’']s Temple|The Nativity|Early Ministry|The Ministry|The World of|"
    r"The Chief Provinces|The Principal Territories|The Three Principal Kingdoms|"
    r"The Assyrian Empire|The Kingdom of|Historical background|Experimental Religion|"
    r"David[’']s Empire|Rival Kingdoms|Invasions of|Overthrow of|Saul[’']s Last Battle|"
    r"David[’']s Wanderings|Battle of|Servitude Under|Samson Under|The Temple of|"
    r"The Mosaic Tabernacle|Route of|The Great Empires|Jacob[’']s Wanderings|"
    r"Eliezer[’']s Journey|Abraham[’']s|Geographical Distribution)",
    re.IGNORECASE,
)


def run(command: list[str]) -> str:
    return subprocess.run(command, check=True, text=True, capture_output=True).stdout


def image_records(pdf_path: Path) -> list[dict]:
    output = run(["pdfimages", "-list", str(pdf_path)])
    records: list[dict] = []
    for line in output.splitlines()[2:]:
        parts = line.split()
        if len(parts) < 15 or not parts[0].isdigit() or parts[2] != "image":
            continue
        records.append({
            "page": int(parts[0]),
            "number": int(parts[1]),
            "width": int(parts[3]),
            "height": int(parts[4]),
        })
    return records


def caption_score(line: Line) -> float:
    value = clean_text(line.plain)
    if not 8 <= len(value) <= 100 or len(value.split()) < 2:
        return -100
    if not value[0].isupper():
        return -100
    upper = value.upper()
    if re.match(r"^(?:CHAPTER|PSALM|INTRODUCTION|ELLEN G\.|\d+\.)", upper):
        return -100
    if "NICHOL, F. D." in upper:
        return -100

    words = re.findall(r"[A-Za-z][A-Za-z’'-]*", value)
    significant = [word for word in words if len(word) > 2]
    capitalized = sum(word[0].isupper() for word in significant)
    ratio = capitalized / max(len(significant), 1)
    keyword_hits = sum(word.lower().strip("’'-") in KEYWORDS for word in words)
    if ratio < 0.36:
        return -100
    score = ratio * 7 + keyword_hits * 3
    if not re.search(r"[.!?;:]$", value):
        score += 3
    if 15 <= len(value) <= 80:
        score += 2
    if line.left >= 200:
        score += 1
    if line.starts_bold_italic:
        return -100
    return score


def caption_for(volume: int, page: int, page_lines: list[Line], book: dict) -> tuple[str, str]:
    manual = MANUAL_CAPTIONS.get((volume, page))
    if manual:
        return manual, manual
    candidates = sorted(page_lines, key=caption_score, reverse=True)
    if candidates and caption_score(candidates[0]) >= 8.5:
        value = clean_text(candidates[0].plain).rstrip(".")
        if (
            OBVIOUS_CAPTION_RE.match(value)
            and " see " not in value.lower()
            and " compare " not in value.lower()
            and not re.search(r"(?:,|\b(?:of|and|as|to))$", value, re.IGNORECASE)
            and not re.search(r"(?:\bA\.D|Alexander[’']s|\bObtain)$", value, re.IGNORECASE)
        ):
            return value, value
    generic = f"Illustration related to {book['englishName']}"
    return generic, generic


def target_book(volume: int, page: int) -> dict:
    books = [book for book in BOOKS if book["volume"] == volume]
    earlier = [book for book in books if book["sourcePage"] <= page]
    return earlier[-1] if earlier else books[0]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def distance_to_span(page: int, span: list[int]) -> int:
    if not span:
        return 10**9
    if span[0] <= page <= span[1]:
        return 0
    return min(abs(page - span[0]), abs(page - span[1]))


def place_image(data_dir: Path, book: dict, page: int, image: dict) -> str:
    intro_path = data_dir / book["id"] / "introducao.json"
    introduction = load_json(intro_path)
    chapter_documents: list[tuple[Path, dict]] = []
    for path in sorted(
        (data_dir / book["id"]).glob("*.json"),
        key=lambda item: 0 if item.stem == "introducao" else int(item.stem),
    ):
        if path.name == "introducao.json":
            continue
        chapter_documents.append((path, load_json(path)))

    matching = [
        (path, document)
        for path, document in chapter_documents
        if document.get("_sourcePages")
        and document["_sourcePages"][0] <= page <= document["_sourcePages"][1]
    ]
    if not matching:
        introduction["images"].append(image)
        write_json(intro_path, introduction)
        return f"{book['id']}/introdução"

    path, chapter = matching[0]
    comments = chapter.get("comments", [])
    if comments:
        closest = min(comments, key=lambda item: distance_to_span(page, item.get("_sourcePages", [])))
        image["verses"] = closest["verses"]
    chapter["images"].append(image)
    write_json(path, chapter)
    return f"{book['id']}/{chapter['chapter']}"


def convert_image(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "cwebp", "-quiet", "-mt", "-q", "80", "-resize", "1400", "0",
            str(source), "-o", str(destination),
        ],
        check=True,
    )


def extract(
    pdf_dir: Path,
    xml_dir: Path,
    data_dir: Path,
    asset_dir: Path,
) -> dict:
    report = {"total": 0, "byVolume": {}, "placements": defaultdict(int)}
    asset_dir.mkdir(parents=True, exist_ok=True)

    # Make reruns deterministic instead of appending duplicate metadata.
    for path in data_dir.glob("*/*.json"):
        document = load_json(path)
        if "images" in document:
            document["images"] = []
            write_json(path, document)

    for volume in range(1, 8):
        pdf_path = pdf_dir / VOLUMES[volume]
        records = image_records(pdf_path)
        lines = parse_xml(xml_dir / f"vol{volume}.xml")
        lines_by_page: dict[int, list[Line]] = defaultdict(list)
        for line in lines:
            lines_by_page[line.page].append(line)
        per_page: dict[int, int] = defaultdict(int)

        with tempfile.TemporaryDirectory(prefix=f"biblia-images-v{volume}-") as temp_name:
            prefix = Path(temp_name) / f"v{volume}"
            existing_count = len(list(asset_dir.glob(f"v{volume}-*.webp")))
            if existing_count != len(records):
                subprocess.run(["pdfimages", "-all", str(pdf_path), str(prefix)], check=True)
            for record in records:
                page = record["page"]
                per_page[page] += 1
                filename = f"v{volume}-p{page:04d}-{per_page[page]:02d}.webp"
                destination = asset_dir / filename
                if not destination.exists():
                    candidates = sorted(Path(temp_name).glob(f"v{volume}-{record['number']:03d}.*"))
                    if not candidates:
                        raise RuntimeError(
                            f"volume {volume}, imagem {record['number']}: arquivo extraído ausente"
                        )
                    convert_image(candidates[0], destination)

                book = target_book(volume, page)
                caption, alt = caption_for(volume, page, lines_by_page[page], book)
                public = {
                    "src": f"assets/commentary/{filename}",
                    "caption": {"en": caption, "pt": ""},
                    "alt": {"en": alt, "pt": ""},
                    "verses": [],
                }
                placement = place_image(data_dir, book, page, public)
                report["placements"][placement] += 1

        report["byVolume"][str(volume)] = len(records)
        report["total"] += len(records)
        print(f"Volume {volume}: {len(records)} imagens", flush=True)

    report["placements"] = dict(sorted(report["placements"].items()))
    report_path = data_dir / "image-report.json"
    write_json(report_path, report)
    print(f"Total: {report['total']} imagens", flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--xml-dir", type=Path, default=DEFAULT_XML_DIR)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--asset-dir", type=Path, default=DEFAULT_ASSET_DIR)
    args = parser.parse_args()
    extract(args.pdf_dir, args.xml_dir, args.data_dir, args.asset_dir)


if __name__ == "__main__":
    main()
