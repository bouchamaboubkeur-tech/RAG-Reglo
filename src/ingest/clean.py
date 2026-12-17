"""Clean extracted markdown files from data/extracted/ into data/clean/.

Docs 01-09: original rules (unchanged, output identical to the previous version).
Docs 10-17: new rules, enabled per document through flags (see NEW_COMMON / RULES below).
"""

import copy
import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

from src.config import CLEAN_DIR, DOCS_CSV, EXTRACTED_DIR, ROOT

DATE_KW_RE = re.compile(
    r"(?:^|[\W_])(?:adoptée?s?|votée?s?|modifiée?s?|approuvée?s?)(?=$|[\W_])|Conseil|(?:^|[\W_])Date\s*:",
    re.IGNORECASE,
)

# Page-number patterns checked ONLY within first/last 3 non-empty lines of a page.
PAGE_NUM_PATTERNS = [
    re.compile(r"^\d+/\d+$"),
    re.compile(r"^Page\s+\*{0,2}\d+\*{0,2}\s+sur\s+\*{0,2}\d+\*{0,2}$", re.IGNORECASE),
    re.compile(r"^\*{0,2}\d+\*{0,2}$"),
]

DOC_01_ARTICLE_MAP = {
    "Préambule": 1,
    "Attributions": 2,
    "Composition du conseil d'administration": 3,
    "Durée des mandats": 4,
    "Invités": 5,
    "Remplacement d'un élu en cours de mandat et renouvellement du conseil d'administration": 6,
    "Présidence du conseil d'administration": 7,
    "Bureau du conseil d'administration": 8,
    "Réunion préparatoire du conseil d'administration": 9,
    "Commissions du conseil d'administration": 10,
    "Administration des séances du conseil d'administration, des réunions du bureau du conseil d'administration et des réunions préparatoires au conseil d'administration": 11,
    "Convocations et ordre du jour": 12,
    "Quorum": 13,
    "Caractère non public des débats et huis-clos": 14,
    "Déroulement des débats": 15,
    "Représentation": 16,
    "Déroulement des votes": 17,
    "Procès-verbal et publicité des délibérations": 18,
    "Objet": 19,
    "Convocation des membres": 20,
    "Modalités de la consultation": 21,
    "Modalités de délibération par échanges écrits": 22,
    "Modalités de délibération par un outil de téléconférence": 23,
    "Formalisation de la délibération et mesures de publicité": 24,
    "Adoption et modifications du règlement intérieur": 25,
}

SECTEURS_TABLE_SENTENCES = {
    "04": (
        r"\|\*\*Secteurs\*\*\|\*\*Enseignants/EC collège\*\*\s*\*\*A\*\*\|\*\*Enseignants/EC Collège B\*\*\|\*\*Usagers\*\*\|\n"
        r"\|---\|---\|---\|---\|\n"
        r"\|Sciences et ingénierie\|3\|3\|3\|\n"
        r"\|Sciences de la vie et de\|2\|2\|2\|\n"
        r"\|la santé\|\|\|\|\n"
        r"\|Sciences de la société et humanités\|2\|2\|2\|",
        "Sciences et ingénierie : Enseignants/EC collège A : 3 ; Enseignants/EC Collège B : 3 ; Usagers : 3.\n"
        "Sciences de la vie et de la santé : Enseignants/EC collège A : 2 ; Enseignants/EC Collège B : 2 ; Usagers : 2.\n"
        "Sciences de la société et humanités : Enseignants/EC collège A : 2 ; Enseignants/EC Collège B : 2 ; Usagers : 2.",
    ),
    "05": (
        r"\|\*\*Secteurs\*\*\|\*\*Enseignants/EC collège A\*\*\|\*\*Enseignants/EC Collège B\*\*\|\*\*Usagers\*\*\|\n"
        r"\|---\|---\|---\|---\|\n"
        r"\|Sciences et Ingénierie\|3\|3\|3\|\n"
        r"\|Sciences de la Vie et de\|2\|2\|2\|\n"
        r"\|la santé\|\|\|\|\n"
        r"\|Sciences de la société et\|2\|2\|2\|\n"
        r"\|humanités\|\|\|\|",
        "Sciences et Ingénierie : Enseignants/EC collège A : 3 ; Enseignants/EC Collège B : 3 ; Usagers : 3.\n"
        "Sciences de la Vie et de la santé : Enseignants/EC collège A : 2 ; Enseignants/EC Collège B : 2 ; Usagers : 2.\n"
        "Sciences de la société et humanités : Enseignants/EC collège A : 2 ; Enseignants/EC Collège B : 2 ; Usagers : 2.",
    ),
}

# ---------------------------------------------------------------------------
# New-document helpers / constants (docs 10-17)
# ---------------------------------------------------------------------------

