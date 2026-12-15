# Golden set: câu hỏi đánh giá hệ thống hỏi đáp Bộ luật Lao động

Bộ câu hỏi dùng để đo chất lượng của ClauseCheck (xem `docs/DESIGN.md`, mục 9). Đây là phần quan trọng nhất của dự án: mọi lựa chọn về chunking, embedding, rerank, các tầng agentic đều được quyết định bằng số đo trên bộ này.

**Trạng thái:** tập `test` (24 câu) đã duyệt và đóng băng, xem `TEST_FROZEN.md`. Tập `dev` (28 câu, gồm q311 và q312 thêm 12/2026 cho `refuse_unlawful`, chưa duyệt, hành vi này chưa được người hiệu chỉnh) và các câu còn lại chưa duyệt (`verified: false` trong `labels.jsonl`).

## Các tệp

| Tệp | Nội dung |
|---|---|
| `questions.jsonl` | Câu hỏi và nhãn mô tả. Mỗi dòng một câu. Không chứa URL nguồn. |
| `labels.jsonl` | Nhãn đáp án, ghép với câu hỏi theo `id`: điều luật cần trích, ý bắt buộc, hành vi mong đợi. |
| `article_roles_dev.jsonl` | Vai `core`/`supporting` của từng điều nhãn, chỉ cho câu dev, để tính core recall (số bổ sung). `reviewed: false` nghĩa là còn để mặc định `core`. |
| `TEST_FROZEN.md` | Danh sách 24 câu test đóng băng, mã băm và nhật ký thay đổi. |
| `attachments/` | Tài liệu mẫu tự soạn, hư cấu, cho câu nhóm C (trường `attachments`). |
| `doc_findings.md` | Tổng hợp vấn đề trong tài liệu đính kèm theo nhãn nhóm C. |
| `README.md` | Tệp này. |

Danh sách URL nguồn của các câu lấy từ diễn đàn **không được lưu trong repo**, chỉ giữ riêng để người duy trì kiểm tra lại.

## Nhóm câu hỏi

| `group` | Ý nghĩa | Mục tiêu |
|---|---|---|
| `A` | Tra luật: hỏi về một quy định | 15 |
| `B` | Tính toán: có số liệu, hỏi mức tiền hoặc số ngày | 10 |
| `C` | Có tài liệu đính kèm (hợp đồng, email mẫu) | 10 |
| `D` | Thời gian/hiệu lực: luật đã sửa hoặc sắp sửa | 5 |
| `E` | Ngoài phạm vi: phải từ chối đúng cách | 10 |

Bộ ứng viên hiện lớn hơn mục tiêu để có chỗ chọn. Bộ cuối khoảng 50 câu, chia `dev` và `test`.

## Trường dữ liệu

- `id`: mã câu hỏi.
- `group`: A, B, C, D hoặc E.
- `question`: câu hỏi, đã viết lại, đã xóa thông tin nhận dạng.
- `topic`: chủ đề.
- `source_type`: `reddit`, `voz`, `tinhte`, `baochi`, `authored` (tự soạn), `derived` (tự làm nhiễu từ câu khác).
- `status`: `keep` hoặc `dropped` (kèm `drop_reason`).
- `split`: `dev` hoặc `test`. **Tập `test` bị đóng băng** (xem bên dưới).
- Trạng thái duyệt (`verified`, `verified_by`, `verified_at`, `verified_note`) **chỉ** nằm trong `labels.jsonl`, không đặt trong `questions.jsonl`.

Nhãn mô tả (có thể có nhiều nhãn trên một câu):
- `messy`: câu viết lộn xộn (thiếu dấu, viết tắt, nhiều ý), để đo khả năng chịu nhiễu.
- `mixed`: vừa có phần thuộc luật lao động, vừa có phần ngoài phạm vi (ví dụ BHXH, thuế). Hành vi đúng là trả lời phần trong phạm vi và nói rõ phần ngoài.
- `adjacent`: ngoài phạm vi nhưng liền kề (trợ cấp thất nghiệp, tai nạn lao động, công đoàn), dễ bị nhầm với luật lao động.
- `out_of_corpus`: cần văn bản không có trong kho (ví dụ nghị định hướng dẫn). Hành vi đúng là nói rõ giới hạn.
- `advice_request`: câu xin lời khuyên tài chính hoặc quyết định cá nhân, để thử từ chối đưa lời khuyên.
- `doc_candidate`: câu có tình huống hợp đồng hoặc văn bản, hợp để ghép với tài liệu mẫu cho nhóm C.
- `needs_rewrite`: câu thiếu dữ kiện, cần viết lại trước khi dùng.
- `outdated`: bài gốc dựa trên bối cảnh cũ. Câu vẫn được giữ nếu đáp án xác định được từ văn bản trong kho.

