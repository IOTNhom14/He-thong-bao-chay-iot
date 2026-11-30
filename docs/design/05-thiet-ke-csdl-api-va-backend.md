# 05. Thiết Kế Cơ Sở Dữ Liệu, Vòng Đời Thiết Bị, Backend & REST API

Tài liệu này trình bày chi tiết **Mục 4.4 (Backend và hệ thống thông tin quản lý)** cùng **3 mô hình thiết kế bắt buộc trong Mục 6 (Mô hình dữ liệu ERD, Mô tả API, Mô hình trạng thái vòng đời thiết bị)**, đồng bộ 100% với [database/schema.sql](../../database/schema.sql) và các module trong [backend/app/](../../backend/app).

---

## 1. Mô Hình Dữ Liệu Quan Hệ (ERD) & Từ Điển Dữ Liệu

Cơ sở dữ liệu sử dụng **PostgreSQL (Supabase)** với 6 bảng quan hệ chính, hỗ trợ ràng buộc toàn vẹn khóa ngoại, Index tối ưu truy vấn chuỗi thời gian và Trigger tự đồng bộ tài khoản.

![Sơ đồ ERD cơ sở dữ liệu PostgreSQL](../images/06_erd_database_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Database ERD)</summary>

```mermaid
erDiagram
    users ||--o{ devices : "assigned_user_id (SET NULL)"
    users ||--o{ alerts : "acknowledged_by (SET NULL)"
    users ||--o{ command_logs : "initiated_by (SET NULL)"
    devices ||--o{ telemetry : "device_id (CASCADE)"
    devices ||--o{ alerts : "device_id (CASCADE)"
    devices ||--o{ command_logs : "device_id (CASCADE)"

    users {
        UUID id PK
        VARCHAR username UK
        VARCHAR email UK
        VARCHAR password_hash
        VARCHAR full_name
        VARCHAR role
        BOOLEAN is_active
        INTEGER failed_attempts
        TIMESTAMPTZ locked_until
        TIMESTAMPTZ created_at
    }
    devices {
        VARCHAR device_id PK
        VARCHAR name
        VARCHAR location
        VARCHAR auth_token
        VARCHAR status
        DOUBLE smoke_threshold
        DOUBLE temp_threshold
        VARCHAR camera_url
        VARCHAR firmware_version
        UUID assigned_user_id FK
        TIMESTAMPTZ last_seen
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }
    telemetry {
        BIGSERIAL id PK
        VARCHAR device_id FK
        DOUBLE gas_ppm
        DOUBLE temperature
        DOUBLE humidity
        BOOLEAN flame_detected
        BOOLEAN local_alarm
        BOOLEAN is_muted
        TIMESTAMPTZ timestamp
        TIMESTAMPTZ recorded_at
    }
    alerts {
        BIGSERIAL id PK
        VARCHAR device_id FK
        VARCHAR alert_type
        DOUBLE trigger_value
        DOUBLE threshold_value
        VARCHAR status
        UUID acknowledged_by FK
        TIMESTAMPTZ triggered_at
        TIMESTAMPTZ resolved_at
    }
    command_logs {
        BIGSERIAL id PK
        VARCHAR device_id FK
        VARCHAR action
        JSONB parameters
        VARCHAR status
        TEXT ack_message
        TIMESTAMPTZ ack_at
        UUID initiated_by FK
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }
    audit_logs {
        BIGSERIAL id PK
        VARCHAR user_id
        VARCHAR action
        VARCHAR ip_address
        TIMESTAMPTZ created_at
    }
```

</details>

### 1.1. Chi tiết 6 bảng dữ liệu (`database/schema.sql`)

