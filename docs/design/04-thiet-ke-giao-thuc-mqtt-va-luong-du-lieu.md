# 04. Thiết Kế Giao Thức MQTT & Luồng Dữ Liệu Đầu Cuối

Tài liệu này trình bày chi tiết **Mục 4.3 (Kết nối và giao thức)** cùng **3 Sequence Diagrams** thuộc **Mục 6 (Cấu trúc topic/payload MQTT & Sequence diagram cho các quy trình quan trọng)**, đồng bộ với [firmware/src/main.cpp](../../firmware/src/main.cpp), [backend/app/mqtt/worker.py](../../backend/app/mqtt/worker.py) và [backend/app/schemas/mqtt.py](../../backend/app/schemas/mqtt.py).

---

## 1. Phân Tích Lựa Chọn Giao Thức Truyền Thông

Hệ thống sử dụng **kiến trúc hai giao thức bổ trợ**:
1. **MQTT (qua Eclipse Mosquitto 2.0, Port `1883`) cho tầng Thiết bị ↔ Backend:**
   - **Nhẹ & tối ưu cho vi điều khiển:** Header tối thiểu `2 bytes`, giữ kết nối TCP dài hạn (`keepalive = 60s`), phù hợp đẩy dữ liệu cảm biến `1 giây/lần` mà không tốn chi phí bắt tay HTTP lặp lại.
   - **Pub/Sub hai chiều thời gian thực:** Backend có thể đẩy lệnh điều khiển (`MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD`, `SET_LIFECYCLE`, `PROVISION_DEVICE`) xuống ngay `ESP32-S3` mà thiết bị không cần mở HTTP server công khai hay polling.
   - **Cơ chế LWT (Last Will and Testament) & Retain:** Broker tự động phát hiện thiết bị mất điện/đứt Wi-Fi đột ngột để báo `OFFLINE`.
2. **HTTP/REST JSON (Port `8000` / proxy qua Nginx `3000`) cho tầng Frontend ↔ Backend:**
   - Giao tiếp stateless chuẩn Web, dễ xác thực bằng `Authorization: Bearer <JWT>`, áp dụng RBAC từng endpoint và tự động sinh tài liệu OpenAPI (`/docs`).

---

## 2. Cấu Trúc 4 MQTT Topics & Quy Ước Định Danh

Mỗi node thiết bị mang mã định danh duy nhất (`device_id`, ví dụ `ESP32_FIRE_001`, `ESP32_FIRE_002`). Backend đăng ký wildcard `+` trên 3 kênh nhận và phát trực tiếp vào kênh lệnh của từng thiết bị:

| Luồng bản tin | Cấu trúc Topic | Chiều truyền | QoS | Retain | Mô tả |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Telemetry cảm biến** | `fire_alert/devices/{device_id}/telemetry` | ESP32 → Broker → Backend | `0` (ESP32) / `1` (Sub) | `false` | Gửi dữ liệu cảm biến định kỳ `1 giây/lần` khi thiết bị ở trạng thái `ACTIVE`. |
| **Trạng thái & LWT** | `fire_alert/devices/{device_id}/status` | ESP32 / Broker LWT → Backend | `1` | `true` | Thông báo `ONLINE`, `MAINTENANCE`, hoặc `OFFLINE` (do Broker tự phát qua LWT). |
| **Lệnh điều khiển** | `fire_alert/devices/{device_id}/commands` | Backend → Broker → ESP32 | `1` | `false` | Gửi lệnh điều khiển còi, đổi ngưỡng, provision hoặc chuyển vòng đời xuống ESP32. |
| **Phản hồi thực thi** | `fire_alert/devices/{device_id}/ack` | ESP32 → Broker → Backend | `0` (ESP32) / `1` (Sub) | `false` | Thiết bị xác nhận kết quả thực thi lệnh (`SUCCESS` / `FAILED`) kèm `command_id`. |

---

## 3. Đặc Tả Bản Tin, Định Dạng Dữ Liệu, Timestamp & Đơn Vị Đo

Mọi bản tin dùng định dạng **JSON (UTF-8)** và được Backend kiểm tra chặt chẽ bằng Pydantic schema trong [backend/app/schemas/mqtt.py](../../backend/app/schemas/mqtt.py):

### 3.1. Bản tin Telemetry (`TelemetryPayload`)
- **Timestamp:** Unix epoch giây UTC đồng bộ NTP (`getEpochTime()`). Nếu thiết bị chưa đồng bộ NTP (`timestamp < 1700000000` hoặc `None`), Backend tự gán thời gian UTC hiện tại của Server.
- **Đơn vị đo (`units`):** Khai báo tường minh `gas: "ppm"`, `temperature: "C"`, `humidity: "%"`.
- **Kiểm tra dải vật lý (Validation):** `gas_ppm` $\in [0, 10000]$, `temperature` $\in [-40, 125]$, `humidity` $\in [0, 100]$.

