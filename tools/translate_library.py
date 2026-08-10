#!/usr/bin/env python3
"""Translate commentary JSON from English to Brazilian Portuguese locally.

The script uses a CTranslate2 Marian/OPUS model, preserves the source English,
keeps HTML tags structurally intact, caches every translated chunk in SQLite,
and strips private PDF coordinates from the public output.
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sqlite3
import subprocess
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable


DEFAULT_INPUT = Path("/tmp/bible-commentary-build/data-en")
DEFAULT_OUTPUT = Path("/tmp/bible-commentary-build/data-bilingual")
DEFAULT_MODEL = Path("/tmp/bible-translation-model")
DEFAULT_CACHE = Path("/tmp/bible-commentary-build/translation-cache.sqlite3")
LANGUAGE_TOKEN = ">>pob<<"
MAX_SOURCE_TOKENS = 80
CACHE_NAMESPACE = "opus-en-pt:eos:max80:v2"
SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'\u201c\u2018(]*[A-Z0-9])")
HAS_LOWERCASE_WORD_RE = re.compile(r"[a-z]{2,}")

# A handful of source fragments expose layout artifacts or rare decoder loops.
# Keeping the editorial fixes next to the reproducible pipeline prevents them
# from returning when the public JSON is rebuilt from the cache.
TRANSLATION_OVERRIDES = {
    "remains unaccounted for. The B of": "permanece sem explicação. O B de",
    "interchange in different languages. The r and d of": (
        "intercâmbio em diferentes idiomas. O r e o d de"
    ),
    ", translated “mules,” is uncertain. This KJV rendering follows an old Jewish "
    "tradition. Jerome, however, translated it in the Vulgate as “hot springs,” and "
    "some commentators concur in thinking that Moses here refers to the discovery "
    "of hot sulphur springs. Three such springs are known in the general region, "
    "one in the": (
        ", traduzida por “mulas”, é incerta. Essa tradução da KJV segue uma antiga "
        "tradição judaica. Jerônimo, porém, traduziu-a na Vulgata como “fontes "
        "termais”, e alguns comentaristas concordam que Moisés se refere aqui à "
        "descoberta de fontes termais sulfurosas. Conhecem-se três dessas fontes na "
        "região em geral, uma no"
    ),
    "“Waters prevailed” (110 additional days). 7:24. to................................": (
        "“As águas prevaleceram” (mais 110 dias). 7:24. …"
    ),
    "The ark rests on the mountains of Ararat. 8:4. 7 17 600 "
    "............................. The mountains seen. 8:5....": (
        "A arca repousa sobre os montes de Ararate. 8:4. 7 17 600. "
        "Os montes tornam-se visíveis. 8:5. …"
    ),
    "The dove released (sec-ond time). 8:10. ...........": (
        "A pomba é solta (segunda vez). 8:10. …"
    ),
    ", a “sign,” “token,” “mark,” “reminder.” In the OT an": (
        ", um “sinal”, “indício”, “marca”, “lembrete”. No AT, um"
    ),
    "8. Nineveh.": "8. Nínive.",
    "“rest,” when, in a special way, we dwell upon the evidences of God’s love for "
    "us and study how we may more perfectly express our love toward Him; and (2) "
    "the home, a": (
        "“descanso”, quando, de modo especial, refletimos sobre as evidências do "
        "amor de Deus por nós e estudamos como expressar mais perfeitamente nosso "
        "amor por Ele; e (2) o lar, um"
    ),
}


def fold_ascii(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character) and ord(character) < 128
    ).lower()


def normalize_source_for_translation(value: str) -> str:
    """Use model-friendly punctuation and accents for problematic chunks."""
    value = value.translate(
        str.maketrans(
            {
                "“": '"',
                "”": '"',
                "―": '"',
                "‖": '"',
                "‘": "'",
                "’": "'",
                "–": "-",
                "—": " - ",
                "…": "...",
            }
        )
    )
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    )


def clean_translation(source: str, target: str) -> str:
    """Repair SentencePiece unknown markers without altering the English source."""
    if source in TRANSLATION_OVERRIDES:
        return TRANSLATION_OVERRIDES[source]

    stripped_source = source.strip()
    # Standalone italicized transliterations are definitions, not prose. Keep
    # their exact Greek/Hebrew Latinization, including macrons and dot accents.
    if (
        stripped_source
        and all(
            character.isalpha() or character.isspace() or character in "’'-"
            for character in stripped_source
        )
        and any(
            ord(character) > 127 and character.isalpha()
            for character in stripped_source
        )
    ):
        return stripped_source

    value = target.replace(">>pob<<", "")
    replacements = (
        (r"(?i)freq\s*⁇\s*ent", "frequent"),
        (r"(?i)conseq\s*⁇\s*ent", "consequent"),
        (r"(?i)subseq\s*⁇\s*ent", "subsequent"),
        (r"(?i)iniq\s*⁇\s*idade", "iniquidade"),
        (r"(?i)eloq\s*⁇\s*ência", "eloquência"),
        (r"(?i)seq\s*⁇\s*ência", "sequência"),
        (r"INTRODU\s*⁇\s*O", "INTRODUÇÃO"),
        (r"(?i)⁇\s*xodo\b", "Êxodo"),
        (r"(?i)⁇\s*xo?\b", "Êx"),
        (r"(?i)\b⁇\s*ltim", "últim"),
        (r"(?i)\b⁇\s*ndia\b", "Índia"),
        (r"(?i)\b⁇\s*dolos\b", "ídolos"),
        (r"(?i)\b⁇\s*leo\b", "óleo"),
        (r"(?i)\bJud\s*⁇\s*a\b", "Judéia"),
        (r"(?i)\bcinq\s*⁇\s*enta\b", "cinquenta"),
        (r"(?i)\btranq\s*⁇\s*il", "tranquil"),
        (r"(?i)\bdelinq\s*⁇\s*", "delinqu"),
        (r"\bPROP\s*⁇\s*SITO\b", "PROPÓSITO"),
        (r"\bPREPARA\s*⁇\s*O\b", "PREPARAÇÃO"),
        (r"(?i)⁇\s*medida que\b", "À medida que"),
        (r"(?i)⁇\s*s vezes\b", "Às vezes"),
        (r"(?i)⁇\s*luz\b", "À luz"),
        (r"(?i)⁇\s*noite\b", "À noite"),
        (r"(?i)⁇\s*meia-noite\b", "À meia-noite"),
    )
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value)

    # Numeric unknowns almost always correspond to an en dash in a range.
    value = re.sub(r"(?<=\d)\s*⁇\s*(?=\d)", "–", value)

    # Restore remaining transliterated technical words from the source by a
    # conservative fuzzy match against words containing diacritics.
    technical_terms = [
        word
        for word in re.findall(r"[A-Za-zÀ-ɏḀ-ỿ’'-]+", source)
        if any(ord(character) > 127 and character.isalpha() for character in word)
    ]

    def restore_term(match: re.Match[str]) -> str:
        candidate = re.sub(r"[\s⁇]", "", match.group(0))
        folded_candidate = fold_ascii(candidate)
        if not folded_candidate:
            return match.group(0)
        scored = sorted(
            (
                difflib.SequenceMatcher(None, folded_candidate, fold_ascii(term)).ratio(),
                term,
            )
            for term in technical_terms
        )
        if scored and scored[-1][0] >= 0.62:
            return scored[-1][1]
        return match.group(0)

    value = re.sub(
        r"[A-Za-zÀ-ɏḀ-ỿ]*\s*⁇(?:\s*⁇)*\s*[A-Za-zÀ-ɏḀ-ỿ]*",
        restore_term,
        value,
    )
    value = re.sub(r"\s+⁇\s+", " — ", value)
    value = value.replace("⁇", "")
    value = re.sub(r"[ \t]{2,}", " ", value).strip()

    # Restore exact transliterations after the model-friendly ASCII pass.
    for term in technical_terms:
        ascii_term = fold_ascii(term)
        if ascii_term and ascii_term != term.lower():
            value = re.sub(rf"\b{re.escape(ascii_term)}\b", term, value, flags=re.I)

    if stripped_source.startswith("INTRODUCTION."):
        if re.match(r"(?i)^introdu(?:ção|cao)\.?", value):
            value = re.sub(
                r"(?i)^introdu(?:ção|cao)\.?\s*[-—]?\s*",
                "INTRODUÇÃO. — ",
                value,
                count=1,
            )
        else:
            value = "INTRODUÇÃO. — " + value.lstrip(" .-—")
    if "PURPOSE:" in source:
        value = re.sub(r"\b(?:PROPOSTA|PROPÓSITO)\s*:", "PROPÓSITO:", value)
    value = re.sub(r"\bíndia\b", "Índia", value)
    value = re.sub(r"\.{6,}", "…", value)
    value = re.sub(r"-{6,}", "—", value)
    return value


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def open_cache(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS translations "
        "(source TEXT PRIMARY KEY, target TEXT NOT NULL)"
    )
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


class Engine:
    def __init__(
        self,
        model_dir: Path,
        cache_path: Path,
        device: str,
        compute_type: str,
        beam_size: int,
    ) -> None:
        try:
            import ctranslate2
            import sentencepiece as spm
        except ImportError as error:
            raise RuntimeError(
                "Instale ctranslate2 e sentencepiece no ambiente de tradução."
            ) from error

        self.ctranslate2 = ctranslate2
        self.source_sp = spm.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
        self.target_sp = spm.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))
        self.translator = ctranslate2.Translator(
            str(model_dir),
            device=device,
            compute_type=compute_type,
            inter_threads=1,
            intra_threads=1,
        )
        self.cache = open_cache(cache_path)
        self.beam_size = beam_size

    def source_tokens(self, value: str) -> list[str]:
        # Marian models expect an explicit end-of-sentence token.  Omitting it
        # can look harmless on short samples but makes longer passages truncate
        # or fall into repetition loops during decoding.
        return [LANGUAGE_TOKEN, *self.source_sp.encode(value, out_type=str), "</s>"]

    def chunks(self, value: str) -> list[str]:
        value = re.sub(r"\s+", " ", value).strip()
        if not value:
            return []
        if len(self.source_tokens(value)) <= MAX_SOURCE_TOKENS:
            return [value]

        sentences = SENTENCE_BOUNDARY_RE.split(value)
        output: list[str] = []
        current = ""
        for sentence in sentences:
            candidate = f"{current} {sentence}".strip()
            if current and len(self.source_tokens(candidate)) > MAX_SOURCE_TOKENS:
                output.append(current)
                current = sentence
            else:
                current = candidate
            if len(self.source_tokens(current)) > MAX_SOURCE_TOKENS:
                words = current.split()
                current = ""
                for word in words:
                    candidate = f"{current} {word}".strip()
                    if current and len(self.source_tokens(candidate)) > MAX_SOURCE_TOKENS:
                        output.append(current)
                        current = word
                    else:
                        current = candidate
        if current:
            output.append(current)
        return output

    def cached(self, sources: Iterable[str]) -> dict[str, str]:
        values = list(dict.fromkeys(sources))
        result: dict[str, str] = {}
        for start in range(0, len(values), 800):
            batch = values[start : start + 800]
            cache_keys = [f"{CACHE_NAMESPACE}\0{source}" for source in batch]
            placeholders = ",".join("?" for _ in batch)
            rows = self.cache.execute(
                f"SELECT source, target FROM translations WHERE source IN ({placeholders})",
                cache_keys,
            )
            for cache_key, target in rows:
                result[cache_key.split("\0", 1)[1]] = target
        return result

    def translate_missing(
        self,
        sources: list[str],
        batch_size: int,
        pause_ms: int,
        max_gpu_temperature: int,
        max_cpu_temperature: int,
    ) -> None:
        unique = list(dict.fromkeys(sources))
        existing = self.cached(unique)
        missing = [source for source in unique if source not in existing]
        print(
            f"Trechos únicos: {len(unique)}; no cache: {len(existing)}; "
            f"a traduzir: {len(missing)}",
            flush=True,
        )
        started = time.monotonic()
        for start in range(0, len(missing), batch_size):
            batch = missing[start : start + batch_size]
            tokenized = [self.source_tokens(source) for source in batch]
            results = self.translator.translate_batch(
                tokenized,
                beam_size=self.beam_size,
                patience=1,
                max_decoding_length=512,
                repetition_penalty=1.05,
                disable_unk=True,
            )
            translated = [
                clean_translation(source, self.target_sp.decode(result.hypotheses[0]))
                for source, result in zip(batch, results)
            ]
            self.cache.executemany(
                "INSERT OR REPLACE INTO translations(source, target) VALUES (?, ?)",
                (
                    (f"{CACHE_NAMESPACE}\0{source}", target)
                    for source, target in zip(batch, translated)
                ),
            )
            self.cache.commit()
            if pause_ms:
                time.sleep(pause_ms / 1000)

            gpu_temperature = self.gpu_temperature() if max_gpu_temperature else None
            cpu_temperature = self.cpu_temperature() if max_cpu_temperature else None
            gpu_hot = gpu_temperature is not None and gpu_temperature >= max_gpu_temperature
            cpu_hot = cpu_temperature is not None and cpu_temperature >= max_cpu_temperature
            if gpu_hot or cpu_hot:
                print(
                    "  Limite térmico atingido "
                    + (f"· GPU {gpu_temperature} °C " if gpu_temperature is not None else "")
                    + (f"· CPU {cpu_temperature} °C " if cpu_temperature is not None else "")
                    + "· aguardando resfriamento...",
                    flush=True,
                )
                while gpu_hot or cpu_hot:
                    time.sleep(10)
                    gpu_temperature = self.gpu_temperature() if max_gpu_temperature else None
                    cpu_temperature = self.cpu_temperature() if max_cpu_temperature else None
                    gpu_hot = (
                        gpu_temperature is not None
                        and gpu_temperature >= max_gpu_temperature - 5
                    )
                    cpu_hot = (
                        cpu_temperature is not None
                        and cpu_temperature >= max_cpu_temperature - 5
                    )
            done = min(start + batch_size, len(missing))
            if done == len(missing) or done % (batch_size * 10) == 0:
                elapsed = max(time.monotonic() - started, 0.01)
                rate = done / elapsed
                remaining = (len(missing) - done) / rate if rate else 0
                print(
                    f"  {done}/{len(missing)} trechos · {rate:.1f}/s · "
                    f"restam ~{remaining / 60:.1f} min"
                    + (f" · GPU {gpu_temperature} °C" if gpu_temperature is not None else "")
                    + (f" · CPU {cpu_temperature} °C" if cpu_temperature is not None else ""),
                    flush=True,
                )

    def repair_cached_unknowns(
        self,
        batch_size: int,
        pause_ms: int,
        max_gpu_temperature: int,
        max_cpu_temperature: int,
    ) -> int:
        prefix = f"{CACHE_NAMESPACE}\0"
        rows = self.cache.execute(
            "SELECT source, target FROM translations "
            "WHERE source LIKE ? AND (target LIKE ? OR target LIKE ?)",
            (f"{prefix}%", "%⁇%", "%>>pob<<%"),
        ).fetchall()
        started = time.monotonic()
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            sources = [cache_key[len(prefix) :] for cache_key, _target in batch]
            normalized = [normalize_source_for_translation(source) for source in sources]
            results = self.translator.translate_batch(
                [self.source_tokens(source) for source in normalized],
                beam_size=self.beam_size,
                patience=1,
                max_decoding_length=512,
                repetition_penalty=1.05,
                disable_unk=True,
            )
            targets = [
                clean_translation(source, self.target_sp.decode(result.hypotheses[0]))
                for source, result in zip(sources, results)
            ]
            if any("⁇" in target or ">>pob<<" in target for target in targets):
                raise RuntimeError("a retradução ainda produziu caracteres desconhecidos")
            self.cache.executemany(
                "UPDATE translations SET target = ? WHERE source = ?",
                (
                    (target, cache_key)
                    for (cache_key, _old_target), target in zip(batch, targets)
                ),
            )
            self.cache.commit()
            if pause_ms:
                time.sleep(pause_ms / 1000)

            gpu_temperature = self.gpu_temperature() if max_gpu_temperature else None
            cpu_temperature = self.cpu_temperature() if max_cpu_temperature else None
            gpu_hot = gpu_temperature is not None and gpu_temperature >= max_gpu_temperature
            cpu_hot = cpu_temperature is not None and cpu_temperature >= max_cpu_temperature
            if gpu_hot or cpu_hot:
                print(
                    "  Limite térmico atingido durante o reparo "
                    + (f"· GPU {gpu_temperature} °C " if gpu_temperature is not None else "")
                    + (f"· CPU {cpu_temperature} °C " if cpu_temperature is not None else "")
                    + "· aguardando resfriamento...",
                    flush=True,
                )
                while gpu_hot or cpu_hot:
                    time.sleep(10)
                    gpu_temperature = self.gpu_temperature() if max_gpu_temperature else None
                    cpu_temperature = self.cpu_temperature() if max_cpu_temperature else None
                    gpu_hot = (
                        gpu_temperature is not None
                        and gpu_temperature >= max_gpu_temperature - 5
                    )
                    cpu_hot = (
                        cpu_temperature is not None
                        and cpu_temperature >= max_cpu_temperature - 5
                    )

            done = min(start + batch_size, len(rows))
            if done == len(rows) or done % (batch_size * 10) == 0:
                elapsed = max(time.monotonic() - started, 0.01)
                rate = done / elapsed
                remaining = (len(rows) - done) / rate if rate else 0
                print(
                    f"  Reparo: {done}/{len(rows)} · {rate:.1f}/s · "
                    f"restam ~{remaining / 60:.1f} min"
                    + (f" · GPU {gpu_temperature} °C" if gpu_temperature is not None else "")
                    + (f" · CPU {cpu_temperature} °C" if cpu_temperature is not None else ""),
                    flush=True,
                )
        return len(rows)

    def clean_cached_anomalies(self) -> int:
        prefix = f"{CACHE_NAMESPACE}\0"
        rows = self.cache.execute(
            "SELECT source, target FROM translations WHERE source LIKE ?",
            (f"{prefix}%",),
        ).fetchall()
        updates: list[tuple[str, str]] = []
        for cache_key, target in rows:
            source = cache_key[len(prefix) :]
            cleaned = clean_translation(source, target)
            if cleaned != target:
                updates.append((cleaned, cache_key))
        if updates:
            self.cache.executemany(
                "UPDATE translations SET target = ? WHERE source = ?",
                updates,
            )
            self.cache.commit()
        return len(updates)

    @staticmethod
    def gpu_temperature() -> int | None:
        try:
            output = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.splitlines()[0]
            return int(output.strip())
        except (FileNotFoundError, IndexError, ValueError, subprocess.SubprocessError):
            return None

    @staticmethod
    def cpu_temperature() -> int | None:
        try:
            output = subprocess.run(
                ["sensors"],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout
            match = re.search(r"Package id 0:\s+\+(\d+(?:\.\d+)?)°C", output)
            return round(float(match.group(1))) if match else None
        except (FileNotFoundError, ValueError, subprocess.SubprocessError):
            return None

    def translate_text(self, value: str) -> str:
        leading = value[: len(value) - len(value.lstrip())]
        trailing = value[len(value.rstrip()) :]
        core = value.strip()
        if not core or not HAS_LOWERCASE_WORD_RE.search(core):
            return value
        pieces = self.chunks(core)
        cached = self.cached(pieces)
        if len(cached) != len(pieces):
            raise RuntimeError("cache incompleto durante a reconstrução")
        return leading + " ".join(cached[piece] for piece in pieces) + trailing

    def close(self) -> None:
        self.cache.close()


def iter_html_text(root: ET.Element) -> Iterable[str]:
    if root.text:
        yield root.text
    for child in root:
        yield from iter_html_text(child)
        if child.tail:
            yield child.tail


def translatable_chunks_from_html(engine: Engine, value: str) -> Iterable[str]:
    root = ET.fromstring(f"<root>{value}</root>")
    for text in iter_html_text(root):
        if HAS_LOWERCASE_WORD_RE.search(text):
            yield from engine.chunks(text)


def translate_html(engine: Engine, value: str) -> str:
    root = ET.fromstring(f"<root>{value}</root>")

    def visit(element: ET.Element) -> None:
        if element.text:
            element.text = engine.translate_text(element.text)
        for child in element:
            visit(child)
            if child.tail:
                child.tail = engine.translate_text(child.tail)

    visit(root)
    return "".join(
        ET.tostring(child, encoding="unicode", method="html")
        for child in root
    )


def json_pairs(document: dict) -> Iterable[tuple[dict, str, str]]:
    if "chapter" not in document:
        if isinstance(document.get("title"), dict):
            yield document["title"], "en", "text"
        if isinstance(document.get("html"), dict):
            yield document["html"], "en", "html"
        for image in document.get("images", []):
            for field in ("caption", "alt"):
                if isinstance(image.get(field), dict):
                    yield image[field], "en", "text"
        return

    yield document["summary"], "en", "text"
    for comment in document["comments"]:
        yield comment["html"], "en", "html"
    for extra in document["extras"]:
        yield extra["title"], "en", "text"
        # Ellen G. White sections consist of reference codes, which are copied
        # exactly; narrative additional notes are translated normally.
        if extra["id"] == "ellen-white":
            extra["html"]["pt"] = extra["html"]["en"]
        else:
            yield extra["html"], "en", "html"
    for image in document.get("images", []):
        for field in ("caption", "alt"):
            if isinstance(image.get(field), dict):
                yield image[field], "en", "text"


def collect_sources(engine: Engine, paths: list[Path]) -> list[str]:
    sources: list[str] = []
    for path in paths:
        document = load_json(path)
        for holder, source_key, kind in json_pairs(document):
            value = holder[source_key]
            if kind == "html":
                sources.extend(translatable_chunks_from_html(engine, value))
            elif HAS_LOWERCASE_WORD_RE.search(value):
                sources.extend(engine.chunks(value))
    return sources


def strip_private(value: object) -> object:
    if isinstance(value, list):
        return [strip_private(item) for item in value]
    if isinstance(value, dict):
        return {
            key: strip_private(item)
            for key, item in value.items()
            if not key.startswith("_")
        }
    return value


def translate_documents(engine: Engine, paths: list[Path], input_dir: Path, output_dir: Path) -> None:
    for index, path in enumerate(paths, 1):
        document = load_json(path)
        for holder, source_key, kind in json_pairs(document):
            source = holder[source_key]
            if holder.get("pt"):
                continue
            holder["pt"] = (
                translate_html(engine, source)
                if kind == "html"
                else engine.translate_text(source)
            )
        write_json(output_dir / path.relative_to(input_dir), strip_private(document))
        if index % 100 == 0 or index == len(paths):
            print(f"  JSON reconstruídos: {index}/{len(paths)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--compute-type", default="int8_float32")
    parser.add_argument("--beam-size", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=48)
    parser.add_argument(
        "--pause-ms",
        type=int,
        default=0,
        help="Pausa curta após cada lote para reduzir a carga térmica.",
    )
    parser.add_argument(
        "--max-gpu-temperature",
        type=int,
        default=0,
        help="Pausa automaticamente ao atingir esta temperatura (0 desativa).",
    )
    parser.add_argument(
        "--max-cpu-temperature",
        type=int,
        default=0,
        help="Pausa automaticamente ao atingir esta temperatura (0 desativa).",
    )
    args = parser.parse_args()

    paths = sorted(
        path
        for path in args.input_dir.rglob("*.json")
        if path.name not in {"catalog.json", "build-report.json", "image-report.json"}
    )
    if not paths:
        raise RuntimeError(f"nenhum JSON de livro em {args.input_dir}")
    engine = Engine(
        args.model_dir,
        args.cache,
        args.device,
        args.compute_type,
        args.beam_size,
    )
    try:
        repaired = engine.repair_cached_unknowns(
            args.batch_size,
            args.pause_ms,
            args.max_gpu_temperature,
            args.max_cpu_temperature,
        )
        if repaired:
            print(f"Trechos com caracteres desconhecidos reparados: {repaired}", flush=True)
        cleaned = engine.clean_cached_anomalies()
        if cleaned:
            print(f"Trechos com artefatos tipográficos corrigidos: {cleaned}", flush=True)
        sources = collect_sources(engine, paths)
        engine.translate_missing(
            sources,
            args.batch_size,
            args.pause_ms,
            args.max_gpu_temperature,
            args.max_cpu_temperature,
        )
        translate_documents(engine, paths, args.input_dir, args.output_dir)
    finally:
        engine.close()

    catalog = strip_private(load_json(args.input_dir / "catalog.json"))
    report = strip_private(load_json(args.input_dir / "build-report.json"))
    write_json(args.output_dir / "catalog.json", catalog)
    write_json(args.output_dir / "build-report.json", report)
    print("Biblioteca bilíngue concluída.", flush=True)


if __name__ == "__main__":
    main()
