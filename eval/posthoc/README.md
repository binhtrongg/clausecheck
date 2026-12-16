# Chạy hậu kiểm v1 trên held-out v2

`run_v1_on_heldout_v2.py` chạy cấu hình v1 một lần trên 46 câu held-out v2.

## Vì sao phải dùng worktree tại tag

Profile `shipping` trên main không còn là v1: `PROMPT_VERSION` là một hằng số dùng chung cho mọi profile (nay là `answer-v4`), prompt của planner cũng đã đổi (PR #93), và `pending_amendments.json` đã được viết lại (PR #70). Vì vậy script chạy trong checkout của tag `eval-frozen-244750e`, không sửa code cũ. Lúc chạy nó chỉ ghi đè: đường dẫn golden, thư mục báo cáo, trần phiên (0,25 USD), sổ chi phí riêng, cache embedding, file `.env` và `CLAUSECHECK_FILE_STORE=memory` (`.env` hiện dùng `s3`, code cũ không biết giá trị này).

## Cách chạy

```sh
git worktree add --detach ../v1 eval-frozen-244750e
cd ../v1/apps/api
PYTHONPATH=.:../..:../../scripts uv run python <main>/eval/posthoc/run_v1_on_heldout_v2.py --main-root <main>
```

Không có `--run` thì chạy thử: dựng container với cấu hình thật mà không gọi model, rồi chạy đủ 46 câu trên adapter giả với kết nối mạng bị chặn. Thêm `--run` để gọi provider. Script từ chối chạy nếu đã có kết quả `heldout_v2-shipping-v1-posthoc-*`. Script không tự kiểm giờ cao điểm và mã băm tập test, phải kiểm trước.

Chấm trên main: `eval.runners.shipping_score <report.json> --split heldout_v2`.

Bản đã commit khác bản đã chạy chỉ ở docstring và thứ tự import.

Kết quả từng câu: [heldout_v2_v1_vs_v2.md](heldout_v2_v1_vs_v2.md).
