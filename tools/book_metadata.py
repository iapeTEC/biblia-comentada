#!/usr/bin/env python3
"""Canonical metadata and source-title patterns for the 66 Bible books."""

from __future__ import annotations


VOLUMES = {
    1: "Vol 1 - Genesis a Deuteronomio.pdf",
    2: "Vol 2 - Josue a 2 Reis.pdf",
    3: "Vol 3 - 1 Cronicas a Cantico dos Canticos.pdf",
    4: "Vol 4 - Isaias a Malaquias .pdf",
    5: "Vol 5 - Mateus a João .pdf",
    6: "Vol 6 - Atos a Efesios .pdf",
    7: "Vol 7 - Filipenses a Apocalipse.pdf",
}


def book(
    book_id: str,
    name: str,
    english_name: str,
    abbrev: str,
    bible: str,
    volume: int,
    heading: str,
) -> dict:
    return {
        "id": book_id,
        "name": name,
        "englishName": english_name,
        "abbrev": abbrev,
        "bible": bible,
        "volume": volume,
        "heading": heading,
    }


BOOKS = [
    book("genesis", "Gênesis", "Genesis", "Gn", "GEN.json", 1, r"THE FIRST BOOK OF MOSES CALLED GENESIS"),
    book("exodo", "Êxodo", "Exodus", "Êx", "EXO.json", 1, r"THE SECOND BOOK OF MOSES CALLED EXODUS"),
    book("levitico", "Levítico", "Leviticus", "Lv", "LEV.json", 1, r"THE THIRD BOOK OF MOSES CALLED LEVITICUS"),
    book("numeros", "Números", "Numbers", "Nm", "NUM.json", 1, r"THE FOURTH BOOK OF MOSES CALLED NUMBERS"),
    book("deuteronomio", "Deuteronômio", "Deuteronomy", "Dt", "DEU.json", 1, r"THE FIFTH BOOK OF MOSES CALLED DEUTERONOMY"),
    book("josue", "Josué", "Joshua", "Js", "JOS.json", 2, r"THE BOOK OF JOSHUA"),
    book("juizes", "Juízes", "Judges", "Jz", "JDG.json", 2, r"THE BOOK OF JUDGES"),
    book("rute", "Rute", "Ruth", "Rt", "RUT.json", 2, r"THE BOOK OF RUTH"),
    book("1-samuel", "1 Samuel", "1 Samuel", "1Sm", "1SA.json", 2, r"THE FIRST BOOK OF SAMUEL OTHERWISE CALLED THE FIRST"),
    book("2-samuel", "2 Samuel", "2 Samuel", "2Sm", "2SA.json", 2, r"THE SECOND BOOK OF SAMUEL OTHERWISE CALLED THE SECOND"),
    book("1-reis", "1 Reis", "1 Kings", "1Rs", "1KI.json", 2, r"THE FIRST BOOK OF THE KINGS COMMONLY CALLED THE THIRD"),
    book("2-reis", "2 Reis", "2 Kings", "2Rs", "2KI.json", 2, r"THE SECOND BOOK OF THE KINGS COMMONLY CALLED THE FOURTH"),
    book("1-cronicas", "1 Crônicas", "1 Chronicles", "1Cr", "1CH.json", 3, r"THE FIRST BOOK OF THE CHRONICLES"),
    book("2-cronicas", "2 Crônicas", "2 Chronicles", "2Cr", "2CH.json", 3, r"THE SECOND BOOK OF THE CHRONICLES"),
    book("esdras", "Esdras", "Ezra", "Ed", "EZR.json", 3, r"\bEZRA\b\s+INTRODUCTION"),
    book("neemias", "Neemias", "Nehemiah", "Ne", "NEH.json", 3, r"THE BOOK OF NEHEMIAH"),
    book("ester", "Ester", "Esther", "Et", "EST.json", 3, r"THE BOOK OF ESTHER"),
    book("jo", "Jó", "Job", "Jó", "JOB.json", 3, r"THE BOOK OF JOB"),
    book("salmos", "Salmos", "Psalms", "Sl", "PSA.json", 3, r"THE BOOK OF PSALMS"),
    book("proverbios", "Provérbios", "Proverbs", "Pv", "PRO.json", 3, r"THE PROVERBS"),
    book("eclesiastes", "Eclesiastes", "Ecclesiastes", "Ec", "ECC.json", 3, r"ECCLESIASTES OR THE PREACHER"),
    book("cantico-dos-canticos", "Cântico dos Cânticos", "Song of Solomon", "Ct", "SNG.json", 3, r"THE SONG OF SOLOMON"),
    book("isaias", "Isaías", "Isaiah", "Is", "ISA.json", 4, r"THE BOOK OF THE PROPHET ISAIAH"),
    book("jeremias", "Jeremias", "Jeremiah", "Jr", "JER.json", 4, r"THE BOOK OF THE PROPHET JEREMIAH"),
    book("lamentacoes", "Lamentações", "Lamentations", "Lm", "LAM.json", 4, r"THE LAMENTATIONS OF JEREMIAH"),
    book("ezequiel", "Ezequiel", "Ezekiel", "Ez", "EZK.json", 4, r"THE BOOK OF THE PROPHET EZEKIEL"),
    book("daniel", "Daniel", "Daniel", "Dn", "DAN.json", 4, r"THE BOOK OF THE PROPHET DANIEL"),
    book("oseias", "Oseias", "Hosea", "Os", "HOS.json", 4, r"\bHOSEA\b\s+INTRODUCTION"),
    book("joel", "Joel", "Joel", "Jl", "JOL.json", 4, r"\bJOEL\b\s+INTRODUCTION"),
    book("amos", "Amós", "Amos", "Am", "AMO.json", 4, r"\bAMOS\b\s+INTRODUCTION"),
    book("obadias", "Obadias", "Obadiah", "Ob", "OBA.json", 4, r"\bOBADIAH\b\s+INTRODUCTION"),
    book("jonas", "Jonas", "Jonah", "Jn", "JON.json", 4, r"\bJONAH\b\s+INTRODUCTION"),
    book("miqueias", "Miqueias", "Micah", "Mq", "MIC.json", 4, r"\bMICAH\b\s+INTRODUCTION"),
    book("naum", "Naum", "Nahum", "Na", "NAM.json", 4, r"\bNAHUM\b\s+INTRODUCTION"),
    book("habacuque", "Habacuque", "Habakkuk", "Hc", "HAB.json", 4, r"\bHABAKKUK\b\s+INTRODUCTION"),
    book("sofonias", "Sofonias", "Zephaniah", "Sf", "ZEP.json", 4, r"\bZEPHANIAH\b\s+INTRODUCTION"),
    book("ageu", "Ageu", "Haggai", "Ag", "HAG.json", 4, r"\bHAGGAI\b\s+INTRODUCTION"),
    book("zacarias", "Zacarias", "Zechariah", "Zc", "ZEC.json", 4, r"\bZECHARIAH\b\s+INTRODUCTION"),
    book("malaquias", "Malaquias", "Malachi", "Ml", "MAL.json", 4, r"\bMALACHI\b\s+INTRODUCTION"),
    book("mateus", "Mateus", "Matthew", "Mt", "MAT.json", 5, r"THE GOSPEL ACCORDING TO ST MATTHEW"),
    book("marcos", "Marcos", "Mark", "Mc", "MRK.json", 5, r"THE GOSPEL ACCORDING TO ST MARK"),
    book("lucas", "Lucas", "Luke", "Lc", "LUK.json", 5, r"THE GOSPEL ACCORDING TO ST LUKE"),
    book("joao", "João", "John", "Jo", "JHN.json", 5, r"THE GOSPEL ACCORDING TO ST JOHN"),
    book("atos", "Atos", "Acts", "At", "ACT.json", 6, r"THE ACTS OF THE APOSTLES"),
    book("romanos", "Romanos", "Romans", "Rm", "ROM.json", 6, r"THE EPISTLE OF PAUL THE APOSTLE TO THE ROMANS"),
    book("1-corintios", "1 Coríntios", "1 Corinthians", "1Co", "1CO.json", 6, r"THE FIRST EPISTLE OF PAUL THE APOSTLE TO THE CORINTHIANS"),
    book("2-corintios", "2 Coríntios", "2 Corinthians", "2Co", "2CO.json", 6, r"THE SECOND EPISTLE OF PAUL THE APOSTLE TO THE CORINTHIANS"),
    book("galatas", "Gálatas", "Galatians", "Gl", "GAL.json", 6, r"THE EPISTLE OF PAUL THE APOSTLE TO THE GALATIANS"),
    book("efesios", "Efésios", "Ephesians", "Ef", "EPH.json", 6, r"THE EPISTLE OF PAUL THE APOSTLE TO THE EPHESIANS"),
    book("filipenses", "Filipenses", "Philippians", "Fp", "PHP.json", 7, r"THE EPISTLE OF PAUL THE APOSTLE TO THE PHILIPPIANS"),
    book("colossenses", "Colossenses", "Colossians", "Cl", "COL.json", 7, r"THE EPISTLE OF PAUL THE APOSTLE TO THE COLOSSIANS"),
    book("1-tessalonicenses", "1 Tessalonicenses", "1 Thessalonians", "1Ts", "1TH.json", 7, r"THE FIRST EPISTLE OF PAUL THE APOSTLE TO THE THESSALONIANS"),
    book("2-tessalonicenses", "2 Tessalonicenses", "2 Thessalonians", "2Ts", "2TH.json", 7, r"THE SECOND EPISTLE OF PAUL THE APOSTLE TO THE THESSALONIANS"),
    book("1-timoteo", "1 Timóteo", "1 Timothy", "1Tm", "1TI.json", 7, r"THE FIRST EPISTLES? OF PAUL THE APOSTLE TO TIMOTHY"),
    book("2-timoteo", "2 Timóteo", "2 Timothy", "2Tm", "2TI.json", 7, r"THE SECOND EPISTLE OF PAUL THE APOSTLE TO TIMOTHY"),
    book("tito", "Tito", "Titus", "Tt", "TIT.json", 7, r"THE EPISTLE OF PAUL TO TITUS"),
    book("filemom", "Filemom", "Philemon", "Fm", "PHM.json", 7, r"THE EPISTLE OF PAUL TO PHILEMON"),
    book("hebreus", "Hebreus", "Hebrews", "Hb", "HEB.json", 7, r"THE EPISTLE OF PAUL THE APOSTLE TO THE HEBREWS"),
    book("tiago", "Tiago", "James", "Tg", "JAS.json", 7, r"THE GENERAL EPISTLE OF JAMES"),
    book("1-pedro", "1 Pedro", "1 Peter", "1Pe", "1PE.json", 7, r"THE FIRST EPISTLE GENERAL OF PETER"),
    book("2-pedro", "2 Pedro", "2 Peter", "2Pe", "2PE.json", 7, r"THE SECOND EPISTLE GENERAL OF PETER"),
    book("1-joao", "1 João", "1 John", "1Jo", "1JN.json", 7, r"THE FIRST EPISTLE GENERAL OF JOHN"),
    book("2-joao", "2 João", "2 John", "2Jo", "2JN.json", 7, r"THE SECOND EPISTLE GENERAL OF JOHN"),
    book("3-joao", "3 João", "3 John", "3Jo", "3JN.json", 7, r"THE THIRD EPISTLE GENERAL OF JOHN"),
    book("judas", "Judas", "Jude", "Jd", "JUD.json", 7, r"THE GENERAL EPISTLE OF JUDE"),
    book("apocalipse", "Apocalipse", "Revelation", "Ap", "REV.json", 7, r"THE REVELATION OF ST JOHN THE DIVINE"),
]


