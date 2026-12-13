"""Clean extracted markdown files from data/extracted/ into data/clean/."""

import csv
import re
from collections import Counter
from pathlib import Path

from src.config import CLEAN_DIR, DOCS_CSV, EXTRACTED_DIR, ROOT

DATE_KW_RE = re.compile(
    r"(?:^|[\W_])(?:adoptée?s?|votée?s?|modifiée?s?|approuvée?s?)(?=$|[\W_])|Conseil|(?:^|[\W_])Date\s*:",
    re.IGNORECASE,
)

# General page-number patterns checked ONLY within first 3 or last 3 non-empty lines of a page.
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

# Per-document cleaning configuration verified against data/extracted/*.md and data/raw/*.pdf.
RULES = {
    "01": {
        "top_remove": [],
        "bottom_remove": [
            ("dash_rule", re.compile(r"^_*-{3,}_*$")),
        ],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "convert_01_headings": True,
    },
    "02": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [],
        "toc_pages": set(),
    },
    "03": {
        "top_remove": [],
        "bottom_remove": [
            ("dash_rule", re.compile(r"^-{5,}$")),
        ],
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
        "top_remove": [
            ("header_ri_eupcps", re.compile(r"^\*\*RI EUPCPS\*\*$")),
        ],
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
    "08": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "hash_7a": True,
    },
    "09": {
        "top_remove": [],
        "bottom_remove": [],
        "top_strip_prefix": [],
        "toc_pages": set(),
        "fix_09_bullet_heading": True,
    },
}


def load_documents_csv() -> dict[str, dict]:
    """Load optional documents.csv with zero-padded 2-digit doc_id keys."""
    if not DOCS_CSV.exists():
        return {}
    docs = {}
    with DOCS_CSV.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, skipinitialspace=True):
            did = str(row["doc_id"]).strip().zfill(2)
            docs[did] = row
    return docs


def parse_pages(raw_md: str) -> list[tuple[int, str]]:
    """Split extracted markdown into (page_number, page_text) pairs."""
    parts = re.split(r"(?m)^<!-- page (\d+) -->\n", raw_md)
    return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts), 2)]


