# Đo truy hồi các cờ hybrid, rerank, explicit lookup (tập dev)

Chỉ đo truy hồi: không sinh câu trả lời, không chạy judge, không đọc tập test.

Commit `5d852b2`, 2026-12-11 12:25 UTC. Embedder `@cf/baai/bge-m3`, reranker `@cf/baai/bge-reranker-base`. 22/28 câu có điều nhãn. Rerank 20 điều (timeout 5 s); mỗi nhánh hybrid 50 điều, RRF k=60. Câu hỏi nêu số điều: 0 (không có).

## Cả tập

| cấu hình | recall@1 | recall@3 | recall@5 | recall@10 | core@5 | MRR@10 |
| --- | --- | --- | --- | --- | --- | --- |
| dense | 0.398 | 0.542 | 0.595 | 0.640 | 0.644 | 0.763 |
| dense+explicit | 0.398 | 0.542 | 0.595 | 0.640 | 0.644 | 0.763 |
| hybrid | 0.348 | 0.572 | 0.617 | 0.678 | 0.652 | 0.720 |
| hybrid+explicit | 0.348 | 0.572 | 0.617 | 0.678 | 0.652 | 0.720 |
| hybrid+rerank | 0.379 | 0.572 | 0.636 | 0.697 | 0.689 | 0.750 |
| hybrid+rerank+explicit | 0.379 | 0.572 | 0.636 | 0.697 | 0.689 | 0.750 |
| dense+rerank | 0.356 | 0.527 | 0.636 | 0.697 | 0.689 | 0.724 |
| hybrid(syllable) | 0.265 | 0.489 | 0.617 | 0.640 | 0.652 | 0.604 |
| hybrid(folded) | 0.364 | 0.572 | 0.625 | 0.686 | 0.659 | 0.761 |
| hybrid(folded)+rerank | 0.379 | 0.572 | 0.644 | 0.705 | 0.697 | 0.759 |

## Recall@5 theo nhóm

| cấu hình | A (n=9) | B (n=6) | C (n=3) | D (n=2) | E (n=2) | all (n=22) |
| --- | --- | --- | --- | --- | --- | --- |
| dense | 0.398 | 0.806 | 0.389 | 1.000 | 0.750 | 0.595 |
| dense+explicit | 0.398 | 0.806 | 0.389 | 1.000 | 0.750 | 0.595 |
| hybrid | 0.417 | 0.861 | 0.389 | 1.000 | 0.750 | 0.617 |
| hybrid+explicit | 0.417 | 0.861 | 0.389 | 1.000 | 0.750 | 0.617 |
| hybrid+rerank | 0.407 | 0.861 | 0.389 | 1.000 | 1.000 | 0.636 |
| hybrid+rerank+explicit | 0.407 | 0.861 | 0.389 | 1.000 | 1.000 | 0.636 |
| dense+rerank | 0.407 | 0.861 | 0.389 | 1.000 | 1.000 | 0.636 |
| hybrid(syllable) | 0.417 | 0.861 | 0.389 | 1.000 | 0.750 | 0.617 |
| hybrid(folded) | 0.417 | 0.861 | 0.444 | 1.000 | 0.750 | 0.625 |
| hybrid(folded)+rerank | 0.407 | 0.861 | 0.444 | 1.000 | 1.000 | 0.644 |

## Recall@10 theo nhóm

| cấu hình | A (n=9) | B (n=6) | C (n=3) | D (n=2) | E (n=2) | all (n=22) |
| --- | --- | --- | --- | --- | --- | --- |
| dense | 0.435 | 0.861 | 0.500 | 1.000 | 0.750 | 0.640 |
| dense+explicit | 0.435 | 0.861 | 0.500 | 1.000 | 0.750 | 0.640 |
| hybrid | 0.528 | 0.861 | 0.500 | 1.000 | 0.750 | 0.678 |
| hybrid+explicit | 0.528 | 0.861 | 0.500 | 1.000 | 0.750 | 0.678 |
| hybrid+rerank | 0.481 | 0.944 | 0.444 | 1.000 | 1.000 | 0.697 |
| hybrid+rerank+explicit | 0.481 | 0.944 | 0.444 | 1.000 | 1.000 | 0.697 |
| dense+rerank | 0.537 | 0.861 | 0.444 | 1.000 | 1.000 | 0.697 |
| hybrid(syllable) | 0.454 | 0.861 | 0.444 | 1.000 | 0.750 | 0.640 |
| hybrid(folded) | 0.528 | 0.861 | 0.556 | 1.000 | 0.750 | 0.686 |
| hybrid(folded)+rerank | 0.481 | 0.944 | 0.500 | 1.000 | 1.000 | 0.705 |