BOOK_BY_ID = {item["id"]: item for item in BOOKS}


# Editorial PDF pages where each commentary book begins.  These coordinates are
# build-only data: generated JSON deliberately omits PDF and page references.
SOURCE_PAGES = {
    "genesis": 159, "exodo": 436, "levitico": 627, "numeros": 734, "deuteronomio": 840,
    "josue": 148, "juizes": 271, "rute": 388, "1-samuel": 409, "2-samuel": 547,
    "1-reis": 649, "2-reis": 763,
    "1-cronicas": 86, "2-cronicas": 163, "esdras": 249, "neemias": 318, "ester": 377,
    "jo": 407, "salmos": 538, "proverbios": 833, "eclesiastes": 900,
    "cantico-dos-canticos": 950,
    "isaias": 59, "jeremias": 309, "lamentacoes": 482, "ezequiel": 502, "daniel": 649,
    "oseias": 796, "joel": 846, "amos": 860, "obadias": 891, "jonas": 897,
    "miqueias": 911, "naum": 931, "habacuque": 940, "sofonias": 952, "ageu": 961,
    "zacarias": 969, "malaquias": 1000,
    "mateus": 258, "marcos": 582, "lucas": 677, "joao": 912,
    "atos": 89, "romanos": 479, "1-corintios": 689, "2-corintios": 871,
    "galatas": 989, "efesios": 1055,
    "filipenses": 110, "colossenses": 161, "1-tessalonicenses": 205,
    "2-tessalonicenses": 246, "1-timoteo": 270, "2-timoteo": 313, "tito": 345,
    "filemom": 366, "hebreus": 377, "tiago": 503, "1-pedro": 557, "2-pedro": 609,
    "1-joao": 642, "2-joao": 710, "3-joao": 717, "judas": 724, "apocalipse": 737,
}

for item in BOOKS:
    item["sourcePage"] = SOURCE_PAGES[item["id"]]