def collect_version_date_candidates(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Collect lines matching adoption/vote/modification/approval/Conseil/Date keywords before cleaning."""
    hits = []
    kw_re = re.compile(
        r"(?:^|[\W_])(?:adoptée?s?|votée?s?|modifiée?s?|approuvée?s?|Date\s*:)(?=$|[\W_])",
        re.IGNORECASE,
    )
    for pnum, ptext in pages:
        for ln in ptext.splitlines():
            if not ln.strip().startswith("|") and (kw_re.search(ln) or "Conseil" in ln):
                hits.append((pnum, ln.strip()))
    return hits


def clean_page_edges(
    pnum: int,
    ptext: str,
    rule: dict,
    counts: Counter,
) -> str | None:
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
        for rule_name, pat in rule["top_strip_prefix"]:
            m = pat.match(stripped)
            if m:
                rest = (m.group(1) or "").strip()
                counts[rule_name] += 1
                if rest:
                    lines[idx] = rest
                else:
                    to_drop.add(idx)
                break
        if idx in to_drop:
            continue
        stripped = lines[idx].strip()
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
    return "\n".join(kept)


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

    # Fix words hyphenated across line breaks (e.g. "évalua-\ntion")
    text, n_hyph = re.subn(r"(\w)-\s*\n+([a-zàâäéèêëîïôöùûüç])", r"\1\2", text)
    counts["hyphen_breaks_fixed"] += n_hyph

    # Normalize Wingdings/Symbol bullet characters
    n_pua = text.count("\uf0b7") + text.count("\uf0d8")
    if n_pua:
        counts["pua_bullets_normalized"] += n_pua
        text = text.replace("\uf0d8 ", "- ").replace("\uf0d8", "-")

    # Collapse 3+ consecutive blank lines down to 1 blank line
    text, n_blank = re.subn(r"\n{4,}", "\n\n", text)
    counts["blank_runs_collapsed"] += n_blank
    return text


def apply_doc_structural_rules(doc_id: str, text: str, rule: dict, counts: Counter) -> str:
    """Apply per-document heading and table normalization rules."""
    if rule.get("convert_01_headings"):
        # Document title
        text = text.replace(
            "## REGLEMENT INTERIEUR DU CONSEIL D'ADMINISTRATION DE L'UNIVERSITE PARIS-SACLAY",
            "# REGLEMENT INTERIEUR DU CONSEIL D'ADMINISTRATION DE L'UNIVERSITE PARIS-SACLAY",
        )
        # Split combined Titre + Article heading lines
        text = text.replace(
            "# **TITRE I – L'organisation du Conseil d'Administration** Composition du conseil d'administration",
            "# **TITRE I – L'organisation du Conseil d'Administration**\n\n## Article 3 : Composition du conseil d'administration",
        )
        text = text.replace(
            "# **TITRE IV : Adoption et révision du règlement intérieur** Adoption et modifications du règlement intérieur",
            "# **TITRE IV : Adoption et révision du règlement intérieur**\n\n## Article 25 : Adoption et modifications du règlement intérieur",
        )
        # Convert un-hashed Article 12 heading
        text = re.sub(
            r"(?m)^Convocations et ordre du jour$",
            "## Article 12 : Convocations et ordre du jour",
            text,
        )
        # Convert sub-headings (not articles)
        text = re.sub(
            r"(?m)^## Aux termes de l'article 13 des statuts :$",
            "### Aux termes de l'article 13 des statuts :",
            text,
        )
        text = re.sub(r"(?m)^## \uf0b7\s*(.+)$", r"### \1", text)
        # Map remaining ## article titles to ## Article N : Title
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
        text, n_s = re.subn(
            r"(?m)^(\*\*SECTION [IVX]+\..+\*\*)$",
            r"## \1",
            text,
        )
        text, n_a = re.subn(
            r"(?m)^(\*\*Article\b.+\*\*)$",
            r"### \1",
            text,
        )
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

    # Final blank-line tidy (at most one empty line between blocks)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return text


def mark_preamble(text: str) -> str:
    """Wrap text before the first article (or preceding TITRE I / I.) with preamble markers."""
    lines = text.splitlines()
    first_art_idx = None
    for i, ln in enumerate(lines):
        clean = re.sub(r"^(?:#+\s*|\*+|_+|<u>)+", "", ln.strip())
        if re.match(r"^Article\b", clean, re.IGNORECASE):
            first_art_idx = i
            break
    if first_art_idx is None:
        return text

    # If a Titre I / Section I heading immediately precedes Article 1, stop preamble before it.
    split_idx = first_art_idx
    j = first_art_idx - 1
    while j >= 0 and not lines[j].strip():
        j -= 1
    if j >= 0:
        prev_clean = re.sub(r"^(?:#+\s*|\*+|_+|<u>)+", "", lines[j].strip())
        if re.match(r"^(?:TITRE\s+(?:I|1)|I\.)\b", prev_clean, re.IGNORECASE):
            split_idx = j

    # Place <!-- preamble --> right after <!-- page 1 -->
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
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    docs_meta = load_documents_csv()

    for md_path in sorted(EXTRACTED_DIR.glob("*.md")):
        doc_id = md_path.stem.strip().zfill(2)
        if doc_id not in RULES:
            continue
        raw = md_path.read_text(encoding="utf-8")
        pages = parse_pages(raw)
        rule = RULES[doc_id]
        counts = Counter()

        date_candidates = collect_version_date_candidates(pages)

        cleaned_pages = []
        for pnum, ptext in pages:
            cpage = clean_page_edges(pnum, ptext, rule, counts)
            if cpage is not None:
                cleaned_pages.append(f"<!-- page {pnum} -->\n{cpage.strip()}\n")

        combined = "\n".join(cleaned_pages)
        combined = apply_general_normalization(combined, counts)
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


if __name__ == "__main__":
    clean_all()
