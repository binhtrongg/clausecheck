# Tập dev đóng băng (44 câu)

- Ngày đóng băng: 2026-12-17.
- Số câu: 44 (`split: "dev"`): 33 câu cũ (q018–q312) và q401–q411 mới (11).
- Đã duyệt (`verified: true`): 11 câu, toàn bộ là q401–q411. 33 câu cũ vẫn `verified: false`, như trước; không đổi.
- Quy tắc: không sửa `questions.jsonl`, `labels.jsonl` hay `article_roles_dev.jsonl` cho 44 câu này nữa. Muốn sửa thì ghi vào nhật ký dưới đây và tính lại băm.

## Mã băm

Băm SHA-256 theo thứ tự id tăng dần. Với mỗi câu: dòng câu hỏi, dòng nhãn, rồi các dòng vai trò của câu đó theo số điều, đều dạng JSON có khóa được sắp (`sort_keys`), `ensure_ascii=False`.

sha256: 40929d82191e3adbc050b6c34206e92f8ced3f2d61658bae0d2a34cfadda7f6f

## Nhật ký thay đổi

| Ngày | Câu | Thay đổi và lý do |
|---|---|---|
| 2026-12-17 | q401–q411 | Thêm, duyệt bởi chủ dự án. q410: Đ115 khoản 1 từ điều bắt buộc thành điều phụ (đối chiếu). |
