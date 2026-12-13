# Cleaning Report (`data/extracted/` -> `data/clean/`)

## 1. Per-Document Summary

| id | pages | chars before | chars after | #article headings | base article numbers (gaps / dups) |
| --- | ---: | ---: | ---: | ---: | --- |
| 01 | 13 | 34773 | 34597 | 25 | 1..25 (none / none) |
| 02 | 10 | 31929 | 31736 | 20 | 1..20 (none / none) |
| 03 | 6 | 15603 | 15477 | 18 | 1..18 (none / none) |
| 04 | 34 | 87296 | 78884 | 53 | 1..46 incl. 2-1..3, 10-1..2, 37-1..2 (none / none) |
| 05 | 9 | 24759 | 24053 | 24 | 1..13 incl. 9.1..9.11 (none / none) |
| 06 | 3 | 8922 | 8468 | 10 | 1..10 (none / none) |
| 07 | 12 | 26662 | 25908 | 31 | 1..31, `Article premier` = 1 (none / none) |
| 08 | 14 | 34815 | 34444 | 28 | 1..14 incl. 4.1..4.2, 7a..7l (none / none) |
| 09 | 12 | 34588 | 34117 | 28 | 1..14 incl. 4.1..4.2, 7a..7l (none / none) |

## 2. Rules Applied & Removal/Edit Counts

- **General (all):** `<mark>`/`</mark>` stripped, `<br>`->space, nbsp/curly apostrophes normalized, cross-line hyphens joined, PUA bullets (`\uf0b7`/`\uf0d8`) normalized, 3+ blank lines collapsed, edge-only page numbers removed, preamble delimited (`<!-- preamble -->`).
- **01:** page_number_removed=13, dash_rule=1, apostrophes=318, pua_bullets=7, blank_runs=20, article_headings_normalized=22 (+3 split/unhashed = 25 `Article N` headings).
- **02:** page_number_removed=10, apostrophes=204.
- **03:** page_number_removed=6, dash_rule=1, apostrophes=95, headings_normalized=1 (`TITRE I`).
- **04:** page_number_removed=31, toc_lines_removed=88 (p2-4), br=2, apostrophes=572, split_heading_merged=1 (`Article 32`), headings_normalized=16, tables_linearized=1 (p26 Secteurs).
- **05:** page_number_removed=9, header_ri_eupcps=8, footer_date=8, footer_date_p1=1, mark_tags=22, apostrophes=194, pua_bullets=2, tables_linearized=1 (p3 Secteurs).
- **06:** header_statuts_epsud=2, footer_adopte_epsud=3, page_number_removed=3, apostrophes=92, split_heading_merged=1 (title).
- **07:** header_statuts_ca=12 (6 standalone + 6 inline prefix), page_number_removed=12, mark_tags=24, apostrophes=217, headings_normalized=8.
- **08:** page_number_removed=14, mark_tags=4, br=46, apostrophes=152, headings_normalized=1 (`Article 7a.`).
- **09:** page_number_removed=12, mark_tags=8, br=58, apostrophes=196, pua_bullets=2, headings_normalized=1.

## 3. Version Date Candidates Found (Verbatim)

- **01** [p1]: `Adopté par le conseil d’administration, le 8 janvier 2021`
- **02** [p1]: `_Adopté par la Commission de la Formation et de la Vie Universitaire du …._`
- **03** [p1]: `Adopté par la commission recherche (CR) du conseil académique (CAC) en sa séance du 6 avril 2020.`
- **04** [p1]: `**_Adopté par délibération du conseil d’administration le 13 octobre 2020_**`
- **05** [p1]: `- Vu la délibération au CA du 18 mai 2020, portant approbation du règlement intérieur de l’école` ; [p1] `21/04/2020` ; [p2-9] `Date : 21/04/2020`
- **06** [p1-3]: `Texte adopté au Conseil de l’EPSUD du 19 mars 2013 et au CA de l'unversité du 2 avril 2013`
- **07** [p1-12]: `Statuts votés en CA du 14/03/2023` ; [p12] `Les présents statuts ont été adoptés par le conseil de faculté, à la date du 16 décembre 2022, à la majorité des deux tiers des membres en exercice.`
- **08**, **09**: none in document text (`not_mentioned` in `documents.csv`).

## 4. Uncertain, Suspicious, or Edge Cases

- **Ambiguous/unusual headings:** `02` has `19.3` without `19.1`/`19.2`; `03` has `16.1` inline and `# 16.2` heading; `05` repeats `TITRE 4` twice (p7, p8) and has `DISPOSITIONS TRANSITOIRES 2020` after Art. 13; `09` has `# **4.3 Dispositions relatives aux listes de candidats**` without `"Article"`.
- **Tiny/empty pages:** `04` p1 (106 chars, cover) and p34 (61 chars, `# TITRE IV : ANNEXE\nCharte des signatures des publications ;` - text of charter absent); `07` p12 (174 chars, adoption + `Le doyen`); `08` p9 (183 chars, Annexes index) and p12 (0 chars after page number removal).
- **Leftover noise / typos from PDF:** `<u>`/`<sup>` tags kept (`01`, `04`, `05`, `08`, `09`); `03` p5 has double-dash bullets (`- - `); `06` footer typo `unversité`; `09` p11 `ANNXEX 1` typo and `photo-<br>chimie`/`bio-<br>organique` became `photo- chimie`/`bio- organique`; `08` p14 and `09` p12 continuation tables lack repeated column headers.
- **Text outside articles & annexes:** Pre-article preambles marked with `<!-- preamble -->`..`<!-- /preamble -->` in all 9 docs; annexes present in `04` (p34 stub), `08` (p9-14), `09` (p11-12).

## 5. Guessed / Not Visually Verified Against Rendered PDFs

- `01.pdf` `"Article N"` labels are raster images (`145x27` / `164x27`); numbering 1..25 was verified via image count/y-coordinates and cross-references (`article 13`, `16`, `22`, `23`), not OCR.
- `08.pdf` p12 (empty text besides `12`) and `04.pdf` p34 (missing charter text) were not rendered to PNG to check for vector/image-only content.
- `08.pdf` p13-14 and `09.pdf` p11-12 annex table splits were verified in extracted markdown only, not visually against rendered PDF pages.
