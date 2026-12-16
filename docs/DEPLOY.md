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
| `PUBLISH_ADDRESS`, `CLAUSECHECK_TRUSTED_PROXY` | sau Cloudflare Tunnel: `127.0.0.1` và `cloudflare` (mục 7). Mặc định `0.0.0.0` và `none` |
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

Postgres giữ hội thoại, tài khoản, bản ghi đồng ý, hạn mức và chi phí. Qdrant chỉ chứa chỉ mục của luật, dựng lại được bằng lệnh `index`; file đính kèm hết hạn sau 24 giờ (ở volume hoặc ở bucket R2, mục 9). Vì vậy chỉ Postgres cần backup. File dump chứa nội dung hội thoại của người dùng: giữ nó riêng tư (`chmod 600`) và đừng đưa vào repo.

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

### Máy Windows (Docker Desktop)

Script ở `deploy/ops`, không chứa bí mật. Không chuyển hướng file dump qua PowerShell (hỏng dữ liệu nhị phân); script tạo dump trong container rồi `docker cp`.

| File | Việc |
|---|---|
| `backup-postgres.ps1` | `pg_dump -Fc`, kiểm bằng `pg_restore -l`, lưu `daily-<yyyyMMdd-HHmm>.dump` ở `%USERPROFILE%\ops\backups` |
| `register-backup-task.ps1` | đăng ký tác vụ `ClauseCheck Backup` chạy hằng ngày (mặc định 12:00 giờ máy) |
| `test-restore.ps1` | khôi phục một bản vào Postgres tạm không có mạng, in phiên bản schema và số dòng |

```powershell
powershell -ExecutionPolicy Bypass -File deploy\ops\register-backup-task.ps1
Start-ScheduledTask -TaskName 'ClauseCheck Backup'      # chạy thử ngay
powershell -ExecutionPolicy Bypass -File deploy\ops\test-restore.ps1 -Dump <đường-dẫn-bản-dump>
```

- **Giữ 3 bản `daily-*`, và không bản nào quá 3 ngày.** Trang `/data-policy` hứa như vậy, nên bản quá hạn bị xóa cả khi lần dump hôm đó lỗi: lỗi liên tiếp 3 ngày thì không còn bản nào. Đổi số này thì sửa trang đó.
- **`pre-*.dump`** (tạo tay trước khi deploy) script không bao giờ xóa. Chúng cũng chứa hội thoại; trang `/data-policy` nói rõ là chưa có thời hạn xóa.
- **Lỗi không tự báo cho ai.** Xem `%USERPROFILE%\ops\backup.log`; khi lần gần nhất lỗi có file `ops\backup.FAILED`, và `Get-ScheduledTaskInfo 'ClauseCheck Backup'` cho mã lỗi khác 0.
- Tác vụ chạy trong phiên của người đang đăng nhập (Docker Desktop cần vậy). Lỡ giờ thì chạy bù.
- Bản sao nằm cùng ổ đĩa với Postgres: không cứu được khi hỏng ổ hay mất máy.
- Khôi phục một bản cũ làm sống lại hội thoại đã xóa sau thời điểm dump.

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

## 7. Máy ở nhà (sau Cloudflare Tunnel)

Chạy trên một máy ở nhà, không mở cổng nào trên router: `cloudflared` trên máy gọi ra Cloudflare, và Cloudflare chuyển lưu lượng của tên miền về `http://localhost:80` (Caddy). Cloudflare lo HTTPS; Caddy chỉ nói HTTP trên cổng 80.

