# Baseline results (dense only, bge-m3)

Chunks: 422. Scored questions: 94. Unanswerable: 18. Skipped (no gold chunk): 38.

Hit@k = share of questions with at least one gold chunk in the top k. MRR = average of 1/rank of the first gold chunk.

### Overall

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| all | 94 | 0.85 | 0.98 | 0.99 | 1.00 | 0.913 |

### By category

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| multi | 16 | 0.75 | 0.94 | 1.00 | 1.00 | 0.846 |
| single | 78 | 0.87 | 0.99 | 0.99 | 1.00 | 0.926 |

### By language

| group | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| en | 21 | 0.81 | 0.95 | 0.95 | 1.00 | 0.878 |
| fr | 73 | 0.86 | 0.99 | 1.00 | 1.00 | 0.923 |

### Misses (gold chunk not in top 5): 1

- **q52** (single, en) rank 10: What are the five grounds under which a ballot paper is declared invalid during the electi
  - gold: 04_a23_p1, 04_a23_p2, 04_a23_p3
  - top 3: 10_other1_p9 (0.55), 17_other1_p9 (0.55), 02_a4 (0.55)

### Top-1 similarity (for a later 'I don't know' threshold)

- answerable questions: min 0.55, median 0.70, max 0.82
- unanswerable: q12 0.66, q13 0.62, q14 0.63, q94 0.61, q95 0.70, q96 0.63, q97 0.65, q98 0.61, q99 0.63, q100 0.64, q143 0.62, q144 0.62, q145 0.60, q146 0.57, q147 0.61, q148 0.55, q149 0.55, q150 0.57

