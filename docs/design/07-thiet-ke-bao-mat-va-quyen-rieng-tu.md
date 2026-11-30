# 07. Thiết Kế Bảo Mật, Phân Quyền RBAC & Quyền Riêng Tư

Tài liệu này tổng hợp đầy đủ các biện pháp đáp ứng **Mục 4.5 (Yêu cầu bảo mật)**, **Mục 6 (Ma trận vai trò & quyền, Mô hình các mối đe dọa chính)** và **Mục 10 (Quy định an toàn và đạo đức)**.

---

## 1. Các Nguyên Tắc Bảo Mật Áp Dụng Trong Hệ Thống

Đối chiếu trực tiếp với danh sách nguyên tắc bắt buộc trong đề bài và mã nguồn [backend/app/core/security.py](../../backend/app/core/security.py):

| Nguyên tắc bảo mật | Hiện thực trong hệ thống |
| :--- | :--- |
| **Không lưu mật khẩu văn bản thuần** | Toàn bộ mật khẩu người dùng được băm bằng thuật toán **bcrypt** kèm salt ngẫu nhiên (`get_password_hash` / `verify_password`) trước khi lưu vào cột `users.password_hash`. |
| **Xác thực API bằng Token** | Toàn bộ endpoint quản trị, giám sát, điều khiển và Camera đều yêu cầu JWT (`HS256`, thời hạn `24h`) qua header `Authorization: Bearer <token>` hoặc query `?access_token=` (cho thẻ `<img>` MJPEG stream). |
| **Kiểm tra quyền ở Backend (không chỉ ẩn UI)** | Áp dụng cặp dependency `require_roles([...])` và `ensure_device_access(device_id, current_user)` trên từng API route. Tài khoản không đủ quyền nhận ngay **`HTTP 403 Forbidden`**. |
| **Cô lập phạm vi dữ liệu theo người dùng** | `OPERATOR` chỉ được điều khiển, gắn Camera và xác nhận cảnh báo (`ACK`) trên các thiết bị có `assigned_user_id == current_user.id`. Truy cập thiết bị khác bị chặn `403`. |
| **Định danh & khóa xác thực riêng từng thiết bị** | Mỗi thiết bị khi Onboarding được cấp `device_id` duy nhất và `auth_token` riêng (`secret_tok_<24hex>`); không dùng chung một khóa bí mật cho mọi node. |
| **Không lộ bí mật lên GitHub** | Mọi khóa nhạy cảm (`SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET`, `TELEGRAM_BOT_TOKEN`, thông tin Camera) được truyền qua tệp `.env` (đã loại trừ khỏi Git); repository chỉ chứa [.env.example](../../.env.example) không có giá trị thật. |
| **Kiểm tra & làm sạch dữ liệu đầu vào** | Dùng Pydantic (`TelemetryPayload`, `DeviceCreateRequest`, `UserCreateRequest`, `ControlCommandRequest`) kiểm tra kiểu dữ liệu, độ dài chuỗi, giới hạn vật lý (`gas_ppm` 0–10000, `temperature` -40..125°C) và định dạng `http://`/`https://` cho `camera_url`. |
| **Cơ chế khóa, thu hồi & vô hiệu hóa** | Admin có thể khóa tài khoản (`is_active=false` → bị chặn `403`), chặn Admin tự khóa/tự hạ quyền/tự xóa chính mình (`400`), và thu hồi thiết bị (`DECOMMISSIONED` → chặn mọi telemetry & lệnh điều khiển). |
| **Ghi Audit Log thao tác nhạy cảm** | Hàm `write_audit_log()` ghi nhận `user_id`, `action`, `ip_address`, `created_at` vào bảng `audit_logs` cho mọi thao tác tạo/sửa/xóa user, gán thiết bị, đổi trạng thái vòng đời, gửi lệnh điều khiển và xác nhận cảnh báo. |
| **Bảo mật truyền tải (TLS/HTTPS & MQTT Auth)** | Trong môi trường Docker lab nội bộ, `mosquitto.conf` đang bật `allow_anonymous true` để thuận tiện chạy thử nghiệm và kiểm thử nhanh với phần cứng LAN; khi triển khai thực tế/production, hệ thống được cấu hình chuyển sang **Reverse Proxy Nginx HTTPS (TLS 1.3)** và bật **`password_file` + `acl_file` + MQTTS (port `8883`)** trên Mosquitto để khóa quyền publish/subscribe theo từng `device_id`. |