Tunnel đã chạy thật: `askdam.tooldi.ai` được phục vụ qua một Cloudflare Tunnel tự host (mục 7.1 và 7.2: `.env`, tạo tunnel, ingress). Phần còn lại của mục này, gồm chạy `cloudflared` như service, `winget`, `powercfg`, sao lưu bằng `age` (mục 7.3 đến 7.4) và Tailscale, lấy từ tài liệu và trí nhớ, **chưa chạy thử trên máy thật**; các bước với R2 (mục 9) và thử khởi động lại máy cũng chưa chạy thử. Đối chiếu với tài liệu của Cloudflare trước khi làm: [Downloads](https://developers.cloudflare.com/tunnel/downloads/), [tạo tunnel quản lý cục bộ](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/), [chạy như service trên Linux](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/as-a-service/linux/) và [trên Windows](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/as-a-service/windows/).

Phần phía repo đã chạy thử (model giả, qua Caddy thật): cổng chỉ ở `127.0.0.1`, `SITE_ADDRESS=:80` không chuyển hướng sang HTTPS, cookie vẫn có `Secure`, hạn mức theo IP phân biệt hai giá trị `CF-Connecting-IP`, origin `https://` của tên miền được nhận còn `http://` bị từ chối.

### 7.1 `.env` cho kiểu này

```bash
SITE_ADDRESS=:80                       # không bật HTTPS tự động: tunnel đã lo
PUBLISH_ADDRESS=127.0.0.1              # Caddy chỉ mở cổng 80 và 443 trên chính máy này
CLAUSECHECK_TRUSTED_PROXY=cloudflare   # đọc IP thật từ CF-Connecting-IP
CLAUSECHECK_AUTH_PROVIDER=google
CLAUSECHECK_GOOGLE_REDIRECT_URI=https://<tên-miền>/api/auth/google/callback
CLAUSECHECK_ALLOWED_ORIGINS=["https://<tên-miền>"]
# cùng JWT_SECRET, GOOGLE_*, POSTGRES_PASSWORD như mục 2 và 3
```

- **`PUBLISH_ADDRESS=127.0.0.1` là bắt buộc khi bật `CLAUSECHECK_TRUSTED_PROXY=cloudflare`.** API tin `CF-Connecting-IP` từ Caddy; nếu cổng 80 mở ra mạng nhà, ai trong mạng cũng gửi được header giả và đổi IP của mình để lách hạn mức theo IP.
- API **không khởi động** nếu `SITE_ADDRESS` không phải `localhost` mà redirect URI hay một origin không bắt đầu bằng `https://` (tên miền công khai, dù Caddy chỉ nghe HTTP), hoặc nếu đăng nhập còn là `fake`, hoặc nếu bật `CLAUSECHECK_TRUSTED_PROXY` mà thiếu `CLAUSECHECK_TRUSTED_NETWORKS` (Compose đặt sẵn).
- Cookie luôn có `Secure`; trình duyệt thấy HTTPS của Cloudflare nên vẫn nhận cookie.
- Không bật `CLAUSECHECK_TRUSTED_PROXY` khi không có tunnel: mặc định `none`, khi đó `CF-Connecting-IP` bị bỏ qua.

### 7.2 Cài `cloudflared` và tạo tunnel

Cần một tên miền đã nằm trong tài khoản Cloudflare (DNS do Cloudflare quản lý). Làm một lần, trên máy sẽ chạy:

```bash
cloudflared tunnel login                              # mở trình duyệt, chọn tên miền
cloudflared tunnel create clausecheck                 # in ra UUID, ghi file credentials
cloudflared tunnel route dns clausecheck <tên-miền>   # tạo bản ghi CNAME
```

File cấu hình (ingress), ví dụ `/etc/cloudflared/config.yml` (Linux) hoặc `C:\Users\<bạn>\.cloudflared\config.yml` (Windows). Thay `<UUID>`:

```yaml
tunnel: <UUID>
credentials-file: /etc/cloudflared/<UUID>.json   # Windows: đường dẫn tới file .json cùng thư mục
ingress:
  - hostname: <tên-miền>
    service: http://localhost:80
  - service: http_status:404                      # bắt buộc, đứng cuối
```

Kiểm tra: `cloudflared tunnel ingress validate`. Cách khác là tạo tunnel ở bảng điều khiển Zero Trust ("remotely-managed"): khi đó cấu hình ingress nằm trên Cloudflare, không có `config.yml`, và `service` vẫn là `http://localhost:80`.

### 7.3a Ubuntu Server

1. **Cài Docker** theo tài liệu của Docker và bật khi khởi động: `sudo systemctl enable --now docker`. Các container có `restart: unless-stopped` nên tự lên theo Docker.
2. **Cài `cloudflared`** từ kho apt của Cloudflare (các lệnh thêm khóa và kho ở trang Downloads), rồi làm mục 7.2. Chép `~/.cloudflared/config.yml` và file `<UUID>.json` vào `/etc/cloudflared/`.
3. **Chạy như service:**
   ```bash
   sudo cloudflared --config /etc/cloudflared/config.yml service install
   sudo systemctl enable --now cloudflared
   systemctl status cloudflared
   ```
   `--config` cần vì `sudo` đặt `$HOME` là `/root`, nơi không có cấu hình của bạn.
4. **Không ngủ máy.** Ubuntu Server mặc định không ngủ; nếu cài bản desktop, `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target`.
5. **Tự cập nhật và tự khởi động lại.** `sudo apt install unattended-upgrades`, rồi trong `/etc/apt/apt.conf.d/50unattended-upgrades` đặt `Unattended-Upgrade::Automatic-Reboot "true";` và `Unattended-Upgrade::Automatic-Reboot-Time "04:00";` (sau giờ backup 03:00). Máy khởi động lại thì Docker, `cloudflared` và các container tự lên.
6. **Backup:** script và lịch ở 7.4.

### 7.3b Windows với WSL2 và Docker Desktop

1. **Cài WSL2 và Docker Desktop** (bật "Use the WSL 2 based engine"). Trong Docker Desktop: Settings, General, bật **Start Docker Desktop when you sign in**. Docker Desktop chỉ chạy khi có người đăng nhập, nên bật tự đăng nhập cho một tài khoản dùng riêng cho máy này (`netplwiz`, bỏ chọn "Users must enter a user name and password") và khóa màn hình thay vì đăng xuất. Cổng publish của Docker Desktop hiện ra ở `localhost` của Windows, nên `cloudflared` chạy trên Windows gọi được `http://localhost:80`.
2. **Repo và Compose nằm trong WSL2** (ví dụ `~/clausecheck`), không để trên ổ `C:` được mount vào WSL: chậm và dễ lỗi quyền.
3. **Cài `cloudflared` trên Windows:** `winget install --id Cloudflare.cloudflared` (hoặc tải file cài ở trang Downloads), rồi làm mục 7.2 trong PowerShell. Tạo service trong PowerShell chạy bằng Administrator: `cloudflared.exe service install`; trang Windows ở trên nói chỗ đặt `config.yml` cho service.
4. **Không ngủ máy:** PowerShell (Administrator):
   ```powershell
   powercfg /change standby-timeout-ac 0
   powercfg /change hibernate-timeout-ac 0
   powercfg /change monitor-timeout-ac 0   # tùy chọn
   ```
5. **Windows Update tự khởi động lại.** Settings, Windows Update, Advanced options: đặt **Active hours** ngoài giờ bạn dùng. Khi máy khởi động lại, tự đăng nhập (bước 1) kéo theo Docker Desktop và các container lên. Sau mỗi lần khởi động lại, kiểm tra mục 7.6.
6. **Backup bằng Task Scheduler.** Lưu script ở 7.4 vào WSL (ví dụ `~/backup-clausecheck.sh`, rồi `chmod +x`). Trong Task Scheduler tạo tác vụ chạy hằng ngày lúc 03:00, hành động: chương trình `wsl.exe`, tham số `-d Ubuntu -- /home/<user>/backup-clausecheck.sh` (đổi tên bản phân phối nếu khác).

### 7.4 Backup và chép ra ngoài máy

Một bản backup chỉ nằm trên ổ của chính máy không cứu được khi hỏng ổ hay mất máy. Script (Ubuntu hoặc WSL), `~/backup-clausecheck.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd ~/clausecheck                      # thư mục repo
mkdir -p backups
file="backups/clausecheck-$(date +%F).dump"
docker compose --env-file .env -f deploy/docker-compose.yml exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$file"
chmod 600 "$file"
find backups -name 'clausecheck-*.dump' -mtime +14 -delete
# Chép ra ngoài máy. File chứa nội dung hội thoại của người dùng: mã hóa trước khi gửi.
age -r "$(cat ~/.backup-age-recipient)" -o "$file.age" "$file"
rclone copy "$file.age" remote:clausecheck-backups/     # hoặc: rsync tới một máy khác qua Tailscale
rm -f "$file.age"
```

`age` (`sudo apt install age`) mã hóa bằng khóa công khai (đặt vào `~/.backup-age-recipient`); giữ khóa riêng ở nơi khác máy này. `rclone config` cấu hình `remote:` (Google Drive, S3, ổ khác...). Khôi phục theo mục 5, sau khi giải mã bằng `age -d -i <khóa-riêng>`. Cron trên Ubuntu: `0 3 * * * /home/<user>/backup-clausecheck.sh >> /home/<user>/backup.log 2>&1`. Thử khôi phục từ bản chép ngoài ít nhất một lần.

### 7.5 Mạng và quản trị từ xa

- **Nguồn điện:** trong BIOS/UEFI đặt **Restore on AC Power Loss** (hoặc "After Power Loss", "AC Back") là **Power On**, để mất điện rồi có điện lại máy tự mở. Tên mục khác nhau theo hãng.
- **IP cố định trong mạng nhà:** đặt DHCP reservation cho máy ở trang quản trị router (gán IP theo địa chỉ MAC). Tunnel không cần IP cố định để chạy, nhưng bạn cần nó để SSH vào máy.
- **Dây mạng:** nối máy bằng cáp Ethernet vào router, không dùng Wi-Fi.
- **Tailscale** để quản trị từ xa mà không mở cổng SSH ra internet: cài Tailscale trên máy và trên máy của bạn, `sudo tailscale up` (Windows: đăng nhập trong ứng dụng), rồi `ssh <user>@<tên-máy-tailscale>`. Không chuyển cổng SSH trên router.

### 7.6 Log, dừng khẩn cấp, kiểm tra từ bên ngoài

**Xem log**

```bash
dc logs -f api                    # API: không có nội dung câu hỏi hay file
dc logs -f caddy
journalctl -u cloudflared -f      # Ubuntu; Windows: Event Viewer, Windows Logs, Application
dc ps                             # api và caddy phải healthy
```

**Dừng khẩn cấp** (thêm vào các cách ở mục 4)

- Cắt cả trang khỏi internet, giữ nguyên mọi thứ khác: `sudo systemctl stop cloudflared` (Windows, PowerShell Administrator: `Stop-Service cloudflared`). Người dùng thấy trang lỗi của Cloudflare.
- Chỉ cắt API: `dc stop api`. Cắt chi phí: đặt `CLAUSECHECK_MAX_DAILY_USD=0` rồi `dc up -d api`.

**Kiểm tra từ bên ngoài mạng nhà.** Tắt Wi-Fi trên điện thoại, dùng 4G:

1. Mở `https://<tên-miền>`: trang tải, có ổ khóa HTTPS, hộp thoại đồng ý hiện, "Chính sách dữ liệu" mở được.
2. Đăng nhập Google, hỏi một câu, và (nếu thử) tải một file nhỏ.
3. Mở `https://<tên-miền>/health/ready`: `{"status":"ok",...}`.
4. Hạn mức theo IP: là khách (chưa đăng nhập) hỏi tới khi bị chặn ở câu thứ 4. Xóa cookie của trang rồi hỏi lại: vẫn còn lượt cho tới khi đủ 30 câu mỗi IP mỗi ngày. Nếu một người khác dùng mạng khác bị chặn ngay ở câu đầu, API đang thấy chung một IP (thường do `CLAUSECHECK_TRUSTED_PROXY` chưa bật).
5. Từ một máy khác **trong** mạng nhà, `http://<IP-máy>:80` phải **không** mở được (cổng chỉ ở `127.0.0.1`).

## 8. Việc còn lại sau khi lên

- CSP của Caddy còn `'unsafe-eval'` trong `script-src`, vì thư viện Ajv ở giao diện dựng bộ kiểm tra bằng `new Function`. Biên dịch trước các bộ kiểm tra lúc build thì bỏ được.
- Rate limit chỉ có trong ứng dụng (theo IP và theo cookie), chưa có ở Caddy.
- Log của API ở dạng mặc định của uvicorn: có địa chỉ IP và query string của callback đăng nhập (mã dùng một lần). Không có log nào ghi câu hỏi, câu trả lời hay nội dung file.
- Hộp thoại đồng ý chỉ ghi nhận phiên bản thông báo. Khi sửa `contract/notice.py` hay trang `/data-policy`, đổi `NOTICE_VERSION` nếu nội dung thay đổi về bản chất, để mọi người được hỏi lại.

## 9. Lưu file đính kèm ở Cloudflare R2 (tùy chọn)

Mặc định file nằm trong volume Docker `attachment_files` (`CLAUSECHECK_FILE_STORE=local`). Muốn chuyển sang R2 thì làm các bước dưới, rồi đặt `CLAUSECHECK_FILE_STORE=s3`. Code chỉ biết một cổng lưu file; R2 chỉ là một endpoint S3, nên bucket nào tương thích S3 cũng dùng được.

**Việc làm trên Cloudflare (bạn làm tay):**

1. **Tạo bucket** (R2, Object Storage, *Create bucket*), không bật truy cập công khai và không gắn tên miền. Ghi tên bucket.
2. **Ghi endpoint:** `https://<account_id>.r2.cloudflarestorage.com` (Account ID ở trang R2).
3. **Tạo API token giới hạn bucket:** *Manage API tokens*, quyền **Object Read & Write**, chỉ cho bucket vừa tạo (không dùng token cho cả tài khoản). Cloudflare chỉ hiện *Secret Access Key* một lần: chép ngay *Access Key ID* và *Secret Access Key* vào `.env`.
4. **Lifecycle rule làm lưới an toàn:** trong *Settings* của bucket, thêm rule xóa object sau **2 ngày**. App tự xóa file sau 24 giờ (job dọn chạy mỗi giờ); rule này chỉ nhặt những gì app bỏ sót. Đặt 2 ngày vì rule tính theo ngày, nên không thể ngắn hơn 1 ngày, và 2 ngày vẫn khớp trang `/data-policy`. Không đặt dài hơn.
5. Điền `.env` (xem `.env.example`): `CLAUSECHECK_FILE_STORE=s3`, `CLAUSECHECK_S3_BUCKET`, `CLAUSECHECK_S3_ENDPOINT_URL`, `CLAUSECHECK_S3_ACCESS_KEY_ID`, `CLAUSECHECK_S3_SECRET_ACCESS_KEY`. Khóa chỉ nằm trong `.env`, không đưa vào repo.
6. `dc up -d api`, rồi tải thử một file lên và xem object xuất hiện dưới `users/<user_id>/...` trong bucket.

**Khi R2 lỗi:** upload trả `503 internal_error` và hoàn lại lượt dùng; file nửa chừng không để lại. Các file còn trong volume cũ không tự chuyển sang bucket (chúng đã hết hạn sau 24 giờ); volume `attachment_files` xóa được sau đó.

**Thu hồi khóa:** xóa token ở Cloudflare trước, rồi tạo token mới, sửa `.env` và `dc up -d api`.
