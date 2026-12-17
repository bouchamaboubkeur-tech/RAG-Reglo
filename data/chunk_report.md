# Chunk report

Tokenizer: bge-m3. Target 60-500 tokens.
Total chunks: 422

## Per document

| id | chunks | article headings | article/preamble/annex/other chunks | text outside articles % | page markers |
|---|---:|---:|---|---:|---|
| 01 | 32 | 25 | 31/1/0/0 | 1.9 | yes |
| 02 | 25 | 20 | 24/1/0/0 | 1.0 | yes |
| 03 | 19 | 18 | 18/1/0/0 | 2.5 | yes |
| 04 | 64 | 53 | 62/2/0/0 | 2.9 | yes |
| 05 | 27 | 24 | 26/1/0/0 | 2.5 | yes |
| 06 | 13 | 10 | 11/0/0/2 | 5.5 | yes |
| 07 | 34 | 31 | 33/1/0/0 | 1.2 | yes |
| 08 | 38 | 28 | 30/1/7/0 | 30.6 | yes |
| 09 | 39 | 29 | 34/1/3/1 | 13.8 | yes |
| 10 | 15 | 0 | 0/0/0/15 | 99.5 | yes |
| 11 | 33 | 12 | 16/0/6/11 | 59.2 | yes |
| 12 | 11 | 0 | 0/1/0/10 | 97.1 | yes |
| 13 | 16 | 0 | 0/0/0/16 | 99.4 | yes |
| 14 | 14 | 0 | 0/0/2/12 | 97.9 | yes |
| 15 | 11 | 0 | 0/1/0/10 | 97.1 | yes |
| 16 | 16 | 0 | 0/0/0/16 | 99.4 | yes |
| 17 | 15 | 0 | 0/0/0/15 | 99.5 | yes |

Reading this: the chunker keeps every line (nothing is dropped), so the thing to watch is 'text outside articles %'. A high value, or many 'other' chunks, means article headings were missed. Compare 'article headings' with the cleaning report.

## Numbering checks
- 01: gaps none; duplicates none; cross-refs not found in the same doc ['27', '30', '46', '48'] (may point to other texts)
- 02: gaps none; duplicates none; cross-refs not found in the same doc ['21', '22', '23', '27'] (may point to other texts)
- 03: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 04: gaps none; duplicates none; cross-refs not found in the same doc ['1-2', '225-16', '45-5'] (may point to other texts)
- 05: gaps none; duplicates none; cross-refs not found in the same doc ['16', '17', '35'] (may point to other texts)
- 06: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 07: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 08: gaps none; duplicates none; cross-refs not found in the same doc ['17', '36'] (may point to other texts)
- 09: gaps none; duplicates none; cross-refs not found in the same doc ['17', '36'] (may point to other texts)
- 10: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 11: gaps none; duplicates none; cross-refs not found in the same doc ['1.1', '2.3'] (may point to other texts)
- 12: gaps none; duplicates none; cross-refs not found in the same doc ['441-1'] (may point to other texts)
- 13: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 14: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 15: gaps none; duplicates none; cross-refs not found in the same doc ['441-1'] (may point to other texts)
- 16: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)
- 17: gaps none; duplicates none; cross-refs not found in the same doc none (may point to other texts)

## Dropped blocks (empty parent headings and title-only blocks)
Parent titles were moved into their children's heading_path; nothing else was lost.
- 04: Article 37 | Article 37 : Collèges premier cycle et master
- 04: other | Charte des signatures des publications ;
- 05: Article 9 | Article 9. Fonctionnement du conseil
- 06: preamble | # Statuts de l'école polytechnique de l'Université Paris-Sud
- 08: Article 4 | Article 4. Collège électoral et modalités d'élection des mem
- 08: Article 7 | Article 7. Fonctionnement du conseil
- 08: annex | Annexe 1 : présentation synthétique de Biosphera
- 09: Article 4 | Article 4. Collège électoral et modalités d'élection des mem
- 09: Article 7 | Article 7. Fonctionnement du conseil
- 11: other | ## 1.1. ORGANISATION DES EVALUATIONS ET SESSIONS D'EXAMENS

## 5 shortest chunks
- 08_a7d: 19 tokens
- 09_a7d: 19 tokens
- 09_a7a: 20 tokens
- 08_a7a: 22 tokens
- 05_a9.4: 23 tokens

## 5 longest chunks
- 08_annex1_p4: 522 tokens
- 11_annex1_p3: 500 tokens
- 01_a2_p1: 500 tokens
- 17_other1_p12: 499 tokens
- 10_other1_p12: 499 tokens

## Flags
- chunks under 60 tokens: 41
- chunks clearly over 500 tokens: 0
- chunks whose heading_path has no Titre/Chapitre/Section above the article: 90 (normal for documents that have no titles)
