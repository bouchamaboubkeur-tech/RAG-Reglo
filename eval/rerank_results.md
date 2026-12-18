# Reranker retrieval comparison (dense vs dense+rerank)

Chunks: 422. Scored answerable questions: 94. Unanswerable: 18. Dense pool for reranking: top 30.

Dense rank is the full dense ranking. Rerank rank is the final rank after reranking the dense pool.

### Overall

| group | n | dense Hit@1 | dense Hit@3 | dense Hit@5 | dense Hit@10 | dense MRR | rerank Hit@1 | rerank Hit@3 | rerank Hit@5 | rerank Hit@10 | rerank MRR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 94 | 0.85 | 0.98 | 0.99 | 1.00 | 0.913 | 0.94 | 0.98 | 0.99 | 0.99 | 0.960 |

### By category

| group | n | dense Hit@1 | dense Hit@3 | dense Hit@5 | dense Hit@10 | dense MRR | rerank Hit@1 | rerank Hit@3 | rerank Hit@5 | rerank Hit@10 | rerank MRR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| multi | 16 | 0.75 | 0.94 | 1.00 | 1.00 | 0.846 | 0.88 | 0.88 | 0.94 | 0.94 | 0.892 |
| single | 78 | 0.87 | 0.99 | 0.99 | 1.00 | 0.926 | 0.95 | 1.00 | 1.00 | 1.00 | 0.974 |

### By language

| group | n | dense Hit@1 | dense Hit@3 | dense Hit@5 | dense Hit@10 | dense MRR | rerank Hit@1 | rerank Hit@3 | rerank Hit@5 | rerank Hit@10 | rerank MRR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| en | 21 | 0.81 | 0.95 | 0.95 | 1.00 | 0.878 | 0.90 | 1.00 | 1.00 | 1.00 | 0.952 |
| fr | 73 | 0.86 | 0.99 | 1.00 | 1.00 | 0.923 | 0.95 | 0.97 | 0.99 | 0.99 | 0.963 |

### Pool ceiling (Hit@30 of dense pool)

| group | n | gold in dense top 30 |
|---|---:|---:|
| all | 94 | 1.00 |
| multi | 16 | 1.00 |
| single | 78 | 1.00 |
| en | 21 | 1.00 |
| fr | 73 | 1.00 |

## Rank changes around top 5

- fixed (gold moved into top 5): 1/94
- broken (gold moved out of top 5): 1/94
- unchanged misses (gold not in top 5 before or after): 0/94

### Fixed: 1
- **q52** (single, en) dense 10 -> rerank 1: What are the five grounds under which a ballot paper is declared invalid during the electi

### Broken: 1
- **q140** (multi, fr) dense 5 -> rerank 14: Comparez les délais de justification d'absence et le statut du congé/repos menstruel dans 

### Unchanged misses: 0

## Top-1 reranker score distribution

- answerable questions: min 0.53, median 0.73, max 0.73
- unanswerable: q12 0.71, q13 0.60, q14 0.58, q94 0.58, q95 0.71, q96 0.57, q97 0.57, q98 0.70, q99 0.58, q100 0.63, q143 0.56, q144 0.69, q145 0.72, q146 0.60, q147 0.54, q148 0.53, q149 0.51, q150 0.63