```json
{
  "device_id": "ESP32_FIRE_001",
  "timestamp": 1729812000,
  "gas_ppm": 420.5,
  "temperature": 32.4,
  "humidity": 65.0,
  "units": { "gas": "ppm", "temperature": "C", "humidity": "%" },
  "flame_detected": true,
  "local_alarm": true,
  "is_muted": false
}
```

### 3.2. Bản tin Trạng thái & LWT (`StatusPayload`)
```json
// (a) Thiết bị gửi khi kết nối thành công hoặc đổi vòng đời (Retain = true)
{
  "device_id": "ESP32_FIRE_001",
  "status": "ONLINE",
  "firmware_version": "v1.0.0",
  "lifecycle_state": "ACTIVE",
  "smoke_threshold": 420.0,
  "temp_threshold": 45.0
}

// (b) Bản tin Last Will and Testament (Broker tự phát khi đứt kết nối)
{
  "device_id": "ESP32_FIRE_001",
  "status": "OFFLINE",
  "reason": "CONNECTION_LOST"
}
```

### 3.3. Bản tin Lệnh điều khiển (`commands`)
```json
{
  "command_id": "cmd_15",
  "action": "UPDATE_THRESHOLD",
  "params": {
    "smoke_threshold": 350.0,
    "temp_threshold": 50.0
  }
}
```

### 3.4. Bản tin Xác nhận lệnh (`AckPayload`)
```json
{
  "command_id": "cmd_15",
  "device_id": "ESP32_FIRE_001",
  "status": "SUCCESS",
  "message": "Executed UPDATE_THRESHOLD"
}
```

---

## 4. Cơ Chế Tin Cậy, QoS, Retry, LWT, ACK & Xử Lý Lỗi

| Cơ chế | Cách triển khai thực tế trong mã nguồn |
| :--- | :--- |
| **QoS & Retain** | `MQTTWorker` subscribe tất cả topic với `qos=1` và publish lệnh điều khiển với `qos=1`. Bản tin `status` dùng `qos=1, retain=true` để lưu trạng thái sống mới nhất trên Broker. |
| **Phát hiện Online / Offline (LWT)** | Khi `ESP32-S3` kết nối Broker, nó đăng ký LWT trên `fire_alert/devices/{id}/status` (`retain=true`, payload `OFFLINE / CONNECTION_LOST`) với `keepalive=60s`. Nếu mất điện hoặc đứt Wi-Fi, Broker tự phát LWT → `MQTTWorker._handle_status()` chuyển trạng thái DB sang `OFFLINE`, tạo bản ghi `alerts` (`DEVICE_OFFLINE`) và gửi cảnh báo Telegram. Khi thiết bị nối lại hoặc gửi telemetry, trạng thái tự động chuyển về `ACTIVE` và cập nhật `last_seen`. |
| **Xác nhận lệnh điều khiển (`ACK`)** | Trước khi publish MQTT, Backend ghi `command_logs` với `status = "SENT"` và tạo `command_id = "cmd_{id}"`. Khi nhận lệnh, `ESP32-S3` thực thi xong và phát bản tin lên `/ack`. `MQTTWorker._handle_ack()` đối chiếu `cmd_{id}` và cập nhật `command_logs` sang `ACKNOWLEDGED` (nếu `SUCCESS`) hoặc `FAILED`, kèm `ack_message` và `ack_at`. |
| **Retry & Timeout** | `MQTTWorker.publish_command()` chờ `_connected_event.wait(timeout=5)` nếu mất kết nối tạm thời và tự retry phát lệnh `2` lần trước khi trả `HTTP 503`. Các thao tác cập nhật/ghi `telemetry` lên Supabase thực hiện tối đa `3` lần thử (`for attempt in range(3)`). |
| **Chống spam & Lọc dữ liệu rác** | `FireRuleEngine` áp dụng `ALERT_COOLDOWN_SEC = 60` giây cho mỗi thiết bị để tránh gửi hàng loạt tin nhắn Telegram khi chỉ số vượt ngưỡng liên tục trong chu kỳ `1s`. Các bản tin không phải JSON hợp lệ (`[MQTT DROP]`) hoặc sai dải Pydantic (`[VALIDATION ERROR]`) bị loại bỏ an toàn mà không làm sập Worker. |

---

## 5. Sơ Đồ Tuần Tự Cho Các Quy Trình Quan Trọng (Sequence Diagrams)

### 5.1. Quy trình 1: Thu thập Telemetry, Edge Alarm & Cảnh báo cháy kèm Camera/Telegram

![Sequence Diagram Telemetry & Fire Alert](../images/07_sequence_telemetry_alert.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Telemetry & Fire Alert)</summary>