CFVU_FOOTER = ("footer_cfvu_vote", re.compile(r"^Vot[ée]e? en CFVU du \d{1,2}/\d{1,2}/\d{4}$"))
TOC_HEADING_RE = re.compile(r"^#{1,6}\s*\**\s*table des mati[èe]res\s*\**\s*$", re.IGNORECASE)

SUP_RE = re.compile(r"<sup>(\d{1,2})</sup>")
FN_START_CHARS = "A-ZÀÂÉÈÊÎÔÙÛÇ"
FN_QUOTED_RE = re.compile(r"^>\s*(\d{1,2})(?!\d)\s*(\S.*)$")
FN_PLAIN_RE = re.compile(rf"^(\d{{1,2}})\s+(?=[{FN_START_CHARS}])(.+)$")

TERMINAL_PUNCT = (".", "!", "?", ";", ":", "»", "”", '"', ")", "…", "]")
NUM_HEAD_RE = re.compile(r"^(\d+(?:\.\d+)*\.?)\s*(\S.*)$")

TEXT_FIXES = [
    (r"Paris-\s*Saclay", "Paris-Saclay"),
    (r"wpcontent", "wp-content"),
    (r"\bcidessous\b", "ci-dessous"),
    (r"établissementcomposante", "établissement-composante"),
    (r"\bcelui-\s*ci\b", "celui-ci"),
    (r"\bceluici\b", "celui-ci"),
    (r"\bbienfondé\b", "bien-fondé"),
    (r"\brendezvous\b", "rendez-vous"),
    (r"\baprèsmidi\b", "après-midi"),
    (r"\bsoustitre\b", "sous-titre"),
    (r"\bpardessus\b", "par-dessus"),
    (r"\bpardessous\b", "par-dessous"),
    (r"\bavantgarde\b", "avant-garde"),
    (r"\barrièreplan\b", "arrière-plan"),
    (r"\bcontreargument\b", "contre-argument"),
    (r"\bentretemps\b", "entre-temps"),
    (r"”\.\s*»", "”."),
]

NEW_COMMON = {
    "top_remove": [],
    "bottom_remove": [CFVU_FOOTER],
    "top_strip_prefix": [],
    "toc_pages": set(),
    "toc_tables": True,
    "footnotes": True,
    "demote_lowercase_headings": True,
    "drop_empty_pages": True,
    "merge_page_breaks": True,
    "extra_normalization": True,
}