## Câu tốt lên / tệ đi so với dense

| cấu hình | chỉ số | tốt lên | tệ đi |
| --- | --- | --- | --- |
| dense+explicit | recall@1 | 0:  | 0:  |
| dense+explicit | recall@3 | 0:  | 0:  |
| dense+explicit | recall@5 | 0:  | 0:  |
| dense+explicit | recall@10 | 0:  | 0:  |
| dense+explicit | thứ hạng đầu (MRR) | 0:  | 0:  |
| hybrid | recall@1 | 1: q028 | 3: q021, q027, q215 |
| hybrid | recall@3 | 2: q042, q306 | 1: q021 |
| hybrid | recall@5 | 3: q027, q061, q202 | 1: q021 |
| hybrid | recall@10 | 3: q027, q060, q061 | 1: q021 |
| hybrid | thứ hạng đầu (MRR) | 4: q028, q042, q060, q306 | 3: q021, q027, q215 |
| hybrid+explicit | recall@1 | 1: q028 | 3: q021, q027, q215 |
| hybrid+explicit | recall@3 | 2: q042, q306 | 1: q021 |
| hybrid+explicit | recall@5 | 3: q027, q061, q202 | 1: q021 |
| hybrid+explicit | recall@10 | 3: q027, q060, q061 | 1: q021 |
| hybrid+explicit | thứ hạng đầu (MRR) | 4: q028, q042, q060, q306 | 3: q021, q027, q215 |
| hybrid+rerank | recall@1 | 3: q028, q042, q060 | 3: q021, q201, q207 |
| hybrid+rerank | recall@3 | 4: q042, q060, q121, q202 | 2: q021, q207 |
| hybrid+rerank | recall@5 | 4: q028, q060, q121, q202 | 1: q021 |
| hybrid+rerank | recall@10 | 4: q028, q060, q121, q201 | 2: q021, q306 |
| hybrid+rerank | thứ hạng đầu (MRR) | 3: q028, q042, q060 | 3: q021, q201, q207 |
| hybrid+rerank+explicit | recall@1 | 3: q028, q042, q060 | 3: q021, q201, q207 |
| hybrid+rerank+explicit | recall@3 | 4: q042, q060, q121, q202 | 2: q021, q207 |
| hybrid+rerank+explicit | recall@5 | 4: q028, q060, q121, q202 | 1: q021 |
| hybrid+rerank+explicit | recall@10 | 4: q028, q060, q121, q201 | 2: q021, q306 |
| hybrid+rerank+explicit | thứ hạng đầu (MRR) | 3: q028, q042, q060 | 3: q021, q201, q207 |
| dense+rerank | recall@1 | 3: q028, q042, q060 | 4: q021, q201, q207, q305 |
| dense+rerank | recall@3 | 3: q042, q060, q202 | 3: q021, q207, q305 |
| dense+rerank | recall@5 | 4: q028, q060, q121, q202 | 1: q021 |
| dense+rerank | recall@10 | 3: q028, q060, q121 | 1: q306 |
| dense+rerank | thứ hạng đầu (MRR) | 3: q028, q042, q060 | 5: q021, q121, q201, q207, q305 |
| hybrid(syllable) | recall@1 | 1: q028 | 6: q021, q027, q031, q202, q207, q215 |
| hybrid(syllable) | recall@3 | 2: q042, q306 | 4: q021, q060, q205, q207 |
| hybrid(syllable) | recall@5 | 3: q027, q061, q202 | 1: q021 |
| hybrid(syllable) | recall@10 | 2: q027, q061 | 2: q021, q306 |
| hybrid(syllable) | thứ hạng đầu (MRR) | 3: q028, q042, q306 | 8: q021, q027, q031, q060, q121, q202, q207, q215 |
| hybrid(folded) | recall@1 | 1: q028 | 2: q021, q215 |
| hybrid(folded) | recall@3 | 2: q042, q306 | 1: q021 |
| hybrid(folded) | recall@5 | 4: q027, q061, q202, q307 | 1: q021 |
| hybrid(folded) | recall@10 | 4: q027, q060, q061, q307 | 1: q021 |
| hybrid(folded) | thứ hạng đầu (MRR) | 5: q028, q042, q060, q306, q307 | 2: q021, q215 |
| hybrid(folded)+rerank | recall@1 | 3: q028, q042, q060 | 3: q021, q201, q207 |
| hybrid(folded)+rerank | recall@3 | 4: q042, q060, q121, q202 | 2: q021, q207 |
| hybrid(folded)+rerank | recall@5 | 5: q028, q060, q121, q202, q307 | 1: q021 |
| hybrid(folded)+rerank | recall@10 | 5: q028, q060, q121, q201, q307 | 2: q021, q306 |
| hybrid(folded)+rerank | thứ hạng đầu (MRR) | 4: q028, q042, q060, q307 | 3: q021, q201, q207 |