---

## 2. Ma Trận Vai Trò Và Quyền (RBAC Matrix)

| Nhóm chức năng / API Endpoint | `ADMIN` | `OPERATOR` (Thiết bị được gán) | `OPERATOR` (Thiết bị khác) | `VIEWER` |
| :--- | :---: | :---: | :---: | :---: |
| Đăng nhập & Xem thông tin cá nhân (`/auth/login`, `/auth/me`) | Có | Có | Có | Có |
| Xem danh sách thiết bị, trạng thái & Telemetry (`/devices`, `/telemetry`) | Có | Có | Có | Có |
| Xem lịch sử cảnh báo & lịch sử lệnh (`/alerts`, `/commands`) | Có | Có | Có | Có |
| Xem Snapshot & Live Stream Camera (`/camera/snapshot`, `/camera/stream`) | Có | Có | Có | Có |
| Gửi lệnh điều khiển còi/ngưỡng (`POST /devices/{id}/control`) | Có | Có | **Chặn (`403`)** | **Chặn (`403`)** |
| Gắn / gỡ Camera hiện trường (`PUT /devices/{id}/camera`) | Có | Có | **Chặn (`403`)** | **Chặn (`403`)** |
| Xác nhận xử lý cảnh báo (`PUT /alerts/{id}/acknowledge`) | Có | Có | **Chặn (`403`)** | **Chặn (`403`)** |
| Thử nghiệm gửi ảnh Camera lên Telegram (`POST /alerts/test-camera`) | Có | Có | Có | **Chặn (`403`)** |
| Onboarding, Provision, Đổi vòng đời & Xóa thiết bị (`POST/PUT/DELETE /devices`) | Có | **Chặn (`403`)** | **Chặn (`403`)** | **Chặn (`403`)** |
| Quản lý người dùng & Gán thiết bị (`/users/*`) | Có | **Chặn (`403`)** | **Chặn (`403`)** | **Chặn (`403`)** |
| Tra cứu nhật ký kiểm toán (`GET /audit-logs`) | Có | **Chặn (`403`)** | **Chặn (`403`)** | **Chặn (`403`)** |

---

## 3. Mô Hình Các Mối Đe Dọa Chính (STRIDE Threat Model) & Biện Pháp Kiểm Soát

![Sơ đồ mô hình mối đe dọa STRIDE và vùng tin cậy](../images/11_threat_model_dfd.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Trust Boundaries & Threat Model)</summary>

```mermaid
flowchart LR
    subgraph TB1["TB1: Physical / Edge Zone"]
        ESP["ESP32-S3 Node<br/>(NVS auth_token)"]
    end
    subgraph TB2["TB2: Local Network / Messaging"]
        BRK["Mosquitto Broker (:1883)"]
        CAM["IP Camera (:8081)"]
    end
    subgraph TB3["TB3: Docker Backend Zone"]
        API["FastAPI + MQTTWorker + RuleEngine"]
        FE["Nginx React Frontend (:3000)"]
    end
    subgraph TB4["TB4: Cloud & User Zone"]
        DB[("Supabase PostgreSQL")]
        TG["Telegram Bot API"]
        USR["Admin / Operator / Viewer"]
    end

    ESP <-->|"T1: Spoofing"| BRK
    BRK <-->|"T2: Tampering"| API
    API <-->|"T3: Repudiation / T4: Secrets"| DB
    CAM -->|"T4: Camera Leak"| API
    API -->|"T5: Alert DoS"| TG
    USR <-->|"T6: Privilege Escalation"| FE
    FE <--> API
```

</details>

### 3.1. Bảng phân tích chi tiết các mối đe dọa STRIDE

