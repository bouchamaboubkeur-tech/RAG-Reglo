"""
build_dataset.py
Reads data/clean/*.md + documents.csv, writes data/chunks.jsonl and data/chunk_report.md.
Never modifies data/clean or data/raw. Safe to rerun (overwrites its own outputs).

Run:  python build_dataset.py
Needs: pip install transformers sentencepiece   (for the bge-m3 tokenizer;
       falls back to a rough word-based estimate if it cannot load)
"""
import csv
import json
import re
from pathlib import Path

from src.config import (
    CHUNK_REPORT_PATH as REPORT,
    CHUNKS_PATH as OUT,
    CLEAN_DIR as CLEAN,
    DOCS_CSV,
)

MAX_TOK = 500      # split an article above this
MIN_TOK = 60       # flag chunks below this (kept whole, only reported)
OVERLAP_TOK = 50   # repeat the last paragraph of a part if it is this short or less

# ---------------------------------------------------------------- tokenizer
try:
    from transformers import AutoTokenizer
    _tok = AutoTokenizer.from_pretrained("BAAI/bge-m3")

    def count_tokens(t):
        return len(_tok.encode(t, add_special_tokens=False))
    TOKENIZER = "bge-m3"
except Exception as e:  # no internet / not installed
    def count_tokens(t):
        return int(len(t.split()) * 1.5)
    TOKENIZER = f"APPROX (words x 1.5), bge-m3 not loaded: {type(e).__name__}"

# ---------------------------------------------------------------- patterns
SUFFIX = r"(?:bis|ter|quater|[a-z])"
NUM = rf"(?:[Pp]remier|PREMIER|1er|\d+(?:[.\-]\d+)?(?:{SUFFIX})?)"
ART_RE = re.compile(rf"^(?:Article|ARTICLE)\s+({NUM})(?:\s+(bis|ter|quater))?\s*(.*)$")
NUMBERED_RE = re.compile(r"^(\d+(?:\.\d+)+)\s+(\S.*)$")           # "4.3 Dispositions ..." (only if '#')
LEVEL_WORD = r"(?:[IVXLC]+|\d+|[Pp]remier|Ier)\b"
TITRE_RE = re.compile(rf"^(?:TITRE|Titre)\s+{LEVEL_WORD}")
CHAP_RE = re.compile(rf"^(?:CHAPITRE|Chapitre)\s+{LEVEL_WORD}")
SECT_RE = re.compile(rf"^(?:SECTION|Section)\s+{LEVEL_WORD}")
ROMAN_RE = re.compile(r"^[IVXLC]+\.\s+\S")                          # "II. LES ORGANES ..." (only if '#')
SUBSEC_RE = re.compile(r"^\d+\.\s+\S")                              # "1. LES SECTIONS" (only if '#')
ANNEX_RE = re.compile(r"^(?:ANNEXE|Annexe|ANNXEX)\b")
XREF_RE = re.compile(rf"[Aa]rticles?\s+({NUM}(?:\s*(?:,|et|ou|à)\s*{NUM})*)")
PAGE_RE = re.compile(r"^<!--\s*page\s+(\d+)\s*-->$")
TAG_RE = re.compile(r"</?(?:u|sup|sub)>")


def norm_num(s):
    s = s.strip().lower()
    return "1" if s in ("premier", "1er") else s


def strip_marks(line):
    s = line.strip()
    hashed = s.startswith("#")
    s = s.lstrip("#").strip().strip("*_ ").strip()
    return s, hashed


def classify(line):
    """Return (kind, data) or None. kind: article / annex / titre / chapitre / section."""
    s, hashed = strip_marks(line)
    if not s or (not hashed and len(s) > 120):
        return None
    m = ART_RE.match(s)
    if m:
        rest = m.group(3).strip()
        ok = (rest == "" or rest[0] in ":.-–—(«\"*_" or rest[0].isupper())
        if ok:
            num = norm_num(m.group(1) + (m.group(2) or ""))
            return "article", (num, s)
        return None  # "Article 14 prévoit que..." = a sentence, not a heading
    if hashed:
        m = NUMBERED_RE.match(s)
        if m:
            return "article", (m.group(1), s)
        if ROMAN_RE.match(s):
            return "titre", s
        if SUBSEC_RE.match(s):
            return "section", s
    if TITRE_RE.match(s):
        return "titre", s
    if CHAP_RE.match(s):
        return "chapitre", s
    if SECT_RE.match(s):
        return "section", s
    if ANNEX_RE.match(s):
        return "annex", s
    return None


# ---------------------------------------------------------------- parsing
LEVEL = {"titre": 0, "chapitre": 1, "section": 2}