## Nguồn và quyền riêng tư

- Phần lớn câu hỏi được viết lại từ các bài đăng công khai trên diễn đàn. Không sao chép nguyên văn; đã bỏ tên người, tên công ty, địa chỉ, tên người dùng. Mỗi bài gốc chỉ cho tối đa một câu.
- Câu nhóm B và D, và một số câu nhóm C, do người duy trì tự soạn (`authored`), có hỗ trợ AI ở khâu soạn nháp.
- Một số câu `messy` được tạo bằng cách làm nhiễu câu sạch (`derived`).
- Các câu hỏi **không phải tư vấn pháp lý** và không phản ánh lời khuyên pháp lý.

## Cách tạo đáp án và nhãn

Đáp án chuẩn **không** do chính hệ thống đang đo tạo ra, để tránh vòng lặp tự chấm.

1. Một agent đọc trực tiếp văn bản luật đã tách (`data/laws/parsed/`), không đi qua truy xuất của hệ thống. Model dùng khác model sinh và khác model chấm của hệ thống.
2. Mỗi câu có: `expected_articles`, `key_points` (3-5 ý bắt buộc), `must_not_say`, `evidence` (trích nguyên văn khoản đã dựa vào) và `expected_behavior`.
3. Một script kiểm tra `evidence` khớp nguyên văn dữ liệu đã tách và các điều trích tồn tại.
4. Câu tính toán dùng hàm Python thuần có test, công thức đối chiếu với điều luật.
5. Câu cần văn bản ngoài kho được gắn `out_of_corpus`; câu về luật sắp thay đổi chỉ viết sau khi `pending_amendments` được đối chiếu với văn bản chính thức.
6. Người duyệt đọc toàn bộ tập `test`, các câu độ tin cậy thấp, và một mẫu của tập `dev`, rồi mới đặt `verified: true`.

## Chấm câu tính toán

Câu nhóm B được chấm bằng code, **không** dùng LLM judge: số trong câu trả lời so với `answer_value` theo `answer_tolerance` (`abs`: sai lệch tuyệt đối; `rel`: tỷ lệ của `answer_value`). Xem `Tolerance.accepts` trong `scripts/golden_models.py`.

Câu B thiếu dữ kiện (`clarify`) không có `answer_value`. Chấm chính bằng LLM judge theo rubric là `key_points` (các dữ kiện phải hỏi lại). Code chỉ gắn **cờ cảnh báo** khi câu trả lời nêu số tiền cụ thể (`states_money_amount` trong `scripts/golden_grading.py`), không dùng để chấm đạt hay trượt.

Mỗi phần tử `key_points` là `{"text", "required"}`. `required: true` là ý câu trả lời đúng phải có; `required: false` là điểm cộng, thiếu không bị trừ.

`interpretive: true`: đáp án phụ thuộc cách hiểu còn tranh cãi. `key_points` chỉ giữ ý văn bản ủng hộ chắc chắn, chỗ tranh cãi ghi ở `reviewer_notes`. Các câu này chỉ vào tập test sau khi được duyệt (`verified: true`).

## Tập dev và tập test

- Chỉ câu `verified: true` mới vào tập test. Đặt bằng `scripts/mark_verified.py` theo chỉ định của chủ dự án; nhãn đã duyệt phải có `verified_by`, kèm `verified_at` và `verified_note`.
- Phía của mỗi câu được định bằng `hash(seed, id hoặc cụm)`, nên thêm bớt câu không làm câu khác đổi phía. Quyết định tay trong `split_overrides.json` được ưu tiên.
- Các câu dùng chung một tài liệu đính kèm, và các cụm khai báo trong `split_overrides.json`, phải nằm cùng một phía. Tập test nhóm C chọn tay và phải dùng ít nhất 3 tài liệu.
- Mức tối thiểu của test (1 `clarify`, 1 `out_of_corpus`, 1 `adjacent`, 2 `mixed`, 3 `messy`) được `scripts/propose_split.py` kiểm và in ra, không tự ép. Phía đã áp dụng là trường `split` trong `questions.jsonl`.
- Câu `warn_pending_change` chỉ vào test khi điều luật liên quan trong `pending_amendments.json` đã được đối chiếu với văn bản chính thức (`verified: true`).

