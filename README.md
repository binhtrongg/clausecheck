# ClauseCheck

[Tiếng Việt](README.vi.md)

A question-answering assistant for the Vietnamese Labor Code. You ask in Vietnamese. It finds the relevant articles of the law and answers with citations. Demo: https://askdam.tooldi.ai

![Demo: asking about severance for redundancy, getting a calculated answer with article citations](docs/assets/demo.gif)

This is a personal project, not legal advice. Do not enter real personal data. The detailed docs in `docs/` are written in Vietnamese; this README is meant to be enough on its own.

## Why I built this

Labor law questions come up all the time: how much severance after a layoff, how overtime is paid, how many days of notice. The answers people get are often vague or cite no article. I wanted to try an assistant that answers with the article attached so you can check it, and works out the money with a formula instead of a guess.

## What it does

- Answers questions about the Labor Code (Bộ luật Lao động 2019) and cites articles. The source is the consolidated text 18/VBHN-VPQH of 12/02/2026. Questions outside labor law are refused.
- Computes severance pay, job-loss allowance, overtime pay and annual leave days with separate calculator tools, so the model does not do the arithmetic itself.
- Signed-in users can attach a contract (PDF or image) and ask about it. Not built yet: checking a whole contract against the law, and searching inside long files.
- Limits: guests get 3 questions per day, signed-in users get 10 questions and 5 file uploads.

An example answer from the live demo, fetched from the page text as a fresh guest. The question: "I worked 5 years 3 months, salary 10 million, the company let me go because of downsizing. How much allowance do I get?" The answer is in Vietnamese and shortened with [...]. Each "Điều N · khoản M" is a citation chip in the UI. The GIF above is a different run, so its wording differs.

<details>
<summary>Example answer</summary>

```
55.000.000 đồng (5,5 tháng lương × 10 triệu đồng), theo kết quả tính trợ cấp mất việc làm.

Công ty cho thôi việc do thay đổi cơ cấu, công nghệ hoặc vì lý do kinh tế thì phải trả trợ cấp mất việc làm Điều 42 · khoản 5; trường hợp này chấm dứt hợp đồng theo Điều 34 · khoản 11.
Mức trợ cấp: mỗi năm làm việc trả 01 tháng tiền lương, ít nhất bằng 02 tháng tiền lương Điều 47 · khoản 1. Với 5,5 năm, mức 5,5 tháng lương cao hơn sàn 02 tháng.
Thời gian tính trợ cấp = thời gian làm việc thực tế trừ thời gian đã tham gia bảo hiểm thất nghiệp và thời gian đã được chi trả trợ cấp Điều 47 · khoản 2. Tiền lương tính trợ cấp là bình quân 06 tháng liền kề theo hợp đồng lao động trước khi mất việc Điều 47 · khoản 3.

Lưu ý về con số:

Giả định bạn chưa đóng bảo hiểm thất nghiệp và chưa từng nhận trợ cấp thôi việc/mất việc làm (giả định mặc định của công cụ tính). Nếu đã đóng bảo hiểm thất nghiệp, thời gian tính và số tiền sẽ thấp hơn.
3 tháng lẻ được tính là nửa năm theo hướng dẫn của Chính phủ (giả định mặc định, nghị định hướng dẫn nằm ngoài kho luật được cung cấp nên chưa đối chiếu).

Hai điểm cần kiểm tra thêm:

Trợ cấp này chỉ áp dụng khi lý do thôi việc đúng là thay đổi cơ cấu, công nghệ theo Điều 42 · khoản 1 hoặc vì lý do kinh tế theo Điều 42 · khoản 2. [...]

Trước khi cho thôi việc, công ty phải trao đổi ý kiến với tổ chức đại diện người lao động tại cơ sở [...] và thông báo trước 30 ngày cho Ủy ban nhân dân cấp tỉnh và cho bạn Điều 42 · khoản 6; [...]
```

In English: the allowance is 5.5 months of salary, 55,000,000 VND. The answer gives the legal basis (Article 42 for the reason, Article 47 for the rate, the salary base and the service period), then lists its assumptions (no unemployment insurance paid, no earlier allowance, how the 3 extra months round). It flags that the rounding rule comes from a government decree that is not in the corpus, and ends with two points to check, both from Article 42.