RULES = {
    "01": {
        "top_remove": [],
        "bottom_remove": [("dash_rule", re.compile(r"^_*-{3,}_*$"))],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "convert_01_headings": True,
    },
    "02": {"top_remove": [], "bottom_remove": [], "top_strip_prefix": [], "toc_pages": set()},
    "03": {
        "top_remove": [],
        "bottom_remove": [("dash_rule", re.compile(r"^-{5,}$"))],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "fix_titre1_hash": True,
    },
    "04": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [],
        "toc_pages": {2, 3, 4},
        "merge_article_32": True,
        "hash_bold_headings": True,
        "secteurs_table": True,
    },
    "05": {
        "top_remove": [("header_ri_eupcps", re.compile(r"^\*\*RI EUPCPS\*\*$"))],
        "bottom_remove": [
            ("footer_date", re.compile(r"^Date\s*:\s*21/04/2020$")),
            ("footer_date_p1", re.compile(r"^21/04/2020$")),
        ],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "secteurs_table": True,
    },
    "06": {
        "top_remove": [
            (
                "header_statuts_epsud",
                re.compile(r"^Statuts de l['’]école polytechnique de l['’]Université Paris-Sud$"),
            ),
        ],
        "bottom_remove": [
            (
                "footer_adopte_epsud",
                re.compile(
                    r"^Texte adopté au Conseil de l['’]EPSUD du 19 mars 2013 et au CA de l['’]unversité du 2 avril 2013$"
                ),
            ),
        ],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "merge_06_title": True,
    },
    "07": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [
            ("header_statuts_ca", re.compile(r"^Statuts votés en CA du 14/03/2023(?:\s+(.*))?$")),
        ],
        "toc_pages": set(),
        "hash_07_headings": True,
    },
    "08": {"top_remove": [], "bottom_remove": [], "top_strip_prefix": [], "toc_pages": set(), "hash_7a": True},
    "09": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "fix_09_bullet_heading": True,
    },
    "10": {
        **NEW_COMMON,
        "top_remove": [("header_version_cfvu", re.compile(r"^->\s*Version for CFVU of .+$"))],
        "bottom_remove": [],
        "heading_map": {
            "General": 2,
            "Invigilation": 4,
            "Reports and handling of answer booklets": 4,
            "Plagiarism": 4,
            "Fraud": 4,
            "Disciplinary proceedings": 4,
        },
    },
    "11": {
        **NEW_COMMON,
        "heading_merges": [
            (
                r"(?m)^(## 5\.1\. MODALITES DE CONTROLE DES CONNAISSANCES DES ENSEIGNEMENTS DE LA PARTIE)[ \t]*\n+### LICENCE[ \t]*$",
                r"\1 LICENCE",
            ),
        ],
        "join_bullets": [
            ("les coefficients de pondération", "appliqués correspondant"),
            ("dans un rapport", "de 1 à 3 sur l'ensemble de la maquette."),
            ("des unités", "d'enseignements et peuvent"),
            ("pour le calcul", "de la note finale d'UE si l'UE"),
            ("ou de l'UMA", "référente de la LDD"),
            ("sur les UE complémentaires non", "acquises"),
            ("avec transfert", "d'ECTS et éventuellement"),
            ("associées par", "année."),
            ("établissement-", "composante ou Université membre associée référente"),
            ("Formation Continue", "et/ ou Formation en Apprentissage"),
            ("via son SI", "SCOL"),
            ("partagent les mêmes", "prérequis et les mêmes objectifs"),
            ("d'un même", "programme pédagogique"),
        ],
        "numbered_headings": True,
        "report_suspect_bullets": True,
        "heading_map": {
            "OBJET DU DOCUMENT ET CHAMPS D'APPLICATION": 2,
            "Définition": 4,
            "Conséquences selon le type d'évaluation": 4,
            "ELEMENT DE FORMATION": 2,
            "NOTION DE PROGRAMME PEDAGOGIQUE": 2,
            "MAQUETTE ET MODALITÉS DE CONTRÔLE DES CONNAISSANCES ET COMPÉTENCES (MC2C)": 2,
            "TYPES D'ÉVALUATION": 2,
            "Évaluation continue intégrale (ECI)": 3,
            "Évaluation continue non intégrale (ECT)": 3,
            "- Évaluation non continue (ET)": 3,
            "NIVEAU DE DÉFINITION DES RÈGLES DE VALIDATION": 2,
            "- Niveau de la mention": 3,
            "- Niveau de l'élément de formation (EF)": 3,
            "Niveau de l'unité d'enseignement (UE)": 3,
            "Les règles de compensations": 4,
            "Mention au diplôme": 2,
            "Délivrance du diplôme": 2,
        },
    },
    "12": {
        **NEW_COMMON,
        "bottom_remove": [],
        "toc_tables": False,
        "footnotes": False,
        "hash_bold_article_12": True,
        "strip_heading_bold": True,
    },
    "13": {
        **NEW_COMMON,
        "heading_map": {
            "Surveillance": 4,
            "Procès-verbal et traitement des copies": 4,
            "Le plagiat": 4,
            "La fraude": 4,
            "Procédure disciplinaire": 4,
            "RECOURS": 3,
            "STRUCTURE ET FONCTIONNEMENT DES JURYS DE DIPLOMATION": 3,
            "REGLES RELATIVES A LA COMMUNICATION DES SUJETS D'EXAMEN A L'ISSUE DES EPREUVES": 3,
        },
    },
    "14": {
        **NEW_COMMON,
        "numbered_headings": True,
        "heading_map": {
            "ANNEXE - DEFINITION D'UN ELEMENT DE FORMATION": 1,
            "NOTION DE PROGRAMME PEDAGOGIQUE": 2,
            "NOTION DE MAQUETTE ET MODALITES DE CONTROLE DES CONNAISSANCES ET COMPETENCES (MC2C)": 2,
        },
    },
}

# 15, 16, 17 are byte-identical to 12, 13, 10 in the files received; deep-copy so
# future mutations of one doc do not silently affect the other.
RULES["15"] = copy.deepcopy(RULES["12"])
RULES["16"] = copy.deepcopy(RULES["13"])
RULES["17"] = copy.deepcopy(RULES["10"])


def load_documents_csv() -> dict[str, dict]:
    """Load optional documents.csv with zero-padded 2-digit doc_id keys."""
    if not DOCS_CSV.exists():
        return {}
    docs = {}
    with DOCS_CSV.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, skipinitialspace=True):
            did = str(row.get("doc_id", "")).strip().zfill(2)
            if not did or did == "00":
                continue
            docs[did] = row
    return docs


def parse_pages(raw_md: str) -> list[tuple[int, str]]:
    """Split extracted markdown into (page_number, page_text) pairs."""
    parts = re.split(r"(?m)^<!-- page (\d+) -->\n", raw_md)
    return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts), 2)]


