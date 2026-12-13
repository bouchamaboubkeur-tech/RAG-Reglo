# Baseline results (dense only, bge-m3)

Chunks: 291. Scored questions: 90. Unanswerable: 10. Skipped (no gold chunk): 0.

Hit@k = share of questions with at least one gold chunk in the top k. MRR = average of 1/rank of the first gold chunk.

### Overall

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| all | 90 | 0.83 | 0.96 | 0.98 | 0.99 | 0.896 |

### By category

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| multi | 14 | 0.86 | 0.93 | 0.93 | 0.93 | 0.884 |
| single | 76 | 0.83 | 0.96 | 0.99 | 1.00 | 0.898 |

### By language

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| en | 21 | 0.76 | 0.90 | 1.00 | 1.00 | 0.847 |
| fr | 69 | 0.86 | 0.97 | 0.97 | 0.99 | 0.911 |

### Misses (gold chunk not in top 5): 2

- **q49** (multi, fr) rank 25: Quelles règles garantissent l'équité entre les candidats lors de la séance d'élection du p
  - gold: 04_a23_p1, 04_a23_p2, 04_a23_p3
  - top 3: 04_a21 (0.74), 04_a20 (0.69), 04_a1 (0.67)
- **q50** (single, fr) rank 7: Quel est le rôle et la composition du Comité d'audit de l'Université Paris-Saclay ?
  - gold: 04_a28
  - top 3: 04_a20 (0.66), 05_a12_p2 (0.65), 04_preamble_p1 (0.64)

### Top-1 similarity (for a later 'I don't know' threshold)

- answerable questions: min 0.55, median 0.70, max 0.82
- unanswerable: q12 0.64, q13 0.61, q14 0.63, q94 0.61, q95 0.70, q96 0.63, q97 0.65, q98 0.60, q99 0.62, q100 0.63