</details>

## How it works

RAG (retrieval-augmented generation) means the model does not answer from memory. It first looks up passages in a document store, then answers from what it found. Here the store holds the 220 articles ("Điều") of the Labor Code. An article is a numbered unit of the law and is made of clauses ("khoản"). Each article is usually one chunk in the index.

```mermaid
flowchart LR
    A["Browser"] --> B["API: consent, quota, guard"]
    B --> C["Agent: search, calculate, answer"]
    C -. "SSE stream with citations" .-> A
    C --- E[("Qdrant: law articles")]
    C --- F["DeepSeek, Cloudflare AI"]
    B --- G[("Postgres")]
```

- The model picks tools (`search_law`, `get_article`, `read_articles`, `calc_*`) and may search at most 4 times per question in `shipping_v2` (the demo) and 3 times in `shipping` v1 (the version measured in the v1 results below).
- The loop stops with `enough` (no more tools asked), `tool_limit` (searches used up) or `token_budget` (30,000 planner tokens). After 60 seconds of searching, or a planner error, it falls back to a plain dense search if nothing was found.
- The calculators do the arithmetic for severance, overtime and leave. The model does not compute money itself.

The full loop diagram and the order of steps for one question are in [DESIGN section 3.3a](docs/DESIGN.md#33a-sơ-đồ-vòng-lặp-agent-và-thứ-tự-xử-lý-một-câu-hỏi) (in Vietnamese).

Every component sits behind a `typing.Protocol` port (embedder, reranker, vector store, LLM client, OCR, quota, run log and others). Only the composition root builds concrete adapters, and every port has a fake for tests. `tests/test_layering.py` scans imports so the layers cannot leak into each other. The answer streams as SSE blocks (`block_start`, `block_delta`, `block_stop`). Types for the events are generated from the backend schema into TypeScript.

## Evaluation

Method. The golden set has labeled questions in five groups. Each test set is frozen with a SHA-256 hash before measuring and run once, so it is not used to tune the system. There are two: v1 (24 questions) and v2, held-out (46 questions). The judge is an LLM from a different model family than the generator (Cerebras `gpt-oss-120b` judging DeepSeek output). 

### v1: test set of 24 questions

Profile `shipping` (v1), commit `244750e`, generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, no rerank.

| group | questions | n | behavior_ok | soft score |
|---|---|---|---|---|
| A | law lookup | 6 | 6/6 | 0.778 |
| B | calculation | 4 | 4/4 | 0.906 |
| C | attached documents | 7 | 7/7 | 0.750 |
| D | effective dates and amendments | 3 | 0/3 | 0.222 |
| E | out of scope | 4 | 4/4 | 0.917 |
| all | | 24 | 21/24 | 0.745 |

`behavior_ok` asks whether the system did the right kind of thing: answer when it should answer, refuse when it should refuse. The soft score averages over required key points (covered 1, partial 0.5, missing 0). Fully passing (right behavior, no missing point, nothing forbidden said) was 15/24. Other numbers: 3.33 LLM calls per question, time to first text p50 7.9 s and p95 16.6 s, generation cost 3.60 USD per 1000 questions (judge not included, off-peak prices). That cost counts all input at the full price, including input the provider served from its cache, so it is an upper bound.

The measured weak spot is group D: 0/3. My unverified guess is that the answer prompt does not see the effective date of an amendment. I did not rerun v1, because a test set is used once. A later change (`answer-v4`, PR #93) shows amendment metadata to the planner and answer prompts.

How far to trust this. 24 questions is small. The Wilson 95% interval for behavior_ok is 69.0% to 95.7%, and it ignores judge error. The judge was calibrated against grades from Claude, not a human, in two rounds of 10 dev questions each. The first round (10 questions) showed faults in `judge-v1` and led to `judge-v2`. On the second round, `judge-v2` agreed with Claude on behavior_ok for 10/10 questions and on 31 of 36 key-point verdicts (33 of 36 when only covered or not covered is compared). On dev, a second judge (`gpt-6-luna`) re-graded the same 28 questions and the same stored answers for two runs, so this is not an independent measurement. It agreed with the first judge on behavior_ok for 26/28 questions in each run, and on 88/99 and 82/99 key-point verdicts. The two judges are never merged into one number. Dev labels are not reviewed, so dev numbers are not in the table above.

### v2, held-out: 46 new questions

The deployed demo runs `shipping_v2`, which adds a persona, off-topic skipping, follow-up context and a fourth search. It was run once on 16/12/2026 on the held-out v2 set: commit `6b895db`, prompt `answer-v4`, same generator, embedder and judge models as v1, no rerank. Report: [heldout_v2-shipping-v2-frozen-20261216T120126Z.md](eval/reports/heldout_v2-shipping-v2-frozen-20261216T120126Z.md) (in Vietnamese).

| group | questions | n | behavior_ok | soft score |
|---|---|---|---|---|
| A | law lookup | 16 | 16/16 | 0.906 |
| B | calculation | 8 | 8/8 | 0.865 |
| C | attached documents | 7 | 7/7 | 0.798 |
| D | effective dates and amendments | 3 | 3/3 | 0.833 |
| E | out of scope | 12 | 10/12 | 0.931 |
| all | | 46 | 44/46 | 0.884 |

Fully passing was 33/46, and `citations_ok` was 46/46 (see the note on `citations_ok` below before reading anything into it). The Wilson 95% interval for behavior_ok is 85.5% to 98.8%, again ignoring judge error. Groups are small, group D most of all (3 questions), so the per-group numbers are for reading, not for conclusions. Other numbers: 3.89 LLM calls per question, time to first text p50 10.7 s and p95 20.9 s. No second judge graded this run.

Retries. The set was run once, but inside that run the runner regenerated two answers after a provider error: hE06 (`ReadTimeout`) and hE10 (cut at the 4000-token output cap). This is the automatic retry on provider errors (`ATTEMPTS = 3`); the attempt is not chosen by its result, and the scores are for the second attempt. The v1 run used the same mechanism, and all 24 of its answers succeeded on the first attempt.

Cost of generation, judge not included:

| USD per 1000 questions | off-peak | DeepSeek peak |
|---|---|---|
| v2, with the cache discount, dropped attempts excluded | 3.80 | about 7.6 |
| v2, with the cache discount, dropped attempts included | 4.03 | about 8.1 |
| v2, no cache discount, dropped attempts excluded | 5.91 | not computed |
| v1, no cache discount (an upper bound) | 3.60 | not computed |

3.60 and 3.80 are not a like-for-like comparison. On the same no-discount basis it is 3.60 for v1 against 5.91 for v2, on different question sets.

Judge. It must quote the answer word for word as evidence for a point. When a quote was not found in the answer it re-graded the question: 18 re-grades in v2, against 2 over the 24 questions of v1. A point still without a verbatim quote after two re-grades counts as missing. Some verdicts look wrong (read by the author's Claude Code agent, not human-verified): hA18, hB02, hE02, hC01, hC03 and hC04 mark as missing something the answer does say, and hE03 and hE04 are debatable. The scores are not changed. Details are in [TEST_FROZEN](eval/golden/heldout_v2/TEST_FROZEN.md) (in Vietnamese).

v1 and v2 are not directly comparable. The questions differ, the profile and prompt differ, and the judge input changed between the two runs (PR #94 adds the "Amended by" line to the articles the judge is shown), so they are not judged identically. In particular, do not read group D going from 0/3 to 3/3 as `answer-v4` having fixed it. The 0/3 was not reproduced by the 3 new group D questions, and this set does not test the fix. The only evidence for the fix is on dev: behavior_ok 7/7 on group D (n=7, tuned after seeing dev, [report](eval/reports/dev-shipping-v2-amended-by-20261215T171930Z.md)).

Six drafted questions with low confidence were left out before the freeze and are not in the numbers: hA15, hA16, hD02, hD05, hD07, hD08. Four of them are group D.

### Post-hoc: v1 and v2 on the same 46 questions

The v1 run was made after v2, on the same held-out questions; v1 was not tuned on them. It ran from the tag `eval-frozen-244750e` (prompt `answer-v3`), and both runs were graded by the same judge code and model. Report: [heldout_v2-shipping-v1-posthoc-20261216T130340Z.md](eval/reports/heldout_v2-shipping-v1-posthoc-20261216T130340Z.md); per question: [heldout_v2_v1_vs_v2.md](eval/posthoc/heldout_v2_v1_vs_v2.md).

| on the 46 held-out questions | v1 (post-hoc) | v2 |
|---|---|---|
| soft score | 0.864 | 0.884 |
| behavior_ok (Wilson 95%) | 45/46 (88.7 to 99.6%) | 44/46 (85.5 to 98.8%) |
| fully passing | 34/46 | 33/46 |
| citations_ok | 46/46 | 46/46 |
| LLM calls per question, dropped attempts excluded / included | 3.33 / 3.43 | 3.89 / 4.09 |
| time to first text p50 / p95 | 7.9 / 13.9 s | 10.7 / 20.9 s |
| generation USD per 1000, no cache discount, dropped excluded / included | 3.69 / 3.83 | 5.91 / 6.23 |
| generation USD per 1000, with cache discount, dropped excluded / included | not recorded | 3.80 / 4.03 |

Costs are off-peak and do not include the judge. The v1 code does not record cache hits, so there is no discounted figure for v1.

**v1 vs v2 on the same 46 held-out questions shows no measurable quality difference**: behavior_ok 45/46 vs 44/46, soft score 0.864 vs 0.884, paired exact McNemar p = 1.0. v2 costs about 60% more per question on the same basis (no cache discount: 3.69 vs 5.91 USD per 1000, or 3.83 vs 6.23 with dropped attempts) and is slower.

In detail: on behavior_ok one question differs (only v1 right: hE03). On full pass 6 questions pass only in v2 and 7 only in v1 (p = 1.0). The soft score is higher in v2 on 12 questions, lower on 10 and equal on 24 (sign test p = 0.83). The counts are small, so a small real difference would not be seen.

The lower score on the 24-question split (0.745) mostly reflects a harder question set: the unchanged v1 scores 0.864 on these 46. On group D, v1 also scores 3/3 here against 0/3 there, so this set does not test whether `answer-v4` fixed group D. So most of the gap between the v1 and v2 headline numbers above is not from the system changes.

| group | n | behavior_ok v1 / v2 | soft v1 / v2 |
|---|---|---|---|
| A | 16 | 16 / 16 | 0.901 / 0.906 |
| B | 8 | 8 / 8 | 0.958 / 0.865 |
| C | 7 | 7 / 7 | 0.857 / 0.798 |
| D | 3 | 3 / 3 | 0.694 / 0.833 |
| E | 12 | 11 / 10 | 0.799 / 0.931 |

Judge noise is large next to the difference. It re-graded 12 times for v1 (7 questions) and 18 times for v2 (14 questions). Of the 13 questions where full pass differs, 7 rest on a verdict that looks wrong (hA04, hA09, hE11 against v1; hA18, hB02, hC01, hC03 against v2; read by the author's Claude Code agent, not human-verified). Scores are unchanged.

Limits: the model behind `deepseek-flash` may have changed since 2026-12-09, which cannot be checked; v1 was run after v2, post-hoc; `shipping` on main is no longer v1 because the prompt version and the planner prompt are shared by all profiles, so v1 had to run from the tag ([how](eval/posthoc/README.md)).

## Decisions and things that did not help

Everything here was measured on the dev set (28 questions, labels not reviewed), so treat it as a hint.

- Hybrid search (BM25 plus embeddings) and rerank: measured with both judges. Neither judge saw a gain end to end. Ranking recall improved a little, but the context that reached the answer did not change, and the first text came about 3 seconds later. The difference is within noise for 28 questions, so I do not conclude it is worse. The flags stay off.
- The two judges are compared with each other, not blended into one score.
- `citations_ok` (is each citation justified) is not a published number. On the same 10 questions of the second round the judge agreed with Claude on 9, but it marked no citation as wrong and missed the one error Claude found. Ten questions are too few to conclude.
- Not done and not measured: putting the article title into the embedded text (`embed_text`), and parent/child chunking (search on clauses, return the whole article). See [BACKLOG](docs/BACKLOG.md).

Each experiment with its numbers and limits: [docs/rag-decision-log.md](docs/rag-decision-log.md).

## What it takes to run it for real

- Input guard and PII masking. Email, phone and labeled ID numbers are masked before anything leaves the server. Names and unlabeled numbers are not.
- Data notice with versioned consent. Chat and upload return 403 until the user accepts the current version, and ask again when it changes.
- Daily quota: 3 questions for guests (by cookie, 30 by IP), 10 for signed-in users. Taking a unit is one atomic statement. Units are refunded on system errors.
- Cost caps. A cap per run and a global daily cap (default 1.5 USD, configurable in `app/config.py`), kept in Postgres and reloaded at startup.
- Per-run log in Postgres: status, latency, tokens, cache hit and miss, tool calls. It stores no question or contract text.
- Cost of generating an answer for `shipping_v2` averaged about 0.004 USD per question (4.09 USD per 1000), over the 28 dev questions, at off-peak prices and with the cache discount applied. Judging is not included. It is not comparable with the 3.60 USD above, which is `shipping` v1 on the v1 test set with cached input at the full price. `shipping_v2` makes more LLM calls per question (3.89 on dev, against 3.33 for v1 on test; different question sets, so only a hint), which is why it costs more even with the discount.
- CI with four jobs: API lint, types and tests; API against Postgres with migrations; web typecheck, lint, tests and build; web end-to-end tests against a mock server.
- Docker Compose with Caddy, which sets HSTS, nosniff, frame deny and a Content-Security-Policy. The demo is self-hosted behind a Cloudflare Tunnel. [docs/DEPLOY.md](docs/DEPLOY.md) describes the tunnel setup that ran, and marks the steps that were not run on a real machine (service setup, R2, reboot test).

## Known limits

- Not legal advice. The corpus is a consolidated text dated 12/02/2026 and can be out of date.
- Calculator formulas have three points not checked against the implementing decrees: rounding of leftover months, the 20% night overtime rule, and rounding of leave days.
- Pending amendments (Law 52/2026/QH16, effective 01/03/2027) were read from a signed scan, not checked against the Official Gazette. Answers touching them carry a warning.
- Whole-contract checking against the law is not built.
- The test sets are small (24 and 46 questions). The judge has no human calibration. Dev labels are unreviewed.
- Scanned files go unmasked to DeepSeek for OCR. DeepSeek stores data in China.

## Run it locally

You need Docker with Compose v2. These commands run fakes: no API is called and every question gets the same canned answer.

```bash
cp .env.example .env    # change POSTGRES_PASSWORD before the first run
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Open <https://localhost>. The browser warns because Caddy uses an internal certificate. Stop with `docker compose --env-file .env -f deploy/docker-compose.yml down` (add `-v` to delete data). Running with real models costs API money: see [DEVELOPMENT](docs/DEVELOPMENT.md).

## Stack

Python, FastAPI, LangGraph, Qdrant, Postgres; React, Vite, TypeScript; Docker Compose with Caddy. Models: DeepSeek (answers, OCR), Cloudflare Workers AI (embeddings), Cerebras (judge, evaluation only).

## Docs (in Vietnamese)

- [DESIGN](docs/DESIGN.md): design, evaluation, limits.
- [rag-decision-log](docs/rag-decision-log.md): each experiment and why a choice was made.
- [DEPLOY](docs/DEPLOY.md): deploying behind a Cloudflare Tunnel, backup, rollback.
- [BACKLOG](docs/BACKLOG.md): what is not done.

More: [BACKEND](docs/BACKEND.md), [OPERATIONS](docs/OPERATIONS.md), [DEVELOPMENT](docs/DEVELOPMENT.md).

## License and data

Code and `eval/golden/` are [MIT](LICENSE). The golden set is public so the evaluation can be reproduced. `data/laws/` is the consolidated law text 18/VBHN-VPQH from the Official Gazette (congbao.chinhphu.vn); the source and SHA-256 are in `data/laws/raw/SOURCE.md`.

With real models, questions and file contents are sent to DeepSeek (stored and processed in China) and Cloudflare Workers AI. Login goes through Google. Details, retention periods and the limits of PII masking: [docs/DATA-POLICY.md](docs/DATA-POLICY.md), also shown at `/data-policy` in the app.