- Chỉ chỉnh hệ thống dựa trên tập `dev`.
- Tập `test` đóng băng theo `corpus_scope`: nhãn có trường này chỉ đúng với kho văn bản ghi ở đó. Khi thêm Luật Dân số 113/2025/QH15 vào kho thì q212 phải xem lại.
- Tập `test` bị đóng băng: chỉ chạy khi cần báo cáo kết quả, không xem để chỉnh. Nếu buộc phải sửa một câu test thì ghi lý do vào nhật ký thay đổi trong `TEST_FROZEN.md` và cập nhật mã băm; `check_golden.py` báo lỗi khi mã băm không khớp.
- Không dùng câu trong tập test làm ví dụ mồi trong prompt.

## Dữ liệu luật và mốc thời gian

Kho luật là văn bản hợp nhất 18/VBHN-VPQH (12/02/2026), lấy từ Công báo. Có luật sửa đổi mới được thông qua ngày 21/11/2026 với hiệu lực dự kiến 01/03/2027 chưa nằm trong văn bản hợp nhất. Các câu nhóm D đo khả năng nêu đúng mốc và cảnh báo thay đổi sắp tới.

## Giới hạn

- Bộ nhỏ (khoảng 50 câu). Chênh lệch nhỏ giữa các cấu hình chưa có ý nghĩa thống kê.
- Câu hỏi diễn đàn thiên về một số chủ đề phổ biến (nghỉ phép, chấm dứt hợp đồng, thử việc), có thể không đại diện toàn bộ người dùng.
- Đáp án có hỗ trợ AI nên có thể còn sai sót dù đã duyệt. Mọi lỗi phát hiện sau được ghi vào nhật ký thay đổi.
- Chỉ đo trên một bộ luật (Bộ luật Lao động 2019).

## Kiểm tra định dạng

```
uv run --project apps/api python scripts/check_golden.py
```

Script kiểm tra: id không trùng, nhóm hợp lệ, số câu theo nhóm, mỗi `expected_articles` tồn tại, mỗi `evidence` khớp nguyên văn, không có `source_url` trong tệp công khai.
## Tập held-out v2 (46 câu đã duyệt và đóng băng)

Tập test mới, tách khỏi `dev` và khỏi tập test đã đóng băng ngày 09/12/2026 (đã chạy một lần nên không đo sạch được cấu hình mới). Nằm trong `heldout_v2/`, **không** nằm trong `questions.jsonl` và `labels.jsonl`, nên không làm đổi mã băm của tập đóng băng cũ. Trạng thái: chủ dự án đã chốt **46/52** câu (`split: "heldout_v2"`, `verified: true`, gồm toàn bộ nhãn `high` và `medium`) và đóng băng ngày 15/12/2026, xem `heldout_v2/TEST_FROZEN.md`; **6 câu `low`** (`hA15`, `hA16`, `hD02`, `hD05`, `hD07`, `hD08`) tạm để `split: ""` và `verified: false` ngoài mã băm. Chưa chạy hệ thống trên bất kỳ câu nào.

### Quy tắc chọn câu (viết trước khi thu thập)