def parse_doc(text):
    """Return (blocks, struct_chars, has_page_markers)."""
    blocks, path, cur = [], [None, None, None], None
    page, in_pre, struct_chars, has_pages = None, False, 0, False

    def start(btype, article=None, label=None):
        return {"type": btype, "article": article, "label": label,
                "path": [p for p in path if p], "page": page, "lines": []}

    def flush():
        nonlocal cur
        if cur and "".join(cur["lines"]).strip():
            blocks.append(cur)
        cur = None

    for raw in text.splitlines():
        line = TAG_RE.sub("", raw)
        st = line.strip()
        m = PAGE_RE.match(st)
        if m:
            page, has_pages = int(m.group(1)), True
            continue
        if st == "<!-- preamble -->":
            flush()
            in_pre = True
            cur = start("preamble", label="Préambule")
            continue
        if st == "<!-- /preamble -->":
            flush()
            in_pre = False
            continue
        if in_pre:
            cur["lines"].append(line)
            continue

        c = classify(line)
        if c is None:
            if cur is None:
                if not st:
                    continue
                cur = start("other", label="(hors article)")
            cur["lines"].append(line)
            continue
        kind, data = c
        flush()
        if kind == "article":
            num, heading = data
            cur = start("article", article=num, label=f"Article {num}")
            cur["lines"].append(heading)
        elif kind == "annex":
            cur = start("annex", label=data)
            cur["lines"].append(data)
        else:
            lvl = LEVEL[kind]
            path[lvl] = data
            for j in range(lvl + 1, 3):
                path[j] = None
            struct_chars += len(re.sub(r"\s", "", data))
    flush()
    return blocks, struct_chars, has_pages


# ---------------------------------------------------------------- post-processing
def is_child(parent, child):
    """'9' -> '9.1', '37' -> '37-2', '7' -> '7a'"""
    return bool(re.match(rf"^{re.escape(parent)}(?:[.\-]\d+|[a-z])$", child))


def postprocess(blocks):
    """1) parent article title goes into its children's heading path;
       2) a parent with no text of its own is dropped;
       3) title-only preamble/annex/other blocks (< 20 tokens, one line) are dropped.
       Returns (kept_blocks, dropped) where dropped is a list of (what, first 60 chars)."""
    arts = [b for b in blocks if b["type"] == "article"]
    stubs = set()
    for b in arts:
        kids = [k for k in arts if is_child(b["article"], k["article"])]
        if not kids:
            continue
        parent_line = b["lines"][0].strip()
        for k in kids:
            k["path"] = k["path"] + [parent_line]
        if not "".join(b["lines"][1:]).strip():
            stubs.add(id(b))

    kept, dropped = [], []
    for b in blocks:
        body = "\n".join(b["lines"]).strip()
        title_only = (b["type"] != "article" and "\n" not in body
                      and count_tokens(body) < 20)
        if id(b) in stubs or title_only:
            what = b["label"] if b["type"] == "article" else b["type"]
            dropped.append((what, body[:60]))
        else:
            kept.append(b)
    return kept, dropped


# ---------------------------------------------------------------- splitting
def explode(par):
    """Break a paragraph longer than MAX_TOK into lines, then sentences."""
    if count_tokens(par) <= MAX_TOK:
        return [par]
    out = []
    for ln in par.split("\n"):
        if count_tokens(ln) <= MAX_TOK:
            out.append(ln)
        else:
            out.extend(s for s in re.split(r"(?<=[.;:])\s+", ln) if s.strip())
    return out


def pack(text):
    paras = []
    for p in re.split(r"\n\s*\n", text.strip()):
        if p.strip():
            paras.extend(explode(p.strip()))
    parts, cur, cur_tok = [], [], 0
    for p in paras:
        t = count_tokens(p)
        if cur and cur_tok + t > MAX_TOK:
            parts.append(cur)
            tail = cur[-1]
            cur = [tail] if count_tokens(tail) <= OVERLAP_TOK else []
            cur_tok = sum(count_tokens(x) for x in cur)
        cur.append(p)
        cur_tok += t
    if cur:
        parts.append(cur)
    return ["\n\n".join(p) for p in parts]


def find_xrefs(text):
    refs = []
    for m in XREF_RE.finditer(text):
        refs += [norm_num(n) for n in re.findall(NUM, m.group(1))]
    return sorted(set(refs))


def base_int(num):
    m = re.match(r"\d+", num)
    return int(m.group()) if m else None


# ---------------------------------------------------------------- main
def load_docs():
    docs = {}
    if DOCS_CSV.exists():
        with open(DOCS_CSV, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, skipinitialspace=True):
                r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
                docs[r["doc_id"].zfill(2)] = r
    return docs