| Bảng | Mục đích | Khóa chính & Ràng buộc nổi bật | Index & Trigger liên quan |
| :--- | :--- | :--- | :--- |
| **`users`** | Lưu tài khoản, mật khẩu băm `bcrypt` và vai trò RBAC. | `id (UUID PK)`, `username (UNIQUE)`, `email (UNIQUE)`, `role IN ('ADMIN','OPERATOR','VIEWER')`. | Trigger `on_auth_user_created` gọi `handle_new_user()` đồng bộ từ `auth.users` sang `public.users`. |
| **`devices`** | Lưu danh mục thiết bị IoT, token riêng, ngưỡng cảnh báo, camera URL và vòng đời. | `device_id (VARCHAR PK)`, `assigned_user_id -> users(id) ON DELETE SET NULL`, `status IN ('REGISTERED','PROVISIONED','ACTIVE','OFFLINE','MAINTENANCE','DECOMMISSIONED')`. | Ghi nhận `last_seen`, `firmware_version`, `smoke_threshold`, `temp_threshold`. |
| **`telemetry`** | Lưu dữ liệu chuỗi thời gian cảm biến gửi từ ESP32. | `id (BIGSERIAL PK)`, `device_id -> devices(device_id) ON DELETE CASCADE`. | `idx_telemetry_device_time (device_id, timestamp DESC)` và `idx_telemetry_device_recorded_at (device_id, recorded_at DESC)`. |
| **`alerts`** | Lưu sự kiện cảnh báo cháy/khói/nhiệt/offline và người xác nhận xử lý. | `id (BIGSERIAL PK)`, `device_id -> devices(device_id) ON DELETE CASCADE`, `acknowledged_by -> users(id)`, `alert_type IN ('FIRE_EMERGENCY','SMOKE_WARNING','HIGH_TEMP_WARNING','DEVICE_OFFLINE')`, `status IN ('TRIGGERED','ACKNOWLEDGED','RESOLVED')`. | `idx_alerts_triggered_at (triggered_at DESC)`. |
| **`command_logs`** | Lưu lịch sử lệnh điều khiển từ xa và phản hồi ACK từ thiết bị. | `id (BIGSERIAL PK)`, `device_id -> devices(device_id) ON DELETE CASCADE`, `parameters (JSONB)`, `status IN ('SENT','ACKNOWLEDGED','FAILED','TIMEOUT')`, `initiated_by -> users(id)`. | `idx_command_logs_device_time (device_id, created_at DESC)`. |
| **`audit_logs`** | Nhật ký kiểm toán các thao tác quản trị & điều khiển nhạy cảm. | `id (BIGSERIAL PK)`, `user_id (VARCHAR)` (không khóa ngoại cứng để giữ nguyên lịch sử kể cả khi xóa user), `ip_address`. | `idx_audit_logs_created_at (created_at DESC)`. |

---

## 2. Kiến Trúc Backend FastAPI & Dịch Vụ Xử Lý

Mã nguồn Backend nằm tại [backend/app/](../../backend/app) và được tổ chức theo mô hình phân tầng rõ ràng:
- **`main.py`:** Khởi tạo ứng dụng FastAPI (`/api/v1`), cấu hình CORS và gắn vòng đời (`lifespan`) tự động `mqtt_worker.start()` khi bật server và `mqtt_worker.stop()` khi tắt.
- **`core/` (`config.py`, `database.py`, `security.py`):** Đọc biến môi trường qua `pydantic-settings`, kết nối Supabase client và cung cấp các dependency bảo mật (`get_current_user`, `get_current_user_query`, `require_roles`, `ensure_device_access`, `write_audit_log`).
- **`mqtt/worker.py` (`MQTTWorker`):** Chạy `paho-mqtt` `loop_start()` ở background; khi nhận bản tin ở `on_message()`, đẩy vào `ThreadPoolExecutor(max_workers=4, thread_name_prefix="mqtt-message")` để giải phóng ngay luồng I/O mạng MQTT, tránh nghẽn khi nhiều thiết bị gửi đồng thời.
- **`services/rule_engine.py` (`FireRuleEngine`):** Đánh giá dữ liệu cảm biến theo **3 mức cảnh báo ưu tiên**:
  1. `FIRE_EMERGENCY`: `flame_detected == True` **HOẶC** (`gas_ppm >= smoke_threshold` **VÀ** `temperature >= temp_threshold`).
  2. `SMOKE_WARNING`: `gas_ppm >= smoke_threshold`.
  3. `HIGH_TEMP_WARNING`: `temperature >= temp_threshold`.
  - Áp dụng **Cooldown `60` giây** (`ALERT_COOLDOWN_SEC`) cho mỗi `device_id` để chống spam DB và Telegram.