| Mã | Nhóm STRIDE | Mối đe dọa & Kịch bản tấn công | Mức rủi ro | Biện pháp kiểm soát đã triển khai | Kiểm chứng tự động (`tests/test_security.py`) |
| :-: | :--- | :--- | :---: | :--- | :--- |
| **T1** | **Spoofing** (Giả mạo) | Thiết bị lạ, thiết bị đã thu hồi (`DECOMMISSIONED`) gửi telemetry giả hoặc kẻ xấu dùng token hết hạn/giả mạo gọi API. | Cao | Kiểm tra tồn tại và trạng thái `DECOMMISSIONED` trong DB trước khi nhận telemetry; JWT HS256 có hạn `exp`; cấp `auth_token` riêng cho từng node. | `test_sec_03`, `test_sec_04` |
| **T2** | **Tampering** (Sửa đổi dữ liệu) | Gửi gói MQTT JSON lỗi, giá trị âm/vượt dải (`gas_ppm = -50`, `temperature = 999°C`) hoặc action điều khiển không hợp lệ. | Trung bình | Kiểm tra chặt chẽ bằng Pydantic `TelemetryPayload` & `ControlCommandRequest`; từ chối `422` qua REST và drop an toàn trên `MQTTWorker`. | `test_sec_05` |
| **T3** | **Repudiation** (Chối bỏ hành vi) | Người dùng thực hiện xóa thiết bị, đổi vai trò hoặc tắt còi rồi chối bỏ trách nhiệm. | Trung bình | Tự động ghi `audit_logs` (`user_id`, `action`, `ip_address`, `created_at`) lưu vết bất biến cho mọi hành động quan trọng. | `test_sec_06` |
| **T4** | **Information Disclosure** (Lộ lọt thông tin) | Lộ mật khẩu DB, lộ bí mật trên GitHub, hoặc người lạ xem lén luồng Camera nội bộ. | Cao | Băm mật khẩu `bcrypt`; `.env` bị gitignore; Camera phải đi qua proxy Backend có xác thực JWT (`snapshot` / `stream`). | `test_sec_04`, kiểm tra repo |
| **T5** | **Denial of Service** (Từ chối dịch vụ) | Bão cảnh báo khi cảm biến vượt ngưỡng liên tục 1s/lần hoặc mất mạng làm tê liệt báo cháy. | Cao | `FireRuleEngine` giới hạn **Cooldown 60s**, `ThreadPoolExecutor(4)` xử lý song song `50+` node, và `ESP32-S3` hú còi biên độc lập không cần mạng. | `tests/benchmark_nfr.py` |
| **T6** | **Elevation of Privilege** (Leo thang đặc quyền) | `VIEWER` gọi thẳng API điều khiển; `OPERATOR` gửi lệnh sang thiết bị của người khác; Admin tự khóa/hạ quyền chính mình. | Rất cao | Thực thi `require_roles()` + `ensure_device_access()` ở Backend (`403 Forbidden`); khóa thao tác tự hủy của Admin (`400 Bad Request`). | `test_sec_01`, `test_sec_02`, `test_sec_06` |

---

## 4. Dữ Liệu Cá Nhân, Quyền Riêng Tư, An Toàn & Đạo Đức (Mục 10 Đề Bài)

### 4.1. Bảo vệ dữ liệu cá nhân và quyền riêng tư
- **Dữ liệu cá nhân thu thập ở mức tối thiểu:** Hệ thống chỉ lưu `username`, `email`, `full_name` (trong bảng `users` phục vụ đăng nhập/phân công trách nhiệm) và `ip_address` (trong `audit_logs` phục vụ truy vết an ninh); không thu thập dữ liệu sinh trắc học, vị trí GPS cá nhân hay thông tin nhạy cảm ngoài phạm vi đồ án.
- **Bảo vệ quyền riêng tư hình ảnh Camera:** Endpoint stream/snapshot Camera không mở trực tiếp ra Internet; mọi truy cập đều đi qua Backend proxy có kiểm tra JWT. Tính năng chụp ảnh tự động gửi Telegram chỉ kích hoạt khi có sự kiện vượt ngưỡng cảnh báo cháy (hoặc khi `ADMIN`/`OPERATOR` bấm kiểm thử chủ động).

### 4.2. An toàn, đạo đức & công khai mã nguồn bên thứ ba
- **An toàn điện:** Toàn bộ phần cứng sử dụng nguồn DC `5V / 3.3V` qua adapter USB cách ly, không đấu nối điện lưới `220V AC`.
- **Công khai thư viện mã nguồn mở:**
  - *Firmware:* Arduino Core for ESP32, `DHTesp`, `PubSubClient`, `ArduinoJson`.
  - *Backend & Kiểm thử:* `FastAPI`, `Uvicorn`, `Pydantic`, `Supabase Python`, `paho-mqtt`, `httpx`, `bcrypt`, `PyJWT`, `pytest`.
  - *Frontend:* `React`, `React Router`, `Recharts`, `Tailwind CSS`, `Lucide Icons`, `Axios`, `Vite`.