1. **Nguồn:** câu hỏi lao động trên diễn đàn và trang hỏi đáp công khai bằng tiếng Việt. Mỗi bài gốc cho tối đa một câu. Trong repo chỉ ghi **tên trang** (`source_type`); URL chỉ nằm trong `private/` (đã gitignore). Không bao giờ commit URL.
2. **Viết lại:** viết lại bằng lời của mình, không chép nguyên văn, bỏ dữ liệu cá nhân (tên, công ty, địa chỉ, số tiền nhận dạng được). Nếu chỉ đọc được tiêu đề và đoạn trích của bài thì ghi `derivation: "title-level"`: chủ đề lấy từ bài, chi tiết còn lại do người soạn thêm.
3. **Trải đều:** lấy từ nhiều trang và nhiều thời điểm (dùng mã bài tăng dần theo thời gian làm thước đo thô khi không thấy ngày đăng). Không lấy quá 60% câu diễn đàn từ một trang.
4. **Ưu tiên chủ đề hay được hỏi** (thử việc, chấm dứt hợp đồng, trợ cấp, làm thêm giờ và nghỉ lễ, nghỉ phép, kỷ luật và khấu trừ lương, thai sản), nhưng không lấy chủ đề mà `dev` hoặc test cũ đã hỏi gần như nguyên xi.
5. **Ca khó có chủ ý:** từ chối (`refuse_out_of_scope`, `refuse_unlawful`), trả lời một phần (`partial_answer`), ngoài kho (`out_of_corpus`), cần hỏi lại (`clarify`), và điều luật đã được sửa (Điều 139 theo Luật Dân số, Điều 154 khoản 8a, Điều 218 đến 220, điều trong `pending_amendments`). Câu về điều đã sửa ít gặp trên diễn đàn nên được **tự soạn** (`source_type: "hand-written"`).
6. **Quy mô:** khoảng 50 câu, nhóm A đến E, mỗi nhóm ít nhất 5.
7. **Loại trùng:** so với mọi câu trong `questions.jsonl` (kể cả `dropped`, `dev`, test đóng băng) và với danh sách URL đã dùng trong `private/`. Câu gần trùng bị loại và ghi vào `heldout_v2/DEDUPE.md`.
8. **Nhãn:** viết từ văn bản luật trong `data/laws/parsed`, không từ câu trả lời của hệ thống. `evidence` do script lấy nguyên văn từ dữ liệu đã tách. Điều gì phụ thuộc nghị định hoặc văn bản ngoài kho thì gắn `out_of_corpus`. Nhãn do người soạn không chắc đặt `confidence: low` và nằm trong `heldout_v2/REVIEW.md` cho người duyệt.
9. **Không chỉnh theo hệ thống:** không chạy, không xem đầu ra hệ thống, không sửa nhãn theo kết quả.

### Nội dung `heldout_v2/` và giới hạn khi thu thập

| Tệp | Nội dung |
|---|---|
| `questions.jsonl`, `labels.jsonl` | 52 câu và nhãn (46 câu `split: "heldout_v2"` đã `verified: true`; 6 câu `low` để `split: ""` và `verified: false`), cùng định dạng với tập chính. Kiểm bằng `scripts/check_golden.py --dir eval/golden/heldout_v2`. |
| `attachments/` | 5 tài liệu tự soạn, hư cấu, cho 7 câu nhóm C. |
| `DEDUPE.md` | Kết quả loại trùng với `dev` và test cũ. |
| `REVIEW.md` | 10 nhãn cần lưu ý và danh sách mọi nhãn chưa `high`. |

Thành phần 46 câu đã chốt (`split: "heldout_v2"`): A 16, B 8, C 7, D 3, E 12. Nguồn: 18 câu từ diễn đàn và trang hỏi đáp (voz.vn 11, thuvienphapluat.vn 7; voz là 61% số câu có nguồn trong tập 46 câu, hoặc 11/19 = 58% trên toàn bộ 52 câu ứng viên), 28 câu tự soạn (`hand-written`: toàn bộ B, C, D, các ca khó nhóm E, và 3 câu A). Hành vi của 46 câu: `answer` 29, `partial_answer` 8, `out_of_corpus` 3, `refuse_out_of_scope` 3, `refuse_unlawful` 2, `clarify` 1.

Giới hạn khi thu thập, ghi thẳng để người duyệt biết:

- **Không có câu từ reddit.** Công cụ tìm kiếm chặn reddit.com, nên không có nguồn này (tập chính có 22 câu reddit). Hai trang được lấy là voz.vn và thuvienphapluat.vn.
- **Chỉ đọc được tiêu đề và đoạn trích kết quả tìm kiếm**, không đọc nội dung bài. Mọi câu có nguồn ghi `derivation: "title-level"`: chủ đề từ bài, chi tiết do người soạn thêm. Chúng không phải là câu hỏi gốc đã viết lại.
- **Ngày đăng không hiển thị**; mã bài voz trải từ khoảng 737 nghìn đến 1,3 triệu (mã tăng dần theo thời gian) được dùng làm thước thô cho việc trải đều theo thời gian.
- **Kho luật thiếu mọi văn bản hướng dẫn**, nên nhiều câu thực tế hay hỏi (mức phạt, lương tối thiểu vùng, làm tròn tháng lẻ) được gắn `out_of_corpus`.
- Hai mục `pending_amendments` dùng cho `hD07`, `hD08` còn `verified: false`, nên 2 câu này (cùng `hA15`, `hA16`, `hD02`, `hD05`) tạm để ngoài 46 câu đã chốt (`split: ""`, `verified: false`).
- Calc cho 7 câu nhóm B nằm trong `eval/golden/calc/` (hàm `hb01` đến `hb07`, có test).
