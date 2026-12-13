# Triển khai công khai

Hướng dẫn đưa ClauseCheck lên một máy chủ có tên miền, và vận hành nó. Mọi lệnh chạy từ thư mục gốc của repo. Để ngắn, các lệnh dưới đây dùng:

```bash
alias dc='docker compose --env-file .env -f deploy/docker-compose.yml'
```

Đây không phải tư vấn pháp lý, và bản này là demo kỹ thuật; xem [Chính sách dữ liệu](../README.md#chính-sách-dữ-liệu) trước khi mở cho người khác dùng.

## 1. Các bước, theo thứ tự

1. **Máy chủ.** Docker với Compose v2. Cổng 80 và 443 mở ra internet (Caddy cần cả hai để lấy chứng chỉ). Không mở cổng nào khác: chỉ `caddy` publish cổng, `api`, `postgres` và `qdrant` nằm trong mạng nội bộ của Docker.
2. **DNS.** Trỏ bản ghi A (và AAAA nếu có) của tên miền về máy chủ, và chờ nó có hiệu lực trước khi chạy bước 5. Nếu không, Caddy không lấy được chứng chỉ.
3. **Lấy mã.** `git clone` repo, vào thư mục đó.
4. **Cấu hình.** `cp .env.example .env`, rồi đặt các biến ở mục 2. Không bao giờ commit `.env`.
5. **Dựng và chạy.**
   ```bash
   dc up -d --build
   dc --profile index run --rm index   # nạp luật vào Qdrant; chạy lại khi đổi embedder
   ```
6. **Kiểm tra.**
   ```bash
   dc ps                                  # api và caddy phải ở trạng thái healthy
   curl -s https://<tên-miền>/health/ready   # {"status":"ok","checks":{"postgres":"ok","qdrant":"ok"}}
   curl -sI https://<tên-miền>/ | grep -i -E "strict-transport|content-security|x-frame"
   ```
   Mở trang, bấm "Chính sách dữ liệu" trong hộp thoại đồng ý (trang `/data-policy`), đăng nhập bằng Google, hỏi một câu.
7. **Google OAuth** (mục 3), nếu chưa làm trước bước 6.
8. **Backup theo lịch** (mục 5).
9. **Đặt trần chi phí** (mục 2) và xem lại nó sau vài ngày đầu bằng truy vấn ở mục 4.

API chạy `alembic upgrade head` mỗi lần khởi động, nên schema tự lên đời khi bạn cập nhật mã và chạy lại `dc up -d --build`.

## 2. Biến môi trường

Trong `.env`. `.env.example` có đủ danh sách và giá trị mặc định.

| Biến | Giá trị cho bản công khai |
|---|---|
| `SITE_ADDRESS` | tên miền, ví dụ `clausecheck.example.com` (Caddy tự lấy chứng chỉ) |
| `POSTGRES_PASSWORD` | một mật khẩu mạnh, **khác `change-me`**. Đổi nó sau khi volume Postgres đã có dữ liệu thì không có tác dụng: mật khẩu được ghi vào volume lần đầu |
| `CLAUSECHECK_AUTH_PROVIDER` | `google`. Với `fake` mà `SITE_ADDRESS` không phải `localhost`, API **không khởi động** và nêu lỗi này |
| `CLAUSECHECK_GOOGLE_CLIENT_ID`, `CLAUSECHECK_GOOGLE_CLIENT_SECRET` | từ Google Cloud Console |
| `CLAUSECHECK_GOOGLE_REDIRECT_URI` | `https://<tên-miền>/api/auth/google/callback` |
| `CLAUSECHECK_ALLOWED_ORIGINS` | `["https://<tên-miền>"]` (mảng JSON); ghi ngoài origin này bị từ chối `403` |
| `CLAUSECHECK_JWT_SECRET` | ít nhất 32 ký tự ngẫu nhiên, ví dụ `openssl rand -base64 48`. Đặt cố định: đổi nó thì mọi phiên đăng nhập kết thúc |
| `CLAUSECHECK_COOKIE_SECURE` | `true` (mặc định) |
| `CLAUSECHECK_GENERATOR_PROVIDER`, `..._OCR_PROVIDER`, `..._EMBEDDER_PROVIDER` | `deepseek`, `deepseek`, `cloudflare` cho model thật; kèm `CLAUSECHECK_DEEPSEEK_API_KEY`, `CLAUSECHECK_CLOUDFLARE_ACCOUNT_ID`, `CLAUSECHECK_CLOUDFLARE_API_TOKEN` |
| `CLAUSECHECK_MAX_DAILY_USD` | trần chi phí mỗi ngày UTC. Compose mặc định **0.5** |
| `CLAUSECHECK_GUEST_COOKIE_DAILY_LIMIT`, `CLAUSECHECK_USER_DAILY_QUESTIONS` | câu mỗi ngày của khách (mặc định 3) và của người đăng nhập (mặc định 10). Khách còn bị giới hạn 30 câu mỗi ngày theo địa chỉ IP (`CLAUSECHECK_GUEST_IP_DAILY_LIMIT`) |
| `MAX_UPLOAD_BODY`, `MAX_API_BODY` | cỡ body tối đa Caddy cho qua: `11MiB` cho `/api/upload`, `64KiB` cho phần còn lại của `/api/*` |
| `CLAUSECHECK_PROFILE` | bỏ trống: Compose chạy `shipping_v2` |
| `CLAUSECHECK_AGENTIC` | không cần đặt: các profile đã bật. Chỉ đặt `false` để đo không có agentic search |

Sửa `.env` rồi chạy `dc up -d` để container nhận giá trị mới. `dc restart` **không** đọc lại `.env`.

## 3. Đổi sang tên miền https

Làm đủ cả sáu việc; thiếu một thì đăng nhập hoặc gửi câu hỏi hỏng.

1. `SITE_ADDRESS=<tên-miền>` trong `.env`.
2. `CLAUSECHECK_ALLOWED_ORIGINS=["https://<tên-miền>"]`.
3. `CLAUSECHECK_GOOGLE_REDIRECT_URI=https://<tên-miền>/api/auth/google/callback`.
4. Trong Google Cloud Console (APIs & Services, Credentials, OAuth client): thêm `https://<tên-miền>` vào **Authorized JavaScript origins** và đúng URI ở mục 3 vào **Authorized redirect URIs**. Hai giá trị phải khớp từng ký tự với `.env`.
5. `CLAUSECHECK_AUTH_PROVIDER=google` và `CLAUSECHECK_JWT_SECRET` (mục 2), cùng `POSTGRES_PASSWORD` khác `change-me`.
6. **OAuth consent screen**: chuyển **Publishing status** từ *Testing* sang **In production** (nút *Publish app*). Ở *Testing* chỉ các tài khoản trong danh sách người thử đăng nhập được. Ứng dụng này chỉ xin thông tin cơ bản (openid, email, profile). Nếu Google đòi xác minh thêm thì làm theo hướng dẫn trên Console; phần này chưa được kiểm tra với tài khoản thật.

Sau đó: `dc up -d`.

Cookie đăng nhập là `HttpOnly`, `SameSite=Lax`, `Secure`. Giao diện và API cùng một origin (qua Caddy), nên không cần cấu hình CORS.

## 4. Dừng khẩn cấp

Cách nhanh nhất, chặn mọi lệnh gọi tới API:

```bash
dc stop api
```

Trang tĩnh vẫn mở, còn `/api/*` trả lỗi 502 cho tới khi bạn chạy `dc start api`. Dữ liệu không mất.

Cách giữ API sống nhưng cắt mọi lệnh gọi trả phí: đặt `CLAUSECHECK_MAX_DAILY_USD=0` (hoặc một số rất nhỏ như `0.01`) trong `.env`, rồi:

```bash
dc up -d api
```

Với `0`, lệnh gọi trả phí đầu tiên cũng bị từ chối; người dùng thấy "Hệ thống đã đạt hạn mức chi phí. Vui lòng quay lại sau." và lượt hỏi được hoàn lại. Trần tính theo ngày UTC và lưu ở Postgres, nên khởi động lại không xóa số đã tiêu. Để mở lại, đặt lại giá trị cũ và chạy lại `dc up -d api`.

Xem hôm nay đã tiêu bao nhiêu:

```bash
dc exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select * from daily_cost order by day desc limit 7;"'
```

Nếu khóa nhà cung cấp bị lộ: thu hồi khóa ở nhà cung cấp trước, rồi mới đổi `.env` và chạy `dc up -d api`.

## 5. Backup và khôi phục Postgres

Postgres giữ hội thoại, tài khoản, bản ghi đồng ý, hạn mức và chi phí. Qdrant chỉ chứa chỉ mục của luật, dựng lại được bằng lệnh `index`; file đính kèm hết hạn sau 24 giờ. Vì vậy chỉ Postgres cần backup. File dump chứa nội dung hội thoại của người dùng: giữ nó riêng tư (`chmod 600`) và đừng đưa vào repo.

**Sao lưu một lần:**

```bash
mkdir -p backups && chmod 700 backups
dc exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > backups/clausecheck-$(date +%F).dump
chmod 600 backups/*.dump
```

**Đặt lịch bằng cron** (`crontab -e`; trong crontab, `%` phải viết là `\%`). Mỗi ngày 03:00, giữ 14 ngày:

```cron
0 3 * * * cd /srv/clausecheck && docker compose --env-file .env -f deploy/docker-compose.yml exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/clausecheck-$(date +\%F).dump && find backups -name 'clausecheck-*.dump' -mtime +14 -delete
```

Đổi `/srv/clausecheck` thành thư mục repo của bạn. Chép các file dump sang một máy khác; một bản chỉ nằm cùng ổ đĩa với Postgres không cứu được khi mất ổ.

**Khôi phục** (ghi đè dữ liệu hiện có):

```bash
dc stop api
dc exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  < backups/clausecheck-2026-12-13.dump
dc start api
```

Thử khôi phục vào một máy khác định kỳ; một bản backup chưa từng được khôi phục thì chưa chắc dùng được.

## 6. Migration và rollback

`alembic upgrade head` chạy mỗi lần API khởi động. Mọi migration (`apps/api/migrations/versions/`) đều có `downgrade`.

Để lùi một bước:

1. Backup trước (mục 5). Có migration xóa cột hoặc bảng khi lùi, ví dụ `0010_consents` xóa bảng bản ghi đồng ý.
2. Dừng API, và quay mã về phiên bản cũ tương ứng, vì mã mới chạy lại sẽ tự `upgrade` lên:
   ```bash
   dc stop api
   git checkout <commit-cũ>
   dc run --rm --no-deps api alembic downgrade -1
   dc up -d --build api
   ```
   `alembic downgrade <mã-bản>` lùi tới một bản cụ thể; `dc run --rm --no-deps api alembic current` cho biết bản hiện tại.

Nếu lùi không đủ, khôi phục từ backup (mục 5).

## 7. Việc còn lại sau khi lên

- CSP của Caddy còn `'unsafe-eval'` trong `script-src`, vì thư viện Ajv ở giao diện dựng bộ kiểm tra bằng `new Function`. Biên dịch trước các bộ kiểm tra lúc build thì bỏ được.
- Rate limit chỉ có trong ứng dụng (theo IP và theo cookie), chưa có ở Caddy.
- Log của API ở dạng mặc định của uvicorn: có địa chỉ IP và query string của callback đăng nhập (mã dùng một lần). Không có log nào ghi câu hỏi, câu trả lời hay nội dung file.
- Hộp thoại đồng ý chỉ ghi nhận phiên bản thông báo. Khi sửa `contract/notice.py` hay trang `/data-policy`, đổi `NOTICE_VERSION` nếu nội dung thay đổi về bản chất, để mọi người được hỏi lại.