```mermaid
sequenceDiagram
    autonumber
    participant ESP as ESP32-S3 Node
    participant BRK as Mosquitto Broker
    participant WRK as MQTTWorker (FastAPI)
    participant DB as Supabase DB
    participant RE as FireRuleEngine
    participant CAM as IP Camera
    participant TG as Telegram Bot API

    ESP->>ESP: Read MQ-2 / DHT22 / KY-026 (50Hz)<br/>Edge Logic triggers Buzzer (0ms)
    ESP->>BRK: PUBLISH fire_alert/devices/{id}/telemetry
    BRK->>WRK: Deliver Telemetry (QoS 1)
    WRK->>WRK: Validate TelemetryPayload (Pydantic)
    WRK->>DB: Select device (verify not DECOMMISSIONED)
    DB-->>WRK: Return device record
    WRK->>DB: Update last_seen, status=ACTIVE & Insert telemetry
    WRK->>RE: evaluate(data, device)

    alt Threshold Exceeded & Cooldown > 60s
        RE->>DB: Insert alerts (FIRE_EMERGENCY / SMOKE / HIGH_TEMP)
        opt camera_url configured
            RE->>CAM: HTTP GET /shot.jpg or /video
            CAM-->>RE: JPEG Image Bytes
        end
        RE->>TG: POST /sendPhoto (or fallback /sendMessage)
        TG-->>RE: 200 OK
    end
```

</details>

---

### 5.2. Quy trình 2: Gửi lệnh điều khiển từ xa, kiểm tra RBAC & xác nhận ACK

![Sequence Diagram Remote Control & ACK](../images/08_sequence_control_ack.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Control Command & ACK)</summary>

```mermaid
sequenceDiagram
    autonumber
    participant UI as Admin / Operator (Web UI)
    participant API as FastAPI Backend
    participant DB as Supabase DB
    participant BRK as Mosquitto Broker
    participant ESP as ESP32-S3 Node

    UI->>API: POST /api/v1/devices/{id}/control (JWT, action, params)
    API->>API: Verify JWT + RBAC (ADMIN/OPERATOR) + ensure_device_access

    alt Unauthorized, Wrong Operator, or DECOMMISSIONED
        API-->>UI: 401 / 403 Forbidden / 400 Bad Request
    else Authorized & Device Active
        API->>DB: Insert command_logs (SENT) + Update thresholds
        DB-->>API: Return command_id (cmd_{id})
        API->>BRK: PUBLISH fire_alert/devices/{id}/commands (QoS 1)
        API->>DB: Insert audit_logs (SEND_COMMAND)
        API-->>UI: 202 Accepted {command_id, status: SENT}
        BRK->>ESP: Deliver Command JSON
        ESP->>ESP: Execute Action (Mute / Save NVS / Test Alarm)
        ESP->>BRK: PUBLISH fire_alert/devices/{id}/ack {status: SUCCESS}
        BRK->>API: Deliver ACK -> MQTTWorker._handle_ack
        API->>DB: Update command_logs (status=ACKNOWLEDGED, ack_message, ack_at)
    end
```

</details>

---

### 5.3. Quy trình 3: Phát hiện thiết bị Offline qua LWT & Thu hồi thiết bị (Decommission)

![Sequence Diagram LWT Offline & Decommission](../images/09_sequence_lwt_offline.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (LWT Offline & Decommission)</summary>

```mermaid
sequenceDiagram
    autonumber
    participant ADM as Admin (Web UI)
    participant API as FastAPI Backend
    participant DB as Supabase DB
    participant BRK as Mosquitto Broker
    participant ESP as ESP32-S3 Node
    participant TG as Telegram Bot API

    rect rgb(255, 249, 220)
        Note over ESP,TG: 1. Sudden Disconnect & LWT Offline Detection
        ESP->>BRK: CONNECT with LWT (status=OFFLINE, retain=true)
        Note over ESP: Power / Wi-Fi Lost (Keepalive Timeout)
        BRK->>API: Auto-Publish LWT -> fire_alert/devices/{id}/status {OFFLINE}
        API->>DB: Update devices.status = OFFLINE
        API->>DB: Insert alerts (alert_type = DEVICE_OFFLINE)
        API->>TG: POST /sendMessage ([LWT ALERT] Device Disconnected)
    end

    rect rgb(252, 232, 230)
        Note over ADM,ESP: 2. Admin Decommission & Access Revocation
        ADM->>API: PUT /api/v1/devices/{id}/status {status: DECOMMISSIONED}
        API->>DB: Update devices.status = DECOMMISSIONED + audit_logs
        API->>BRK: PUBLISH commands {SET_LIFECYCLE: DECOMMISSIONED}
        BRK->>ESP: Deliver SET_LIFECYCLE -> Save NVS & Stop Telemetry
        API-->>ADM: 200 OK
        ESP->>BRK: If spoofed/replayed telemetry arrives
        BRK->>API: Deliver to MQTTWorker -> Check status == DECOMMISSIONED
        Note over API: SECURITY BLOCK: Telemetry Dropped & Control API Returns 400
    end
```

</details>