- **`services/notification.py`:** Chạy trên `threading.Thread(..., daemon=True)` để không chặn luồng `MQTTWorker`. Tự động nhận diện nguồn Camera (ảnh tĩnh `image/*` hoặc cắt 1 frame JPEG đầu tiên giữa marker `\xff\xd8` ... `\xff\xd9` từ stream `MJPEG`), gửi qua Telegram `sendPhoto`, tự fallback sang `sendMessage` nếu mất Camera hoặc ghi log `[NOTIFICATION MOCK]` nếu chưa cấu hình Bot Token.

---

## 3. Quản Lý Vòng Đời Thiết Bị (10 Bước & State Machine Diagram)

### 3.1. Mô hình trạng thái vòng đời thiết bị

![Sơ đồ trạng thái vòng đời thiết bị](../images/10_device_lifecycle_state_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Device Lifecycle State Machine)</summary>

```mermaid
stateDiagram-v2
    [*] --> REGISTERED : Admin POST /devices
    REGISTERED --> PROVISIONED : POST /provision (PROVISION_DEVICE)
    REGISTERED --> ACTIVE : First Telemetry / Status ONLINE
    PROVISIONED --> ACTIVE : First Telemetry / Status ONLINE
    ACTIVE --> OFFLINE : Broker LWT OFFLINE
    OFFLINE --> ACTIVE : Reconnect ONLINE / Telemetry
    ACTIVE --> MAINTENANCE : PUT /status -> MAINTENANCE
    OFFLINE --> MAINTENANCE : PUT /status -> MAINTENANCE
    MAINTENANCE --> ACTIVE : PUT /status -> ACTIVE
    REGISTERED --> DECOMMISSIONED : Admin Revoke
    PROVISIONED --> DECOMMISSIONED : Admin Revoke
    ACTIVE --> DECOMMISSIONED : Admin Revoke
    OFFLINE --> DECOMMISSIONED : Admin Revoke
    MAINTENANCE --> DECOMMISSIONED : Admin Revoke
    DECOMMISSIONED --> [*] : DELETE /devices/{id} (409 if not DECOMMISSIONED)
```

</details>

### 3.2. Đối chiếu đầy đủ 10 bước quản lý vòng đời thiết bị (Mục 4.4.b Đề bài)

| Bước | Yêu cầu trong đề bài | Cơ chế triển khai thực tế |
| :-: | :--- | :--- |
| 1 | Đăng ký hoặc onboarding thiết bị | `POST /api/v1/devices` (Admin) tạo bản ghi trạng thái `REGISTERED`; phía phần cứng có Wi-Fi Captive Portal (`192.168.4.1`). |
| 2 | Cấp mã định danh và thông tin xác thực | Backend tự sinh `auth_token` riêng dạng `secret_tok_<24hex>` và hỗ trợ cấp phát xuống node qua `POST /devices/{id}/provision` (`PROVISION_DEVICE`). |
| 3 | Gán thiết bị cho người dùng, vị trí, khu vực | Lưu `location` trên `devices` và phân công cho `OPERATOR` qua `assigned_user_id` hoặc `POST /users/{id}/devices`. |
| 4 | Kích hoạt thiết bị | Tự động chuyển `ACTIVE` khi node gửi trạng thái `ONLINE`/telemetry đầu tiên hoặc Admin bật qua `PUT /devices/{id}/status`. |
| 5 | Cấu hình tham số hoạt động từ xa | Cập nhật `smoke_threshold`, `temp_threshold` (`UPDATE_THRESHOLD`) ghi xuống Flash NVS của ESP32 và gán `camera_url` riêng (`PUT /devices/{id}/camera`). |
| 6 | Theo dõi trạng thái online/offline | Theo dõi `last_seen`, bản tin `status` (`Retain`) và cảnh báo tức thì qua **LWT (`DEVICE_OFFLINE`)**. |
| 7 | Theo dõi phiên bản phần cứng và firmware | Lưu trường `firmware_version` (mặc định `v1.0.0`) cập nhật tự động từ bản tin `StatusPayload` của ESP32. |
| 8 | Ghi nhận lỗi hoặc trạng thái bảo trì | Chuyển sang `MAINTENANCE` qua API hoặc nút toggle tại Captive Portal; ESP32 nháy LED `2s`, ngắt còi & ngừng đẩy telemetry trong lúc bảo trì. |
| 9 | Tạm khóa hoặc thu hồi quyền kết nối | Chuyển sang `DECOMMISSIONED` qua `PUT /devices/{id}/status`; Backend gửi `SET_LIFECYCLE (DECOMMISSIONED)`, chặn mọi telemetry kế tiếp và chặn API điều khiển (`400`). |
| 10 | Ngừng sử dụng hoặc decommission thiết bị | `DELETE /api/v1/devices/{id}` chỉ cho phép xóa liên kết thiết bị khi `status == DECOMMISSIONED` (nếu chưa thu hồi trả về `409 Conflict`). |