## Độ trễ (ms, p50 / p95), lời gọi và chi phí

Embed một câu hỏi: p50 336, p95 582 ms (28 lời gọi, dùng chung cho mọi cấu hình); đánh chỉ mục 0 lời gọi. `vector` là kho trong bộ nhớ, không phải Qdrant. `total` = embed + retrieval.

| cấu hình | vector | bm25 | rerank | retrieval | total | lời gọi rerank | lần fallback | USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dense | 20.4 / 25.6 | - | - | 20.4 / 25.7 | 356.5 / 625.0 | 0 | 0 | 0.000000 |
| dense+explicit | 20.2 / 20.4 | - | - | 20.3 / 20.4 | 356.0 / 602.9 | 0 | 0 | 0.000000 |
| hybrid | 20.0 / 20.4 | 2.5 / 3.1 | - | 22.9 / 23.4 | 359.1 / 605.3 | 0 | 0 | 0.000000 |
| hybrid+explicit | 20.0 / 20.5 | 2.5 / 3.1 | - | 23.0 / 23.5 | 359.1 / 605.4 | 0 | 0 | 0.000000 |
| hybrid+rerank | 40.7 / 43.4 | 3.4 / 4.5 | 656.5 / 1663.2 | 705.0 / 1710.8 | 1091.1 / 2006.7 | 32 | 0 | 0.001768 |
| hybrid+rerank+explicit | 39.8 / 41.6 | 3.7 / 4.6 | 647.5 / 1297.9 | 688.5 / 1340.9 | 1053.3 / 1663.9 | 32 | 0 | 0.001768 |
| dense+rerank | 38.6 / 40.6 | - | 595.6 / 1433.9 | 635.9 / 1462.8 | 1006.3 / 1815.5 | 29 | 0 | 0.001513 |
| hybrid(syllable) | 20.3 / 23.4 | 1.4 / 1.7 | - | 22.0 / 25.3 | 357.9 / 613.1 | 0 | 0 | 0.000000 |
| hybrid(folded) | 20.3 / 20.5 | 4.8 / 6.1 | - | 25.6 / 26.8 | 362.1 / 608.0 | 0 | 0 | 0.000000 |
| hybrid(folded)+rerank | 37.8 / 43.4 | 6.8 / 8.5 | 623.7 / 1174.1 | 671.1 / 1221.3 | 1043.0 / 1541.0 | 30 | 0 | 0.001726 |

Tổng lần chạy: 0.006793 USD (giá niêm yết), 639.8 neurons; cộng dồn của việc đo này: 0.006793 USD.