def main():
    docs = load_docs()
    all_chunks, stats = [], {}
    used_ids = set()

    for md in sorted(CLEAN.glob("*.md")):
        if md.stem.upper().startswith("CLEANING"):
            continue
        doc_id = md.stem.zfill(2)
        info = docs.get(doc_id, {})
        title = info.get("title", doc_id)
        text = md.read_text(encoding="utf-8")
        total_chars = len(re.sub(r"\s", "", PAGE_RE.sub("", text)))
        all_blocks, struct_chars, has_pages = parse_doc(text)

        n_art = sum(b["type"] == "article" for b in all_blocks)
        art_nums = [b["article"] for b in all_blocks if b["type"] == "article"]
        blocks, dropped = postprocess(all_blocks)
        counters = {"annex": 0, "other": 0}
        doc_chunks, outside_chars = [], 0

        for b in blocks:
            body = "\n".join(b["lines"]).strip()
            nonws = len(re.sub(r"\s", "", body))
            if b["type"] != "article":
                outside_chars += nonws
            if b["type"] == "article":
                slug = "a" + b["article"]
            elif b["type"] == "preamble":
                slug = "preamble"
            else:
                counters[b["type"]] += 1
                slug = f"{b['type']}{counters[b['type']]}"
            parts = pack(body)
            for i, part in enumerate(parts, 1):
                cid = f"{doc_id}_{slug}" + (f"_p{i}" if len(parts) > 1 else "")
                while cid in used_ids:      # repeated heading in same doc
                    cid += "_dup"
                used_ids.add(cid)
                path_str = " > ".join(b["path"] + [b["label"]]) if b["label"] else " > ".join(b["path"])
                doc_chunks.append({
                    "chunk_id": cid, "doc_id": doc_id,
                    "component": info.get("component", ""),
                    "version_date": info.get("version_date", ""),
                    "language": info.get("language", "fr"),
                    "type": b["type"], "heading_path": path_str,
                    "article": b["article"], "page": b["page"], "part": i,
                    "text": part,
                    "text_for_embedding": f"{title} | {path_str}\n{part}",
                    "cross_refs": find_xrefs(part),
                    "n_tokens": count_tokens(part),
                })

        known = {b["article"] for b in all_blocks if b["article"]}
        unresolved = sorted({r for c in doc_chunks for r in c["cross_refs"]
                             if r not in known and r != c["article"]})
        bases = sorted({base_int(n) for n in art_nums if base_int(n) is not None})
        gaps = [n for n in range(bases[0], bases[-1] + 1) if n not in bases] if bases else []
        dups = sorted({n for n in art_nums if art_nums.count(n) > 1})

        stats[doc_id] = {
            "title": title, "chunks": len(doc_chunks), "n_art": n_art,
            "types": {t: sum(c["type"] == t for c in doc_chunks)
                      for t in ("article", "preamble", "annex", "other")},
            "outside_pct": round(100 * outside_chars / max(total_chars, 1), 1),
            "struct_pct": round(100 * struct_chars / max(total_chars, 1), 1),
            "gaps": gaps, "dups": dups, "unresolved": unresolved,
            "has_pages": has_pages, "dropped": dropped,
        }
        all_chunks += doc_chunks

    with open(OUT, "w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    write_report(all_chunks, stats)
    print(f"{len(all_chunks)} chunks from {len(stats)} documents -> {OUT}")
    print(f"report -> {REPORT}  (tokenizer: {TOKENIZER})")


def write_report(chunks, stats):
    L = [f"# Chunk report", "", f"Tokenizer: {TOKENIZER}. Target {MIN_TOK}-{MAX_TOK} tokens.",
         f"Total chunks: {len(chunks)}", "",
         "## Per document", "",
         "| id | chunks | article headings | article/preamble/annex/other chunks | text outside articles % | page markers |",
         "|---|---:|---:|---|---:|---|"]
    for d, s in stats.items():
        t = s["types"]
        L.append(f"| {d} | {s['chunks']} | {s['n_art']} | "
                 f"{t['article']}/{t['preamble']}/{t['annex']}/{t['other']} | "
                 f"{s['outside_pct']} | {'yes' if s['has_pages'] else 'NO'} |")
    L += ["", "Reading this: the chunker keeps every line (nothing is dropped), so the thing "
          "to watch is 'text outside articles %'. A high value, or many 'other' chunks, "
          "means article headings were missed. Compare 'article headings' with the cleaning report.", ""]
    L.append("## Numbering checks")
    for d, s in stats.items():
        L.append(f"- {d}: gaps {s['gaps'] or 'none'}; duplicates {s['dups'] or 'none'}; "
                 f"cross-refs not found in the same doc {s['unresolved'] or 'none'} (may point to other texts)")
    L += ["", "## Dropped blocks (empty parent headings and title-only blocks)",
          "Parent titles were moved into their children's heading_path; nothing else was lost."]
    for d, s in stats.items():
        for what, snippet in s["dropped"]:
            L.append(f"- {d}: {what} | {snippet}")
    srt = sorted(chunks, key=lambda c: c["n_tokens"])
    L += ["", "## 5 shortest chunks"] + [f"- {c['chunk_id']}: {c['n_tokens']} tokens" for c in srt[:5]]
    L += ["", "## 5 longest chunks"] + [f"- {c['chunk_id']}: {c['n_tokens']} tokens" for c in srt[-5:][::-1]]
    short = sum(c["n_tokens"] < MIN_TOK for c in chunks)
    long_ = sum(c["n_tokens"] > MAX_TOK + OVERLAP_TOK for c in chunks)
    no_ctx = sum(c["heading_path"].count(">") == 0 for c in chunks)
    L += ["", "## Flags",
          f"- chunks under {MIN_TOK} tokens: {short}",
          f"- chunks clearly over {MAX_TOK} tokens: {long_}",
          f"- chunks whose heading_path has no Titre/Chapitre/Section above the article: {no_ctx} "
          "(normal for documents that have no titles)"]
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()