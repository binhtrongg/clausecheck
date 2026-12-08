# Full recall và core recall trên tập dev

Tính lại từ `dev-retrieval-20261208T201953Z.json`. Full recall (mọi điều nhãn) là số chính; core recall
(chỉ điều vai `core` trong `eval/golden/article_roles_dev.jsonl`) là số bổ sung.

| Nhóm | Câu tính điểm | full@5 / core@5 | full@10 / core@10 | full@20 / core@20 | full@50 / core@50 |
|---|---|---|---|---|---|
| A | 9 | 0.398 / 0.519 | 0.435 / 0.556 | 0.639 / 0.704 | 0.861 / 0.944 |
| B | 6 | 0.806 / 0.806 | 0.861 / 0.861 | 0.861 / 0.861 | 1.000 / 1.000 |
| C | 3 | 0.389 / 0.389 | 0.500 / 0.500 | 0.500 / 0.500 | 0.667 / 0.667 |
| D | 2 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| E | 2 | 0.750 / 0.750 | 0.750 / 0.750 | 1.000 / 1.000 | 1.000 / 1.000 |
| all | 22 | 0.595 / 0.644 | 0.640 / 0.689 | 0.746 / 0.773 | 0.898 / 0.932 |

- Vai đã duyệt (`reviewed=true`), 5 câu: q028, q034, q036, q056, q061.
- Chưa duyệt, mọi điều nhãn mặc định `core`, 17 câu: q021, q027, q031, q042, q060, q121, q201, q202, q203, q205, q207, q210, q213, q215, q305, q306, q307.
