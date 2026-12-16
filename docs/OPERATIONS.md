# Vận hành từ xa qua SSH

Các lệnh để xem, cập nhật và sửa lỗi một máy Windows đang chạy ClauseCheck sau Cloudflare Tunnel (xem [DEPLOY](DEPLOY.md) mục 7), từ một máy khác qua SSH trong mạng Tailscale. Đây không phải tư vấn pháp lý.

Các lệnh dưới đây là PowerShell 5.1 trên Windows 10 và Docker Desktop. Chúng chưa được chạy thử từng lệnh trên máy thật. Đã chạy thử: các lệnh kiểm tra trạng thái, `up -d --build` và lệnh backup ở mục 8 (bản dump có đầu `PGDMP`).

## 1. Vào máy

```powershell
ssh <user>@<ip-tailscale>        # chạy trên máy điều khiển
powershell                       # nếu shell mặc định của SSH là CMD
cd <thư-mục-repo>
function dc { docker compose --env-file .env -f deploy/docker-compose.yml @args }
```

Hàm `dc` chỉ sống trong phiên hiện tại; thêm nó vào `$PROFILE` nếu muốn giữ.

Đặt PowerShell làm shell mặc định của SSH (PowerShell chạy bằng Administrator, làm một lần):

```powershell
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell `
  -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -PropertyType String -Force