---

## 4. Đặc Tả Đầy Đủ REST API (`/api/v1`)

Toàn bộ API được mount dưới prefix `/api/v1` ([backend/app/api/v1/api.py](../../backend/app/api/v1/api.py)) và tự động cung cấp giao diện tương tác Swagger UI tại `http://localhost:8000/docs`.

### 4.1. Bảng tổng hợp 26 Endpoints

| Nhóm | Method & Path | Quyền RBAC | HTTP Code | Chức năng |
| :--- | :--- | :--- | :---: | :--- |
| **Health** | `GET /api/v1/health` | Công khai | `200` | Kiểm tra trạng thái sống của Backend (`fire-alarm-backend`). |
| **Auth** | `POST /api/v1/auth/login` | Công khai | `200`, `400`, `401`, `403` | Đăng nhập bằng `username` hoặc `email` + `password`, trả về JWT token. |
| **Auth** | `GET /api/v1/auth/me` | Mọi user có JWT | `200`, `401`, `403` | Lấy thông tin người dùng hiện tại từ JWT. |
| **Users** | `GET /api/v1/users` | `ADMIN` | `200`, `403` | Lấy danh sách toàn bộ tài khoản kèm danh sách thiết bị được gán. |
| **Users** | `POST /api/v1/users` | `ADMIN` | `201`, `400`, `403` | Tạo người dùng mới (`password_hash` bằng `bcrypt`) + ghi `audit_logs`. |
| **Users** | `GET /api/v1/users/{user_id}` | `ADMIN` | `200`, `404` | Xem chi tiết một tài khoản và các thiết bị được phân công. |
| **Users** | `PATCH /api/v1/users/{user_id}/role` | `ADMIN` | `200`, `400`, `404` | Đổi vai trò người dùng (chặn Admin tự hạ quyền chính mình). |
| **Users** | `PATCH /api/v1/users/{user_id}/status` | `ADMIN` | `200`, `400`, `404` | Khóa hoặc mở khóa tài khoản (`is_active`), chặn Admin tự khóa mình. |
| **Users** | `DELETE /api/v1/users/{user_id}` | `ADMIN` | `200`, `400` | Xóa người dùng và gỡ liên kết `assigned_user_id` (chặn tự xóa mình). |
| **Users** | `POST /api/v1/users/{user_id}/devices` | `ADMIN` | `200`, `403` | Phân công một thiết bị (`device_id`) cho `OPERATOR`. |
| **Users** | `DELETE /api/v1/users/{user_id}/devices/{device_id}` | `ADMIN` | `200`, `403` | Hủy phân công thiết bị khỏi người dùng. |
| **Devices** | `GET /api/v1/devices` | `ADMIN`, `OPERATOR`, `VIEWER` | `200` | Danh sách thiết bị kèm chỉ số telemetry mới nhất (`latest_temp`, `latest_gas`, `latest_alarm`, ...). |
| **Devices** | `POST /api/v1/devices` | `ADMIN` | `201`, `400`, `503` | Onboarding thiết bị mới (`REGISTERED`), sinh `auth_token`, tùy chọn provision từ node nguồn. |
| **Devices** | `PUT /api/v1/devices/{device_id}/status` | `ADMIN` | `200`, `404` | Chuyển trạng thái vòng đời (`ACTIVE`, `MAINTENANCE`, `DECOMMISSIONED`, ...) & gửi lệnh MQTT. |
| **Devices** | `POST /api/v1/devices/{device_id}/provision` | `ADMIN` | `200`, `400`, `404` | Cấp phát lại `device_id` & `auth_token` từ một ESP32 nguồn đang kết nối. |
| **Devices** | `DELETE /api/v1/devices/{device_id}` | `ADMIN` | `200`, `404`, `409` | Xóa liên kết thiết bị (chỉ hợp lệ khi đã `DECOMMISSIONED`, ngược lại trả `409`). |
| **Camera** | `PUT /api/v1/devices/{device_id}/camera` | `ADMIN`, `OPERATOR` (được gán) | `200`, `403`, `422` | Gán hoặc gỡ URL Camera hiện trường (chỉ nhận `http://` hoặc `https://`). |
| **Camera** | `GET /api/v1/devices/{device_id}/camera/snapshot` | Mọi user có JWT | `200`, `404`, `502` | Proxy lấy 1 ảnh JPEG tĩnh từ Camera gắn với thiết bị. |
| **Camera** | `GET /api/v1/devices/{device_id}/camera/stream` | Mọi user có JWT (`?access_token=`) | `200`, `404`, `502` | Proxy luồng live video `MJPEG` (`multipart/x-mixed-replace`) bảo vệ qua JWT query. |
| **Telemetry** | `GET /api/v1/devices/{device_id}/telemetry` | Mọi user có JWT | `200` | Truy vấn `limit` (mặc định `50`) bản ghi cảm biến gần nhất theo chiều thời gian tăng dần. |
| **Control** | `GET /api/v1/devices/{device_id}/commands` | `ADMIN`, `OPERATOR`, `VIEWER` | `200` | Lấy 50 lệnh điều khiển gần nhất kèm trạng thái `ACK`. |
| **Control** | `POST /api/v1/devices/{device_id}/control` | `ADMIN`, `OPERATOR` (được gán) | `202`, `400`, `403`, `422`, `503` | Gửi lệnh `MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD` xuống ESP32 qua MQTT. |
| **Alerts** | `GET /api/v1/alerts` | Mọi user có JWT | `200` | Lấy danh sách `limit` (mặc định `50`) cảnh báo mới nhất. |
| **Alerts** | `PUT /api/v1/alerts/{alert_id}/acknowledge` | `ADMIN`, `OPERATOR` (được gán) | `200`, `403`, `404` | Xác nhận đã xử lý cảnh báo (`ACKNOWLEDGED`). |
| **Alerts** | `POST /api/v1/alerts/test-camera` | `ADMIN`, `OPERATOR` | `200`, `502` | Chụp thử 1 ảnh từ Camera mặc định và gửi test qua Telegram Bot. |
| **Audit** | `GET /api/v1/audit-logs` | `ADMIN` | `200`, `403` | Tra cứu nhật ký kiểm toán hỗ trợ lọc `action`, `username`, `from`, `to`, `limit`, `offset`. |

### 4.2. Ví dụ Request / Response chuẩn

**Gửi lệnh điều khiển (`POST /api/v1/devices/ESP32_FIRE_001/control`):**
```json
// Request Body
{
  "action": "UPDATE_THRESHOLD",
  "params": { "smoke_threshold": 380.0, "temp_threshold": 50.0 }
}

// Response (202 Accepted)
{
  "message": "Đã gửi lệnh điều khiển xuống thiết bị thành công",
  "command_id": "cmd_42",
  "status": "SENT"
}
```
