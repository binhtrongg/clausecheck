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
flowchart TD
    B[Browser] -->|HTTPS| T[Cloudflare Tunnel]
    T --> C["Caddy: headers, proxy"]
    C --> S1
    subgraph API["API (FastAPI)"]
        S1["Origin check, rate limit"] --> S2["Guest or signed-in user"]
        S2 --> S3["Consent check"]
        S3 --> S4["Open conversation"]
        S4 --> S5["Daily quota"]
        S5 --> S6["guard_input rules"]
        S6 --> AG["Agent (LangGraph)"]
        AG --> AN["Answer streamed as SSE"]
    end
    S1 -.->|"403 origin, 429 rate"| X(["Run refused"])
    S3 -.->|"403 consent_required"| X
    S4 -.->|"404, 409 busy"| X
    S5 -.->|quota_exceeded| X
    S6 -.->|input_blocked| X
    AG -.->|budget_exceeded| X
    AG --> Q[("Qdrant: law index")]
    AG --> W["Cloudflare Workers AI: embeddings"]
    AG --> D["DeepSeek: plan, answer"]
    AN --> P[("Postgres: state, run log, cost")]
```

Refusals. Origin, rate limit, consent and conversation errors are plain HTTP errors before the stream starts. `quota_exceeded`, `input_blocked` and `budget_exceeded` arrive as error events in the stream. A blocked question still uses up one daily question; a budget error gives it back. Cost caps (0.5 USD per run and 1.5 USD per day by default) are checked before each paid call, and a run is stopped after 240 seconds.

The agent loop, in more detail:

```mermaid
flowchart TD
    Q["Question after guard"] --> P["Plan: model picks tools"]
    P -->|"small talk, v2 only"| NS["Reply without search"]
    P -->|"no tools asked"| EN["enough"]
    P -->|"tools asked"| T
    P -.->|"60 s or planner error"| FB["Dense search if nothing found"]
    subgraph T["Run tools"]
        S["search_law, get_article: max 4"]
        R["read_articles: max 3 calls"]
        K["calc_*: max 2 calls"]
    end
    T --> L{"Limit reached?"}
    L -->|"no, evaluate"| P
    L -->|"4 searches used"| TL["tool_limit"]
    L -->|"30,000 planner tokens"| TB["token_budget"]
    TL --> CR{"No calc ran yet?"}
    TB --> CR
    CR -->|"yes (v2)"| XC["One extra calc call"]
    CR -->|no| A
    XC --> A
    EN --> A["Answer with found articles"]
    FB --> A