def collect_version_date_candidates(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Collect lines matching adoption/vote/modification/approval/Conseil/Date keywords."""
    hits = []
    for pnum, ptext in pages:
        for ln in ptext.splitlines():
            if not ln.strip().startswith("|") and DATE_KW_RE.search(ln):
                hits.append((pnum, ln.strip()))
    return hits


# ---------------------------------------------------------------------------
# Page-level helpers for the new documents
# ---------------------------------------------------------------------------


def split_merged_footnotes(num: int, text: str, refs: set[int] | None = None) -> dict[int, str]:
    """Split footnotes that the PDF merged on a single line ("11 text... 12 Text...").

    When ``refs`` is provided, the next footnote number is taken from that set
    (handles non-consecutive numbering); otherwise ``num + 1`` is assumed.
    """
    notes: dict[int, str] = {}
    cur, buf = num, text
    while True:
        if refs is not None:
            candidates = sorted(r for r in refs if r > cur)
            nxt = candidates[0] if candidates else None
        else:
            nxt = cur + 1
        if nxt is None:
            break
        m = re.search(rf"\s{nxt}\s+(?=[{FN_START_CHARS}])", buf)
        if not m:
            break
        notes[cur] = buf[: m.start()].strip()
        buf = buf[m.end():]
        cur = nxt
    notes[cur] = buf.strip()
    return notes


def process_footnotes(ptext: str, counts: Counter) -> str:
    """Inline page footnotes where they are cited.

    Also consumes multi-line footnote continuations (lines that do not start a
    new footnote and are not blank). Continuation lines stay attached to the
    footnote text.
    """
    refs = {int(n) for n in SUP_RE.findall(ptext)}
    if not refs:
        return ptext

    lines = ptext.splitlines()
    ne_idx = [i for i, ln in enumerate(lines) if ln.strip()]
    zone = ne_idx[-15:]
    notes: dict[int, str] = {}
    drop: set[int] = set()

    for pos, i in enumerate(zone):
        s = lines[i].strip()
        m = FN_QUOTED_RE.match(s) or FN_PLAIN_RE.match(s)
        if m and int(m.group(1)) in refs:
            num = int(m.group(1))
            parts = [m.group(2)]
            drop.add(i)
            for j in zone[pos + 1:]:
                ns = lines[j].strip()
                if FN_QUOTED_RE.match(ns) or FN_PLAIN_RE.match(ns):
                    break
                if not ns:
                    break
                parts.append(ns)
                drop.add(j)
            notes.update(split_merged_footnotes(num, " ".join(parts), refs))

    out: list[str] = []
    for i, ln in enumerate(lines):
        if i in drop:
            continue
        if SUP_RE.search(ln):
            if ln.lstrip().startswith("#"):
                nums = [int(n) for n in SUP_RE.findall(ln)]
                out.append(re.sub(r"\s*<sup>\d{1,2}</sup>", "", ln))
                for n in nums:
                    if n in notes:
                        out.extend(["", f"Note {n} : {notes[n]}"])
                        counts["footnotes_inlined"] += 1
                    else:
                        counts["footnote_refs_unresolved"] += 1
                continue

            def repl(m: re.Match) -> str:
                n = int(m.group(1))
                punct = m.group(3)
                if n in notes:
                    counts["footnotes_inlined"] += 1
                    body = f" [note {n}: {notes[n]}]"
                else:
                    counts["footnote_refs_unresolved"] += 1
                    body = f" [note {n}]"
                return body + (punct if punct else (" " if m.group(2) else ""))

            ln = re.sub(r"\s*<sup>(\d{1,2})</sup>( *)([.,;:)]?)", repl, ln)
        out.append(ln)
    return "\n".join(out)


def remove_toc_tables(ptext: str, counts: Counter) -> str:
    """Remove table-of-contents tables (rows with dot leaders) and their heading."""
    lines = ptext.splitlines()
    out: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if TOC_HEADING_RE.match(s):
            counts["toc_heading_removed"] += 1
            i += 1
            continue
        if s.startswith("|"):
            j = i
            while j < n and lines[j].strip().startswith("|"):
                j += 1
            block = lines[i:j]
            rows = [r for r in block if not re.match(r"^\|[\s:|-]+\|?$", r.strip())]
            dotted = sum(1 for r in rows if re.search(r"\.{5,}", r))
            if rows and dotted >= 0.5 * len(rows):
                counts["toc_lines_removed"] += len(block)
            else:
                out.extend(block)
            i = j
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def demote_lowercase_headings(ptext: str, counts: Counter) -> str:
    """A heading starting with a lowercase letter at the top of a page is a sentence continuation."""
    lines = ptext.splitlines()
    first_two = [i for i, ln in enumerate(lines) if ln.strip()][:2]
    for i in first_two:
        s = lines[i].strip()
        if re.match(r"^#{1,6}\s+[a-zà-ÿ]", s):
            lines[i] = s.lstrip("#").strip()
            counts["lowercase_headings_demoted"] += 1
    return "\n".join(lines)


def postprocess_page(text: str, rule: dict, counts: Counter) -> str:
    """Page-level rules enabled only for the new documents (no effect on docs 01-09)."""
    if rule.get("footnotes"):
        text = process_footnotes(text, counts)
    if rule.get("toc_tables"):
        text = remove_toc_tables(text, counts)
    if rule.get("demote_lowercase_headings"):
        text = demote_lowercase_headings(text, counts)
    return text


def clean_page_edges(pnum: int, ptext: str, rule: dict, counts: Counter) -> str | None:
    """Remove TOC pages and header/footer/page-number lines within first/last 3 non-empty lines."""
    if pnum in rule["toc_pages"]:
        non_empty = [ln for ln in ptext.splitlines() if ln.strip()]
        counts["toc_lines_removed"] += len(non_empty)
        return None

    lines = ptext.splitlines()
    ne_indices = [i for i, ln in enumerate(lines) if ln.strip()]
    top_idxs = set(ne_indices[:3])
    bot_idxs = set(ne_indices[-3:]) if ne_indices else set()
    to_drop = set()

    for idx in sorted(top_idxs):
        stripped = lines[idx].strip()
        matched_prefix = False
        for rule_name, pat in rule["top_strip_prefix"]:
            m = pat.match(stripped)
            if m:
                rest = (m.group(1) or "").strip()
                counts[rule_name] += 1
                if rest:
                    lines[idx] = rest
                else:
                    to_drop.add(idx)
                matched_prefix = True
                break
        if matched_prefix:
            # Do NOT re-apply top_remove / page-number patterns to the remainder.
            continue

        for rule_name, pat in rule["top_remove"]:
            if pat.match(stripped):
                counts[rule_name] += 1
                to_drop.add(idx)
                break
        if idx in to_drop:
            continue
        for pat in PAGE_NUM_PATTERNS:
            if pat.match(stripped):
                counts["page_number_removed"] += 1
                to_drop.add(idx)
                break

    for idx in sorted(bot_idxs):
        if idx in to_drop:
            continue
        stripped = lines[idx].strip()
        matched = False
        for rule_name, pat in rule["bottom_remove"]:
            if pat.match(stripped):
                counts[rule_name] += 1
                to_drop.add(idx)
                matched = True
                break
        if matched:
            continue
        for pat in PAGE_NUM_PATTERNS:
            if pat.match(stripped):
                counts["page_number_removed"] += 1
                to_drop.add(idx)
                break

    kept = [ln.rstrip() for i, ln in enumerate(lines) if i not in to_drop]
    text = "\n".join(kept)
    text = postprocess_page(text, rule, counts)
    if rule.get("drop_empty_pages") and not text.strip():
        return None
    return text


def merge_page_breaks(pages: list[list], counts: Counter) -> None:
    """Re-join a sentence cut by a page break (in place)."""
    for k in range(1, len(pages)):
        la = pages[k - 1][1].rstrip().splitlines()
        lb = pages[k][1].lstrip().splitlines()
        if not la or not lb:
            continue
        last = la[-1].rstrip()
        first = lb[0].strip()
        if (
            last
            and not last.lstrip().startswith(("#", "|", ">", "<!--"))
            and not last.endswith(TERMINAL_PUNCT)
            and re.match(r"^[a-zà-ÿ]", first)
        ):
            sep = "" if last.endswith("-") else " "
            la[-1] = last + sep + first
            pages[k - 1][1] = "\n".join(la)
            pages[k][1] = "\n".join(lb[1:]).lstrip("\n")
            counts["page_break_merged"] += 1


# Heuristic for re-joining words hyphenated at a line break.
# French compounds (peut-être, rendez-vous, sous-titre, …) must keep their
# hyphen; arbitrary word-wrap (évalua-tion → évaluation) must lose it.
_VOWELS = set("aeiouyàâäéèêëîïôöùûü")


def _fix_hyphen_break(m: re.Match) -> str:
    first, second = m.group(1), m.group(2)
    if len(first) <= 2 or len(second) <= 2:
        return f"{first}-{second}"
    fl = first[-1].lower()
    sf = second[0].lower()
    if fl in _VOWELS and sf not in _VOWELS:
        return first + second            # évalua-tion → évaluation
    if fl not in _VOWELS and sf in _VOWELS:
        return f"{first}-{second}"       # peut-être, rendez-vous
    return first + second                 # ambiguous → join; TEXT_FIXES repairs known compounds


def apply_general_normalization(text: str, counts: Counter) -> str:
    """Apply document-wide general text normalization without rewriting wording."""
    text, n_mark = re.subn(r"</?mark>", "", text)
    counts["mark_tags_removed"] += n_mark

    text, n_br = re.subn(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    counts["br_replaced"] += n_br

    n_nbsp = text.count("\u00a0") + text.count("\u202f")
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    counts["nbsp_normalized"] += n_nbsp

    n_apos = text.count("\u2019") + text.count("\u2018")
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    counts["apostrophes_normalized"] += n_apos

    # Lowercase word broken at a line break with a hyphen.
    text, n_hyph = re.subn(
        r"(\w+)-[ \t]*\n+[ \t]*([a-zàâäéèêëîïôöùûüç]\w*)",
        _fix_hyphen_break,
        text,
    )
    counts["hyphen_breaks_processed"] += n_hyph
    # Uppercase compounds (Paris-Saclay, Jean-Michel, …): keep the hyphen.
    text, n_hyph_up = re.subn(
        r"(\w+)-[ \t]*\n+[ \t]*([A-ZÀÂÉÈÊÎÔÙÛÇ]\w*)",
        r"\1-\2",
        text,
    )
    counts["hyphen_breaks_uppercase_fixed"] += n_hyph_up

    n_pua = text.count("\uf0b7") + text.count("\uf0d8")
    if n_pua:
        counts["pua_bullets_normalized"] += n_pua
        text = text.replace("\uf0d8 ", "- ").replace("\uf0d8", "-")

    text, n_blank = re.subn(r"\n{4,}", "\n\n", text)
    counts["blank_runs_collapsed"] += n_blank
    return text


def apply_extra_normalization(text: str, counts: Counter) -> str:
    """Extra normalization for docs 10-17 (runs after apply_general_normalization)."""
    text, n = re.subn(r"(?<![aeiouAEIOU])\u0300", "", text)
    counts["stray_combining_removed"] += n
    text = unicodedata.normalize("NFC", text)

    text, n = re.subn(r"</?u>", "", text)
    counts["u_tags_removed"] += n

    text, n1 = re.subn(r"(?m)^(#{1,6}\s+)•\s*", r"\1", text)
    text, n2 = re.subn(r"(?m)^(\s*)•\s*", r"\1- ", text)
    counts["bullets_normalized"] += n1 + n2

    for pat, rep in TEXT_FIXES:
        text, n = re.subn(pat, rep, text)
        counts["text_fixes"] += n

    text, n = re.subn(r"(?<=\S) {2,}(?=\S)", " ", text)
    counts["double_spaces_collapsed"] += n
    text, n = re.subn(r"(?<=\S) +([,.])(?=\s|\Z)", r"\1", text)
    counts["space_before_punct_fixed"] += n
    return text


def _upper_ratio(s: str) -> float:
    letters = [c for c in s if c.isalpha()]
    return sum(c.isupper() for c in letters) / len(letters) if letters else 0.0


def normalize_numbered_headings(text: str, counts: Counter) -> str:
    """Give numbered ALL-CAPS headings a consistent level: 1. → #, 1.1 → ##, 1.1.1 → ###."""
    out = []
    for ln in text.splitlines():
        raw = ln.strip()
        if raw and not raw.startswith(("|", "<!--", ">")):
            core = re.sub(r"^#{1,6}\s*", "", raw).replace("**", "").strip()
            is_bullet = core.startswith("- ")
            if is_bullet:
                core = core[2:].strip()
            m = NUM_HEAD_RE.match(core)
            if m:
                num, title = m.groups()
                depth = num.rstrip(".").count(".") + 1
                if (
                    len(title) >= 8
                    and _upper_ratio(title) >= 0.75
                    and not re.search(r"[≤≥<>=]", title)
                    and not (is_bullet and depth == 1)
                ):
                    new = "#" * min(depth, 3) + f" {num} {title}"
                    if new != raw:
                        counts["numbered_headings_normalized"] += 1
                    ln = new
        out.append(ln)
    return "\n".join(out)


def apply_heading_map(text: str, hmap: dict[str, int], counts: Counter) -> str:
    """Force the level of known headings.

    Keys starting with "- " only match bullet lines.  Numbered headings are
    also matched with the numeric prefix stripped, and a bulleted heading
    matches an un-bulleted key (and vice-versa) so the map is tolerant to
    extraction inconsistencies.
    """
    norm = {k.casefold().rstrip(" :"): v for k, v in hmap.items()}
    out = []
    for ln in text.splitlines():
        raw = ln.strip()
        if raw and not raw.startswith(("|", "<!--")):
            is_bullet = raw.startswith("- ")
            core = re.sub(r"^(?:#{1,6}\s*|-\s+)", "", raw).replace("**", "").strip()
            core = re.sub(r"^•\s*", "", core)
            cf = core.casefold().rstrip(" :")
            no_num = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", cf)
            candidates = []
            if is_bullet:
                candidates.append("- " + cf)
            candidates.append(cf)
            if no_num != cf:
                if is_bullet:
                    candidates.append("- " + no_num)
                candidates.append(no_num)
            lvl = None
            for k in candidates:
                if k in norm:
                    lvl = norm[k]
                    break
            if lvl:
                new = "#" * lvl + " " + core
                if new != raw:
                    counts["headings_normalized"] += 1
                ln = new
        out.append(ln)
    return "\n".join(out)


def find_suspect_split_bullets(text: str) -> list[str]:
    """Report bullets that probably continue the previous bullet (for manual review)."""
    pat = re.compile(r"(?m)^(- .+[^.;:,!?)\]»”])[ \t]*\n\n(- [a-zà-ÿ].*)$")
    return [f"{a[:60]} || {b[:60]}" for a, b in pat.findall(text)]


def apply_doc_structural_rules(doc_id: str, text: str, rule: dict, counts: Counter) -> str:
    """Apply per-document heading and table normalization rules."""
    if rule.get("convert_01_headings"):
        text = text.replace(
            "## REGLEMENT INTERIEUR DU CONSEIL D'ADMINISTRATION DE L'UNIVERSITE PARIS-SACLAY",
            "# REGLEMENT INTERIEUR DU CONSEIL D'ADMINISTRATION DE L'UNIVERSITE PARIS-SACLAY",
        )
        text = text.replace(
            "# **TITRE I – L'organisation du Conseil d'Administration** Composition du conseil d'administration",
            "# **TITRE I – L'organisation du Conseil d'Administration**\n\n## Article 3 : Composition du conseil d'administration",
        )
        text = text.replace(
            "# **TITRE IV : Adoption et révision du règlement intérieur** Adoption et modifications du règlement intérieur",
            "# **TITRE IV : Adoption et révision du règlement intérieur**\n\n## Article 25 : Adoption et modifications du règlement intérieur",
        )
        text = re.sub(
            r"(?m)^Convocations et ordre du jour$",
            "## Article 12 : Convocations et ordre du jour",
            text,
        )
        text = re.sub(
            r"(?m)^## Aux termes de l'article 13 des statuts :$",
            "### Aux termes de l'article 13 des statuts :",
            text,
        )
        text = re.sub(r"(?m)^## \uf0b7\s*(.+)$", r"### \1", text)
        out_lines = []
        for ln in text.splitlines():
            if ln.startswith("## "):
                title = ln[3:].strip()
                if title in DOC_01_ARTICLE_MAP:
                    art_num = DOC_01_ARTICLE_MAP[title]
                    ln = f"## Article {art_num} : {title}"
                    counts["article_headings_normalized"] += 1
            elif ln.startswith("## Article "):
                counts["article_headings_normalized"] += 1
            out_lines.append(ln)
        text = "\n".join(out_lines)

    if rule.get("fix_titre1_hash"):
        text = re.sub(
            r"(?m)^\*\*TITRE I – L'organisation de la commission recherche du conseil académique\*\*$",
            "# **TITRE I – L'organisation de la commission recherche du conseil académique**",
            text,
        )
        counts["headings_normalized"] += 1

    if rule.get("merge_article_32"):
        text, n_m = re.subn(
            r"### \*\*Article 32 : Commission ad hoc des carrières des enseignants du périmètre\*\*\n+### \*\*employeur \(CE2D\)\*\*",
            "### **Article 32 : Commission ad hoc des carrières des enseignants du périmètre employeur (CE2D)**",
            text,
        )
        counts["split_heading_merged"] += n_m

    if rule.get("hash_bold_headings"):
        text, n_s = re.subn(r"(?m)^(\*\*SECTION [IVX]+\..+\*\*)$", r"## \1", text)
        text, n_a = re.subn(r"(?m)^(\*\*Article\b.+\*\*)$", r"### \1", text)
        counts["headings_normalized"] += n_s + n_a

    if rule.get("secteurs_table") and doc_id in SECTEURS_TABLE_SENTENCES:
        pat, repl = SECTEURS_TABLE_SENTENCES[doc_id]
        text, n_t = re.subn(pat, repl, text)
        counts["tables_linearized"] += n_t

    if rule.get("merge_06_title"):
        text, n_t = re.subn(
            r"# Statuts de\n+# l'école polytechnique de l'Université Paris-Sud",
            "# Statuts de l'école polytechnique de l'Université Paris-Sud",
            text,
        )
        counts["split_heading_merged"] += n_t

    if rule.get("hash_07_headings"):
        text, n1 = re.subn(r"(?m)^(III\. LES SECTIONS.+)$", r"## \1", text)
        text, n2 = re.subn(
            r"(?m)^((?:1\. LES SECTIONS|2\. LE DOYEN.+|2\. L'ASSEMBLÉE.+|3\. LES ORGANES.+))$",
            r"### \1",
            text,
        )
        text, n3 = re.subn(r"(?m)^(Article (?:18|24|28)\b.+)$", r"### \1", text)
        counts["headings_normalized"] += n1 + n2 + n3

    if rule.get("hash_7a"):
        text, n1 = re.subn(r"(?m)^(Article 7a\.)$", r"## \1", text)
        counts["headings_normalized"] += n1

    if rule.get("fix_09_bullet_heading"):
        text, n1 = re.subn(r"(?m)^# \uf0b7\s*(.+)$", r"- \1", text)
        text = text.replace("\uf0b7 ", "- ").replace("\uf0b7", "-")
        counts["headings_normalized"] += n1

    # ---------------- New rules (docs 10-17), enabled per document ----------------
    if rule.get("hash_bold_article_12"):
        text, n = re.subn(r"(?m)^\*\*(Article I\.\d+\b.+?)\*\*[ \t]*$", r"#### \1", text)
        counts["headings_normalized"] += n

    if rule.get("strip_heading_bold"):
        text = "\n".join(
            ln.replace("**", "") if ln.lstrip().startswith("#") else ln for ln in text.splitlines()
        )

    for pat, rep in rule.get("heading_merges", []):
        text, n = re.subn(pat, rep, text)
        counts["split_heading_merged"] += n

    for first, second in rule.get("join_bullets", []):
        sep = "" if first.endswith("-") else " "
        joined = first + sep + second
        text, n = re.subn(
            re.escape(first) + r"[ \t]*\n+[ \t]*- " + re.escape(second),
            lambda _m, j=joined: j,
            text,
        )
        counts["split_bullets_joined"] += n

    if rule.get("numbered_headings"):
        text = normalize_numbered_headings(text, counts)

    if rule.get("heading_map"):
        text = apply_heading_map(text, rule["heading_map"], counts)

    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return text


def mark_preamble(text: str) -> str:
    """Wrap text before the first article with preamble markers."""
    lines = text.splitlines()
    first_art_idx = None
    for i, ln in enumerate(lines):
        clean = re.sub(r"^(?:#+\s*|\*+|_+|<u>)+", "", ln.strip())
        if re.match(r"^(?:Article|Art\.)\b", clean, re.IGNORECASE):
            first_art_idx = i
            break
    if first_art_idx is None:
        return text

    split_idx = first_art_idx
    j = first_art_idx - 1
    while j >= 0 and not lines[j].strip():
        j -= 1
    if j >= 0:
        prev_clean = re.sub(r"^(?:#+\s*|\*+|_+|<u>)+", "", lines[j].strip())
        if re.match(r"^(?:TITRE\s+(?:I|1)|I\.)\b", prev_clean, re.IGNORECASE):
            split_idx = j

    start_idx = 0
    for i, ln in enumerate(lines):
        if ln.strip() == "<!-- page 1 -->":
            start_idx = i + 1
            break

    if split_idx <= start_idx:
        return text

    new_lines = (
        lines[:start_idx]
        + ["<!-- preamble -->"]
        + lines[start_idx:split_idx]
        + ["<!-- /preamble -->"]
        + lines[split_idx:]
    )
    return re.sub(r"\n{3,}", "\n\n", "\n".join(new_lines)).strip() + "\n"


def clean_all() -> None:
    """Clean all extracted markdown files and print per-document logs."""
    if not EXTRACTED_DIR.exists():
        print(f"ERROR: extracted directory does not exist: {EXTRACTED_DIR}")
        return
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    docs_meta = load_documents_csv()

    for md_path in sorted(EXTRACTED_DIR.glob("*.md")):
        doc_id = md_path.stem.strip().zfill(2)
        if doc_id not in RULES:
            continue
        raw = md_path.read_text(encoding="utf-8", errors="replace")
        pages = parse_pages(raw)
        rule = RULES[doc_id]
        counts = Counter()

        date_candidates = collect_version_date_candidates(pages)

        cleaned_pages: list[list] = []
        for pnum, ptext in pages:
            cpage = clean_page_edges(pnum, ptext, rule, counts)
            if cpage is not None:
                cleaned_pages.append([pnum, cpage.strip()])

        if rule.get("merge_page_breaks"):
            merge_page_breaks(cleaned_pages, counts)
            if rule.get("drop_empty_pages"):
                cleaned_pages = [p for p in cleaned_pages if p[1].strip()]

        combined = "\n".join(f"<!-- page {p} -->\n{t.strip()}\n" for p, t in cleaned_pages)
        combined = apply_general_normalization(combined, counts)
        if rule.get("extra_normalization"):
            combined = apply_extra_normalization(combined, counts)
        combined = apply_doc_structural_rules(doc_id, combined, rule, counts)
        combined = mark_preamble(combined)

        out_path = CLEAN_DIR / f"{doc_id}.md"
        out_path.write_text(combined, encoding="utf-8", newline="\n")

        csv_date = docs_meta.get(doc_id, {}).get("version_date", "N/A")
        print(f"=== {doc_id} ({len(pages)} pages, {len(raw)} -> {len(combined)} chars, csv_date={csv_date}) ===")
        print("  Removals/edits:", dict(counts))
        print(f"  Version date candidates ({len(date_candidates)}):")
        for pnum, ln in date_candidates:
            if any(k in ln.lower() for k in ("adopté", "voté", "date :", "201", "202")):
                print(f"    [p{pnum}] {ln}")
        if rule.get("report_suspect_bullets"):
            suspects = find_suspect_split_bullets(combined)
            print(f"  Suspect split bullets to review manually ({len(suspects)}):")
            for s in suspects:
                print(f"    {s}")


if __name__ == "__main__":
    clean_all()