```

## 2. Xem trạng thái

```powershell
dc ps                                            # container nào chạy, healthy chưa
curl.exe -s http://localhost/health/ready        # từ chính máy
curl.exe -s https://<tên-miền>/health/ready      # từ ngoài vào, qua tunnel
Get-Service cloudflared,sshd,Tailscale           # các dịch vụ nền
git status -sb                                   # nhánh hiện tại, file đã sửa
git log --oneline -10
```

`/health/ready` phải trả `{"status":"ok","checks":{"postgres":"ok","qdrant":"ok"}}`.

## 3. Xem log

```powershell
dc logs --tail 100 api
dc logs -f api                                   # theo dõi trực tiếp, Ctrl+C để thoát
dc logs --since 10m api
dc logs --tail 50 caddy
Get-WinEvent -FilterHashtable @{LogName='Application';ProviderName='Cloudflared'} -MaxEvents 10
```

Log của API không ghi câu hỏi, câu trả lời hay nội dung file (xem [DEPLOY](DEPLOY.md) mục 8).

## 4. Lấy mã mới và deploy

```powershell
git status --short                               # phải sạch trước khi pull
git pull --ff-only                               # từ chối nếu cần merge
git log --oneline -5
dc up -d --build
dc ps
curl.exe -s http://localhost/health/ready
```

- Sửa `.env` thì chạy `dc up -d` (hoặc `dc up -d api`). `dc restart` **không** đọc lại `.env`.
- Đổi embedder hoặc luật thì nạp lại Qdrant: `dc --profile index run --rm index`.
- Sau khi deploy giao diện mới, trình duyệt có thể còn giữ bản cũ: tải lại bằng Ctrl+Shift+R. Cloudflare cũng giữ bản của các file tĩnh như `favicon.ico`; xóa ở Caching, Purge Cache nếu cần.

**Build qua SSH.** Docker trên máy demo lưu đăng nhập trong Windows Credential Manager (`credsStore: desktop`), mà phiên SSH không mở được, nên `dc build` và `dc up -d --build` lỗi `A specified logon session does not exist`. Build ở màn hình máy hoặc Remote Desktop, hoặc trỏ phiên SSH tới một cấu hình Docker riêng (đã tạo ở `C:\Users\bro\ops\docker-config`, cách này chưa được xác nhận bằng một lần build qua SSH):

```powershell
$env:DOCKER_CONFIG = 'C:\Users\bro\ops\docker-config'   # config.json: {"auths":{"none.invalid":{}}}
```

**Watchdog.** Tác vụ `ClauseCheck Watchdog` chạy mỗi 5 phút và chạy `up -d` khi health lỗi. Tắt trước khi deploy, và bật lại dù thành công hay không:

```powershell
Disable-ScheduledTask -TaskName 'ClauseCheck Watchdog'
Enable-ScheduledTask -TaskName 'ClauseCheck Watchdog'
```

**Giữ đường lùi.** Trước khi build: `docker tag clausecheck-api:latest clausecheck-api:pre-<commit>` (làm tương tự với `web`), dump Postgres (mục 8). Sau đó `dc build api web`, rồi `dc up -d --no-build`.

## 5. Xem mã

```powershell
Get-Content apps\api\app\main.py -TotalCount 60
Select-String -Path apps\api\app\*.py -Pattern "consent" -Recurse
git diff HEAD~1 --stat                           # commit cuối đổi những file nào
git show --stat HEAD
git diff HEAD~3 HEAD -- deploy/
```

## 6. Sửa cấu hình

```powershell
(Get-Content .env) -replace '^SITE_ADDRESS=.*','SITE_ADDRESS=:80' | Set-Content .env
Select-String -Path .env -Pattern '^(SITE_ADDRESS|CLAUSECHECK_ALLOWED_ORIGINS|PUBLISH_ADDRESS)='
```

Đừng in cả `.env` ra màn hình: nó có khóa. Chỉ lọc những dòng không nhạy cảm. Để kiểm tra một khóa đã được điền chưa mà không lộ giá trị, đọc độ dài của nó thay vì chính nó.

## 7. Xử lý sự cố

```powershell
dc restart api                                   # không đọc lại .env
dc up -d --force-recreate api                    # tạo lại container, có đọc lại .env
dc stop api                                      # dừng khẩn cấp: chặn mọi lệnh gọi API
dc start api
Restart-Service cloudflared                      # PowerShell chạy bằng Administrator
Stop-Service cloudflared                         # cắt cả trang khỏi internet
docker system df                                 # Docker chiếm bao nhiêu ổ đĩa
docker system prune -f                           # dọn image và container không dùng
```

**Không** chạy `docker volume prune` hay `dc down -v`: hai lệnh đó xóa volume, tức là mất dữ liệu Postgres và chỉ mục Qdrant.

Các cách dừng khác (hạ trần chi phí về 0) ở [DEPLOY](DEPLOY.md) mục 4.

## 8. Backup nhanh Postgres

Cách đầy đủ, có lịch và chép ra ngoài máy, ở [DEPLOY](DEPLOY.md) mục 5 và 7.4. Để làm một bản ngay:

```powershell
mkdir backups -Force | Out-Null
cmd /c "docker compose --env-file .env -f deploy/docker-compose.yml exec -T postgres sh -c ""pg_dump -U \""`$POSTGRES_USER\"" -d \""`$POSTGRES_DB\"" -Fc"" > backups\clausecheck-manual.dump"
```

Phải qua `cmd /c`: trong PowerShell 5.1, toán tử `>` ghi file dạng UTF-16 và làm hỏng bản dump nhị phân. Dấu ngoặc rất dễ gõ sai; cách ít lỗi hơn là chạy script ở [DEPLOY](DEPLOY.md) mục 7.4 trong WSL. File dump chứa nội dung hội thoại: giữ riêng tư. Thư mục `backups/` chưa nằm trong `.gitignore`, nên đừng `git add .` khi nó còn file.

## 9. Nên và không nên

- Làm việc trên nhánh feature rồi mở PR; không push thẳng `main`. `git pull` ở mục 4 chỉ để lấy mã về deploy.
- Không commit `.env`, `backups/` hay bất kỳ file nào trong `private/`.
- Trước khi deploy, chạy `git status --short`. Có thay đổi lạ thì dừng lại. Nếu `git pull` xung đột vì thay đổi chưa commit, dùng `git stash`.
- Chỉ mở SSH cho dải Tailscale (`100.64.0.0/10`). Rule tường lửa `OpenSSH SSH Server (sshd)` do Windows tự tạo cho mọi địa chỉ; tắt nó, giữ rule giới hạn theo Tailscale.
- Nên dùng khóa SSH thay mật khẩu: tạo khóa bằng `ssh-keygen -t ed25519` trên máy điều khiển, đặt khóa công khai vào `C:\ProgramData\ssh\administrators_authorized_keys` (tài khoản quản trị) hoặc `~\.ssh\authorized_keys`, rồi đặt `PasswordAuthentication no` trong `C:\ProgramData\ssh\sshd_config`.

## 10. Làm việc lâu

- **VS Code từ xa:** extension *Remote - SSH*, kết nối tới `<user>@<ip-tailscale>`, sửa và xem file như trên máy mình.
- **Máy không ngủ khi cắm điện** (PowerShell Administrator): `powercfg /change standby-timeout-ac 0` và `powercfg /change hibernate-timeout-ac 0`. Docker Desktop chỉ chạy khi có người đăng nhập: khóa màn hình bằng Win+L, đừng Sign out hay Shut down.
- **Tailscale:** tắt hết hạn khóa (*Disable key expiry*) cho máy này trong trang quản trị, nếu không nó tự rớt khỏi mạng sau khoảng 180 ngày.