```

`search_law` embeds the query and searches Qdrant. `get_article` fetches one article by number. `read_articles` reads whole articles that a search result linked to. `calc_severance`, `calc_overtime` and `calc_leave` are the calculators. The limits shown are `shipping_v2`; `shipping` v1 allows 3 searches. The loop ends with `enough` when the model asks for no more tools, with `tool_limit` when the searches are used up, or with `token_budget` when the planner has used 30,000 tokens (text of fetched articles is not counted). The token check comes first. A 60-second search time limit or a planner error falls back to a plain dense search if nothing was found.

Every component sits behind a `typing.Protocol` port (embedder, reranker, vector store, LLM client, OCR, quota, run log and others). Only the composition root builds concrete adapters, and every port has a fake for tests. `tests/test_layering.py` scans imports so the layers cannot leak into each other. The answer streams as SSE blocks (`block_start`, `block_delta`, `block_stop`). Types for the events are generated from the backend schema into TypeScript.

## Evaluation

Method. The golden set has labeled questions in five groups. The test set (24 questions) was frozen with a SHA-256 hash before measuring and run once, so it is not used to tune the system. The judge is an LLM from a different model family than the generator (Cerebras `gpt-oss-120b` judging DeepSeek output). Results below are the frozen test set, profile `shipping` (v1), commit `244750e`, generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, no rerank.

| group | questions | n | behavior_ok | soft score |
|---|---|---|---|---|
| A | law lookup | 6 | 6/6 | 0.778 |
| B | calculation | 4 | 4/4 | 0.906 |
| C | attached documents | 7 | 7/7 | 0.750 |
| D | effective dates and amendments | 3 | 0/3 | 0.222 |
| E | out of scope | 4 | 4/4 | 0.917 |
| all | | 24 | 21/24 | 0.745 |

`behavior_ok` asks whether the system did the right kind of thing: answer when it should answer, refuse when it should refuse. The soft score averages over required key points (covered 1, partial 0.5, missing 0). Fully passing (right behavior, no missing point, nothing forbidden said) was 15/24. Other numbers: 3.33 LLM calls per question, time to first text p50 7.9 s and p95 16.6 s, generation cost 3.60 USD per 1000 questions. That cost counts all input at the full price, including input the provider served from its cache, so it is an upper bound.

The measured weak spot is group D: 0/3. My unverified guess is that the answer prompt does not see the effective date of an amendment. I have not fixed it, because the test set was used once.

How far to trust this. 24 questions is small. The Wilson 95% interval for behavior_ok is 69.0% to 95.7%, and it ignores judge error. The judge was calibrated against grades from Claude, not a human, in two rounds of 10 dev questions each. The first round (10 questions) showed faults in `judge-v1` and led to `judge-v2`. On the second round, `judge-v2` agreed with Claude on behavior_ok for 10/10 questions and on 31 of 36 key-point verdicts (33 of 36 when only covered or not covered is compared). On dev, a second judge (`gpt-6-luna`) re-graded the same 28 questions and the same stored answers for two runs, so this is not an independent measurement. It agreed with the first judge on behavior_ok for 26/28 questions in each run, and on 88/99 and 82/99 key-point verdicts. The two judges are never merged into one number. Dev labels are not reviewed, so dev numbers are not in the table above.

The deployed demo runs `shipping_v2`, which adds a persona, off-topic skipping, follow-up context and a fourth search. It has not been run on the test set.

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
- Cost of generating an answer for `shipping_v2` averaged about 0.004 USD per question (4.09 USD per 1000), over the 28 dev questions, at off-peak prices and with the cache discount applied. Judging is not included. It is not comparable with the 3.60 USD above, which is `shipping` v1 on the test set with cached input at the full price. `shipping_v2` makes more LLM calls per question (3.89 on dev, against 3.33 for v1 on test; different question sets, so only a hint), which is why it costs more even with the discount.
- CI with four jobs: API lint, types and tests; API against Postgres with migrations; web typecheck, lint, tests and build; web end-to-end tests against a mock server.
- Docker Compose with Caddy, which sets HSTS, nosniff, frame deny and a Content-Security-Policy. The demo is self-hosted behind a Cloudflare Tunnel. [docs/DEPLOY.md](docs/DEPLOY.md) describes the tunnel setup that ran, and marks the steps that were not run on a real machine (service setup, R2, reboot test).

## Known limits

- Not legal advice. The corpus is a consolidated text dated 12/02/2026 and can be out of date.
- Calculator formulas have three points not checked against the implementing decrees: rounding of leftover months, the 20% night overtime rule, and rounding of leave days.
- Pending amendments (Law 52/2026/QH16, effective 01/03/2027) were read from a signed scan, not checked against the Official Gazette. Answers touching them carry a warning.
- Whole-contract checking against the law is not built.
- The test set is 24 questions. The judge has no human calibration. Dev labels are unreviewed.
- Scanned files go unmasked to DeepSeek for OCR. DeepSeek stores data in China.

## Run it locally

You need Docker with Compose v2. These commands run fakes: no API is called and every question gets the same canned answer.

```bash
cp .env.example .env    # change POSTGRES_PASSWORD before the first run
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Open <https://localhost>. The browser warns because Caddy uses an internal certificate. Stop with `docker compose --env-file .env -f deploy/docker-compose.yml down` (add `-v` to delete data). Running with real models costs API money: see [DEVELOPMENT](docs/DEVELOPMENT.md).

## Stack and docs

Python, FastAPI, LangGraph, Qdrant, Postgres; React, Vite, TypeScript; Docker Compose with Caddy. Models: DeepSeek (answers, OCR), Cloudflare Workers AI (embeddings), Cerebras (judge, evaluation only). The docs below are in Vietnamese.

- [DESIGN](docs/DESIGN.md): design, evaluation, limits.
- [BACKEND](docs/BACKEND.md): API, conversations, quota, upload.
- [rag-decision-log](docs/rag-decision-log.md): each experiment and why a choice was made.
- [BACKLOG](docs/BACKLOG.md): what is not done.
- [DEPLOY](docs/DEPLOY.md), [OPERATIONS](docs/OPERATIONS.md), [DEVELOPMENT](docs/DEVELOPMENT.md): deploying, running, developing.

## License and data

Code and `eval/golden/` are [MIT](LICENSE). The golden set is public so the evaluation can be reproduced. `data/laws/` is the consolidated law text 18/VBHN-VPQH from the Official Gazette (congbao.chinhphu.vn); the source and SHA-256 are in `data/laws/raw/SOURCE.md`.

With real models, questions and file contents are sent to DeepSeek (stored and processed in China) and Cloudflare Workers AI. Login goes through Google. Details, retention periods and the limits of PII masking: [docs/DATA-POLICY.md](docs/DATA-POLICY.md), also shown at `/data-policy` in the app.
