# Hệ Thống Cảnh Báo Cháy Thông Minh IoT (Smart Fire Alert System)

> **Đồ án kết thúc học phần: IoT và Ứng dụng — Nhóm 14**  
> Giải pháp IoT đầu cuối (End-to-End) kết hợp xử lý tại biên (**ESP32-S3 Edge Logic**), truyền thông **MQTT + LWT**, **FastAPI Rule Engine** tích hợp **Camera IP & Telegram Bot**, quản lý vòng đời thiết bị và **Web SCADA Dashboard** phân quyền **RBAC**.

---

## 1. Giới Thiệu Bài Toán & Lý Do Cần Giải Pháp IoT

### 1.1. Bối cảnh và mục tiêu
Sự cố cháy nổ tại hộ gia đình, phòng trọ và kho hàng nhỏ thường khởi phát nhanh từ rò rỉ khí gas, chập điện hoặc tia lửa nhỏ khi không có người trực tiếp giám sát. Các chuông báo cháy truyền thống chỉ kêu tại chỗ (không thông báo từ xa khi chủ nhà đi vắng, không lưu lịch sử để truy vết), trong khi các phần mềm web/quản lý thông thường lại không thể tự thu thập thông số vật lý hay phản ứng tức thời khi mất mạng.

Hệ thống hướng đến 4 mục tiêu chính:
1. **Phát hiện sớm đa cảm biến (Sensor Fusion):** Kết hợp cảm biến khói/gas (**MQ-2**), nhiệt độ/độ ẩm (**DHT22**) và tia lửa hồng ngoại (**KY-026**) để giảm báo giả và bắt nhạy tia lửa sớm.
2. **Báo động tại chỗ không độ trễ (Zero-Latency Edge Alarm):** Vi điều khiển ESP32-S3 tự kích hoạt còi hú ngay tại hiện trường, hoạt động độc lập kể cả khi đứt kết nối Wi-Fi/Internet.
3. **Giám sát, cảnh báo đa kênh kèm xác minh hình ảnh:** Đẩy dữ liệu thời gian thực về Backend qua MQTT, tự động trích xuất ảnh chụp Camera hiện trường gửi qua **Telegram Bot**, kết hợp Dashboard theo dõi trực tuyến.
4. **Quản trị người dùng, vòng đời thiết bị và bảo mật:** Phân quyền chặt chẽ 3 vai trò (`ADMIN`, `OPERATOR`, `VIEWER`), quản lý trạng thái vòng đời thiết bị (`REGISTERED → ACTIVE ↔ MAINTENANCE / OFFLINE → DECOMMISSIONED`) và lưu vết `audit_logs`.

### 1.2. Tại sao cần giải pháp IoT thay vì ứng dụng Web thông thường?
- **Thu thập dữ liệu vật lý liên tục tại hiện trường:** Phần mềm web thông thường phụ thuộc nhập liệu thủ công; giải pháp IoT đọc trực tiếp tín hiệu Analog/Digital từ cảm biến vật lý 24/7.
- **An toàn sinh mạng khi mất Internet (Edge Computing):** Nếu mất kết nối mạng, Web App không thể cảnh báo; Node ESP32-S3 vẫn chạy vòng lặp quét lửa 50Hz và hú còi ngay tại chỗ.
- **Điều khiển hai chiều & đồng bộ trạng thái thực:** Cho phép tắt còi tạm thời, test còi, cập nhật ngưỡng báo động từ xa xuống bộ nhớ Flash NVS của thiết bị kèm cơ chế xác nhận thực thi (`ACK`).

---

## 2. Cấu Trúc Thư Mục Repository

Cấu trúc repository được tổ chức theo chuẩn đồ án học phần:

```text
He-thong-bao-chay-iot/
├── README.md                       # Tài liệu tổng quan, kiến trúc, hướng dẫn cài đặt, chạy & kiểm thử
├── .env.example                    # Danh sách biến môi trường mẫu (không chứa bí mật thật)
├── docker-compose.yml              # Cấu hình chạy nhanh toàn bộ stack ở thư mục gốc
├── firmware/                       # Mã nguồn chính thức cho ESP32-S3 (PlatformIO)
│   ├── platformio.ini              # Cấu hình board esp32-s3-devkitc-1 & thư viện (DHTesp, PubSubClient, ArduinoJson)
│   └── src/main.cpp                # Edge Logic, NVS Flash, Wi-Fi Captive Portal, MQTT Telemetry/LWT/Command/ACK
├── backend/                        # Backend FastAPI + MQTT Worker + Rule Engine + Notification
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── scripts/seed_users.py       # Script khởi tạo 3 tài khoản mẫu chuẩn RBAC
│   └── app/
│       ├── main.py                 # Khởi tạo FastAPI, CORS & vòng đời MQTT Worker
│       ├── core/                   # config.py, database.py (Supabase), security.py (JWT, bcrypt, RBAC, Audit)
│       ├── schemas/                # Pydantic schemas (user, device, control, mqtt)
│       ├── api/v1/endpoints/       # auth, users, devices, telemetry, alerts, control, audit, health
│       ├── mqtt/worker.py          # MQTT subscriber/publisher (telemetry, status/LWT, ack, commands)
│       └── services/               # rule_engine.py & notification.py (Telegram + trích xuất frame Camera)
├── frontend/                       # Giao diện Web SCADA Console (React + TypeScript + Vite + Tailwind + Recharts)
│   ├── Dockerfile & nginx.conf
│   └── src/                        # pages (Login, Dashboard, Admin, Forbidden), components, api, context, store
├── database/                       # Cơ sở dữ liệu PostgreSQL / Supabase
│   ├── schema.sql                  # Định nghĩa 6 bảng (users, devices, telemetry, alerts, command_logs, audit_logs) & trigger
│   └── seed_data.sql               # Dữ liệu thiết bị mẫu ban đầu (ESP32_FIRE_001, ESP32_FIRE_002)
├── deployment/                     # Cấu hình triển khai Docker Compose & MQTT Broker
│   ├── docker-compose.yml          # Mosquitto 2.0 + FastAPI Backend + Nginx React Frontend
│   └── mosquitto/config/mosquitto.conf
├── hardware/                       # Hồ sơ thiết kế phần cứng & danh sách linh kiện
│   ├── README.md                   # Tài liệu tổng hợp BOM, sơ đồ khối/GPIO, lắp ráp & an toàn phần cứng
│   └── images/                     # Thư mục lưu trữ ảnh prototype thực tế cho báo cáo
├── tests/                          # Bộ kiểm thử tự động, benchmark NFR & script giả lập
│   ├── conftest.py                 # Mock Supabase in-memory + mock MQTT/Telegram + FastAPI TestClient
│   ├── test_functional.py          # 8 kiểm thử quy trình chức năng bắt buộc (Mục 7.1)
│   ├── test_security.py            # 6 kiểm thử bảo mật & phân quyền RBAC (Mục 4.5)
│   ├── benchmark_nfr.py            # Script đo độ trễ, mất gói, tải 50 thiết bị & phục hồi MQTT (Mục 7.2)
│   ├── simulate_device.py          # Giả lập ESP32 gửi status & telemetry cháy qua MQTT
│   ├── test_telegram.py            # Kiểm thử gửi cảnh báo Telegram Bot
│   ├── test_camera_telegram.py     # Kiểm thử chụp snapshot Camera IP & gửi Telegram
│   └── README.md                   # Hướng dẫn chạy test & kết quả đo thực tế
└── docs/                           # Thư mục lưu báo cáo, slide và tài liệu thiết kế đồ án
```

> **Lưu ý:** Thư mục `firmware/` chứa mã nguồn ESP32-S3 chính thức (PlatformIO). Các thư mục khung khởi tạo ban đầu ở gốc (`src/`, `include/`, `lib/`, `test/`, `platformio.ini`) được giữ lại để tham khảo cấu trúc PlatformIO mặc định.

---

## 3. Kiến Trúc Tổng Thể & Lựa Chọn Công Nghệ

### 3.1. Sơ đồ kiến trúc hệ thống

```mermaid
flowchart TB
    subgraph EDGE["Lớp Thiết Bị & Biên (ESP32-S3 Node)"]
        SENSORS["Cảm biến: MQ-2 (GPIO 4),<br/>KY-026 50Hz (GPIO 5), DHT22 (GPIO 6)"]
        LOGIC["Edge Logic & NVS Flash<br/>(Báo động 0-latency + Captive Portal)"]
        ACTUATOR["Cơ cấu chấp hành:<br/>Active Buzzer (GPIO 7)"]
        SENSORS --> LOGIC --> ACTUATOR
    end

    subgraph NET["Lớp Truyền Thông IoT"]
        BROKER["Eclipse Mosquitto 2.0<br/>(MQTT Broker - Port 1883 / QoS 1 / LWT)"]
    end

    subgraph CLOUD["Lớp Backend & Dữ Liệu"]
        WORKER["MQTT Worker<br/>(Validate Payload & Device Status)"]
        RULE["Fire Rule Engine<br/>(3 Mức Cảnh Báo + Cooldown)"]
        API["FastAPI REST API<br/>(JWT Auth, RBAC, Audit Log, Camera Proxy)"]
        NOTIFY["Notification Service<br/>(Telegram Bot + Camera Snapshot)"]
        DB[("Supabase PostgreSQL<br/>(6 bảng & Trigger)")]

        WORKER --> RULE --> NOTIFY
        WORKER <--> DB
        API <--> DB
        API --> WORKER
    end

    subgraph CLIENT["Lớp Ứng Dụng & Người Dùng"]
        WEB["React SCADA Dashboard<br/>(Nginx Port 3000)"]
        CAM["IP Camera / IP Webcam<br/>(MJPEG / Shot JPEG)"]
        TG["Telegram App<br/>(Cảnh báo khẩn cấp + Ảnh)"]
    end

    LOGIC <-->|"MQTT Pub/Sub<br/>(telemetry, status, commands, ack)"| BROKER
    BROKER <-->|"MQTT"| WORKER
    CAM -.->|"HTTP Snapshot"| NOTIFY
    CAM -.->|"HTTP Stream Proxy"| API
    NOTIFY -->|"HTTPS Bot API"| TG
    WEB <-->|"HTTP/REST + Swagger /docs"| API
```

### 3.2. Bảng lựa chọn công nghệ và lý do kỹ thuật

| Thành phần | Công nghệ lựa chọn | Lý do lựa chọn |
| :--- | :--- | :--- |
| **Vi điều khiển** | **ESP32-S3-DevKitC-1** | Tích hợp sẵn Wi-Fi 2.4GHz, bộ nhớ Flash NVS lưu cấu hình không mất khi mất điện, nhiều kênh ADC/GPIO và hiệu năng cao hơn ESP8266. |
| **Cảm biến & Cơ cấu chấp hành** | **MQ-2 + DHT22 + KY-026 + Active Buzzer** | Kết hợp đa tiêu chí (khí gas/khói + nhiệt độ/độ ẩm + tia lửa IR) giúp nhận diện cháy nhanh và hạn chế báo giả so với dùng 1 cảm biến đơn lẻ. |
| **Giao thức IoT** | **MQTT (Mosquitto 2.0)** | Nhẹ, băng thông thấp, hỗ trợ mô hình Pub/Sub hai chiều và đặc biệt có **Last Will and Testament (LWT)** giúp phát hiện thiết bị mất kết nối đột ngột. |
| **Backend** | **Python FastAPI + Paho-MQTT + Pydantic** | Hiệu năng cao, tự động sinh tài liệu OpenAPI/Swagger (`/docs`), kiểm tra kiểu dữ liệu đầu vào chặt chẽ bằng Pydantic. |
| **Cơ sở dữ liệu** | **PostgreSQL (Supabase)** | Lưu trữ quan hệ chuẩn ACID cho RBAC, vòng đời thiết bị, audit log và truy vấn dữ liệu chuỗi thời gian telemetry kèm Auth tích hợp. |
| **Frontend** | **React 19 + TypeScript + Tailwind + Recharts + Zustand** | Giao diện trực quan kiểu SCADA console, đồ thị thời gian thực/lịch sử mượt mà, tách biệt rõ màn hình Giám sát và Quản trị Admin. |
| **Triển khai** | **Docker & Docker Compose** | Đóng gói đồng nhất 3 dịch vụ (`mosquitto`, `backend`, `frontend`), khởi chạy bằng một lệnh, dễ tái lập môi trường chấm đồ án. |

---

## 4. Tóm Tắt Các Chức Năng Chính

### 4.1. Thu thập & Xử lý tại biên (Edge Logic)
- Đọc liên tục cảm biến **MQ-2** (`GPIO 4`, lấy trung bình 10 mẫu ADC), **DHT22** (`GPIO 6`, chu kỳ 2.5s) và quét nhanh **KY-026** (`GPIO 5`, 50Hz / 20ms với chốt giữ 4s).
- **Zero-latency Local Alarm:** Tự động hú còi `GPIO 7` ngay tại hiện trường khi phát hiện lửa hoặc vượt ngưỡng khói/nhiệt, hoàn toàn không phụ thuộc Internet.
- **Lưu cấu hình NVS Flash & Wi-Fi Onboarding:** Lưu tối đa 3 Wi-Fi SSID dự phòng, hỗ trợ bật Wi-Fi AP Captive Portal (`http://192.168.4.1`) bằng cách nhấn giữ nút `BOOT` (`GPIO 0`) 3 giây để cấu hình mạng/MQTT/ngưỡng không cần nạp lại code.

### 4.2. Truyền thông IoT, Rule Engine & Camera/Telegram
- Đẩy dữ liệu định kỳ lên MQTT Broker (`1 giây/lần` từ ESP32), phát hiện thiết bị online/offline tức thì qua **LWT**.
- **Rule Engine 3 mức** ([rule_engine.py](backend/app/services/rule_engine.py)):
  - `FIRE_EMERGENCY`: Phát hiện lửa hoặc (khói ≥ ngưỡng VÀ nhiệt độ ≥ ngưỡng).
  - `SMOKE_WARNING`: Nồng độ khói/gas ≥ ngưỡng.
  - `HIGH_TEMP_WARNING`: Nhiệt độ ≥ ngưỡng.
- Cơ chế **Cooldown 60 giây** chống spam tin nhắn, tự động chụp ảnh JPEG từ Camera gắn riêng cho từng node gửi kèm cảnh báo qua **Telegram Bot**, hỗ trợ xem **Live Stream MJPEG** qua proxy bảo mật trên Backend.

### 4.3. Quản lý vòng đời thiết bị & Điều khiển từ xa
- Quản lý vòng đời đầy đủ trên Dashboard & Firmware: `REGISTERED` → `PROVISIONED` → `ACTIVE` ↔ `OFFLINE` / `MAINTENANCE` → `DECOMMISSIONED` (cấm telemetry & từ chối lệnh khi thu hồi, chỉ cho xóa liên kết sau khi đã `DECOMMISSIONED`).
- Cho phép gửi lệnh từ xa (`MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD`, `PROVISION_DEVICE`, `SET_LIFECYCLE`) với cơ chế theo dõi xác nhận phản hồi **`ACK`** (`SENT` → `ACKNOWLEDGED` / `FAILED`).

---

## 5. Phân Quyền RBAC & Bảo Mật

Hệ thống xác thực bằng **JWT Token** (PyJWT + fallback Supabase Auth), băm mật khẩu bằng **bcrypt**, kiểm tra quyền ở Backend (`require_roles` + `ensure_device_access`) và ghi nhận **Audit Logs** cho mọi thao tác quản trị nhạy cảm.

| Chức năng | `ADMIN` | `OPERATOR` (Thiết bị được gán) | `OPERATOR` (Thiết bị khác) | `VIEWER` |
| :--- | :---: | :---: | :---: | :---: |
| Xem Dashboard, biểu đồ Telemetry, lịch sử cảnh báo & Camera | Có | Có | Có | Có |
| Gửi lệnh điều khiển (`MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD`) | Có | Có | Chặn (`403`) | Chặn (`403`) |
| Gán / gỡ Camera hiện trường & Xác nhận xử lý cảnh báo (`ACK`) | Có | Có | Chặn (`403`) | Chặn (`403`) |
| Onboarding, Provision, chuyển trạng thái vòng đời & Xóa thiết bị | Có | Chặn (`403`) | Chặn (`403`) | Chặn (`403`) |
| Quản lý người dùng (Tạo/Đổi role/Khóa/Xóa/Gán thiết bị) | Có | Chặn (`403`) | Chặn (`403`) | Chặn (`403`) |
| Xem nhật ký kiểm toán (`GET /api/v1/audit-logs`) | Có | Chặn (`403`) | Chặn (`403`) | Chặn (`403`) |

### Tài khoản mẫu mặc định (Seed Data)
Khởi tạo bằng `python3 backend/scripts/seed_users.py` và đăng nhập bằng **Username** hoặc **Email**:

| Vai trò | Username | Email | Mật khẩu mặc định |
| :--- | :--- | :--- | :--- |
| `ADMIN` | `admin` | `admin@firealert.iot` | `Admin@123456` |
| `OPERATOR` | `operator` | `operator@firealert.iot` | `Operator@123456` |
| `VIEWER` | `viewer` | `viewer@firealert.iot` | `Viewer@123456` |

---

## 6. Chuẩn Giao Tiếp MQTT & REST API

### 6.1. Cấu trúc 4 MQTT Topics & Payload

| Luồng bản tin | Topic | Chiều | QoS |
| :--- | :--- | :--- | :---: |
| Telemetry cảm biến | `fire_alert/devices/{device_id}/telemetry` | ESP32 → Broker → Backend | 0/1 |
| Trạng thái & LWT | `fire_alert/devices/{device_id}/status` | ESP32 / Broker → Backend | 1 (Retain) |
| Lệnh điều khiển | `fire_alert/devices/{device_id}/commands` | Backend → Broker → ESP32 | 1 |
| Phản hồi thực thi | `fire_alert/devices/{device_id}/ack` | ESP32 → Broker → Backend | 0/1 |

<details>
<summary>Xem chi tiết JSON Payload mẫu cho cả 4 loại bản tin MQTT</summary>

**(1) Telemetry** (`1 giây/lần` từ ESP32):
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

**(2) Trạng thái Online & Offline (LWT):**
```json
// Online
{ "device_id": "ESP32_FIRE_001", "status": "ONLINE", "firmware_version": "v1.0.0", "lifecycle_state": "ACTIVE" }

// Offline (Broker LWT tự phát khi đứt kết nối)
{ "device_id": "ESP32_FIRE_001", "status": "OFFLINE", "reason": "CONNECTION_LOST" }
```

**(3) Lệnh điều khiển (Control Commands):**
```json
{ "command_id": "cmd_15", "action": "MUTE_BUZZER", "params": { "duration_sec": 60 } }
{ "command_id": "cmd_16", "action": "UPDATE_THRESHOLD", "params": { "smoke_threshold": 350.0, "temp_threshold": 50.0 } }
```

**(4) Xác nhận lệnh (Command ACK):**
```json
{ "command_id": "cmd_15", "device_id": "ESP32_FIRE_001", "status": "SUCCESS", "message": "Executed MUTE_BUZZER" }
```

</details>

### 6.2. Các nhóm REST API chính (`/api/v1`)
- **Auth & Health:** `GET /health`, `POST /auth/login`, `GET /auth/me`
- **Users (Admin):** `GET /users`, `POST /users`, `GET /users/{user_id}`, `PATCH /users/{user_id}/role`, `PATCH /users/{user_id}/status`, `DELETE /users/{user_id}`, `POST /users/{user_id}/devices`, `DELETE /users/{user_id}/devices/{device_id}`
- **Devices & Lifecycle:** `GET /devices`, `POST /devices`, `PUT /devices/{device_id}/status`, `POST /devices/{device_id}/provision`, `DELETE /devices/{device_id}`
- **Telemetry & Control:** `GET /devices/{device_id}/telemetry`, `GET /devices/{device_id}/commands`, `POST /devices/{device_id}/control`
- **Camera & Alerts:** `PUT /devices/{device_id}/camera`, `GET /devices/{device_id}/camera/snapshot`, `GET /devices/{device_id}/camera/stream`, `GET /alerts`, `PUT /alerts/{alert_id}/acknowledge`, `POST /alerts/test-camera`
- **Audit Logs (Admin):** `GET /audit-logs`

---

## 7. Hướng Dẫn Cài Đặt & Khởi Chạy

### 7.1. Yêu cầu môi trường
- **Docker** và **Docker Compose** (để chạy Mosquitto, Backend, Frontend).
- **Python 3.10 – 3.12** (nếu chạy script seed/test độc lập trên máy host).
- **VS Code + PlatformIO** (để biên dịch & nạp firmware cho ESP32-S3).
- Tài khoản **Supabase** (PostgreSQL) và **Telegram Bot Token** (tùy chọn, hệ thống tự chạy Mock Log nếu chưa cấu hình Telegram).

### 7.2. Bước 1: Thiết lập biến môi trường (`.env`)
```bash
cp .env.example .env
```
Cập nhật các giá trị trong `.env`:
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`: Lấy trong *Supabase Project Settings → API*.
- `MQTT_BROKER_HOST=mosquitto`, `MQTT_BROKER_PORT=1883`.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`: Lấy từ `@BotFather` và `@userinfobot`.
- `CAMERA_SNAPSHOT_URL`, `CAMERA_STREAM_URL`, `CAMERA_HTTP_USERNAME`, `CAMERA_HTTP_PASSWORD` *(tùy chọn)*.

### 7.3. Bước 2: Khởi tạo cơ sở dữ liệu Supabase
1. Mở **SQL Editor** trên Supabase Dashboard và chạy lần lượt [database/schema.sql](database/schema.sql) và [database/seed_data.sql](database/seed_data.sql).
2. Khởi tạo 3 tài khoản mẫu (`admin`, `operator`, `viewer`):
   ```bash
   python3 backend/scripts/seed_users.py
   ```

### 7.4. Bước 3: Khởi chạy hệ thống với Docker Compose
```bash
cd deployment
docker compose up -d --build
docker compose ps
```
Truy cập các dịch vụ sau khi khởi chạy:
- **Web Dashboard (Frontend):** [http://localhost:3000](http://localhost:3000)
- **API Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check:** [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)
- **MQTT Broker:** `localhost:1883`

Dừng hệ thống khi không sử dụng:
```bash
cd deployment && docker compose down
```

### 7.5. Bước 4: Nạp Firmware ESP32-S3 & Onboarding Wi-Fi
1. Lắp ráp phần cứng theo hướng dẫn trong [hardware/README.md](hardware/README.md).
2. Mở thư mục `firmware/` bằng PlatformIO, biên dịch và nạp [firmware/src/main.cpp](firmware/src/main.cpp) lên bo **ESP32-S3-DevKitC-1**.
3. Nhấn giữ nút **`BOOT` (`GPIO 0`) 3 giây** để bật Wi-Fi AP `FireAlert-Node-ESP32_FIRE_001`, kết nối vào AP và truy cập `http://192.168.4.1` để cấu hình Wi-Fi 2.4GHz, địa chỉ IP MQTT Broker, `device_id` và ngưỡng báo động.

---

## 8. Kiểm Thử & Đánh Giá Hệ Thống

Chi tiết toàn bộ kịch bản kiểm thử và hướng dẫn chạy xem tại [tests/README.md](tests/README.md).

### 8.1. Chạy bộ kiểm thử tự động (Functional & Security)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt pytest PyJWT
pytest tests/test_functional.py tests/test_security.py -v
```
- **Kết quả kiểm thử trên mã nguồn hiện tại:** **14/14 PASSED** (`8` test quy trình chức năng theo Mục 7.1 + `6` test bảo mật/RBAC theo Mục 4.5).

### 8.2. Chạy đo lường chỉ tiêu phi chức năng (NFR Benchmark)
```bash
python tests/benchmark_nfr.py
```
Kết quả đo thực tế trên pipeline xử lý Backend (in-memory DB mock + `MQTTWorker` + FastAPI `TestClient`):

| Chỉ tiêu phi chức năng | Phương pháp đo | Kết quả thực tế | Đánh giá |
| :--- | :--- | :--- | :--- |
| Độ trễ xử lý Telemetry (200 gói) | `MQTTWorker._handle_telemetry` + API query | Avg: **0.374 ms** · p50: **0.205 ms** · p95: **0.330 ms** · p99: **4.113 ms** | Đạt |
| Độ trễ lệnh Điều khiển → ACK (50 lệnh) | `POST /control` → `_handle_ack` | Avg: **2.477 ms** · p50: **2.450 ms** · p95: **2.866 ms** | Đạt |
| Tỷ lệ mất bản tin (200 gói liên tiếp) | Đối chiếu số gói phát và bản ghi lưu | **0.00%** (200/200 bản ghi) | Đạt |
| Tải đồng thời đa thiết bị (50 node) | 50 node × 10 gói gửi song song (16 threads) | **500/500 gói** trong **0.293s** (~**1706 msg/s**) | Đạt |
| Phục hồi mất kết nối MQTT | `on_disconnect` → `on_connect` re-subscribe | Mất kết nối & đăng ký lại 3 topics thành công | Đạt |
| Bộ nhớ đỉnh khi xử lý tải | `tracemalloc` peak memory | **1.54 MB** | Ổn định |

### 8.3. Kiểm thử tích hợp với Broker / Telegram / Camera thật
```bash
# 1. Giả lập node ESP32 gửi status ONLINE & telemetry báo cháy qua MQTT Broker
python3 tests/simulate_device.py

# 2. Kiểm tra kết nối Telegram Bot
python3 tests/test_telegram.py

# 3. Kiểm tra trích xuất ảnh Camera IP & gửi kèm lên Telegram
python3 tests/test_camera_telegram.py
```

---

## 9. Hồ Sơ Thiết Kế (`docs/`), Phần Cứng & Kiểm Thử Liên Quan

- **[docs/README.md](docs/README.md)** — Mục lục bộ tài liệu thiết kế chi tiết & **Bảng đối chiếu 14 mô hình bắt buộc (Mục 6)** theo đề bài:
  - [01. Phân tích bài toán, yêu cầu & Use Case](docs/design/01-phan-tich-bai-toan-va-yeu-cau.md) *(Context Diagram, Use Case Diagram)*
  - [02. Kiến trúc hệ thống, phân lớp 6 tầng & Triển khai](docs/design/02-kien-truc-he-thong-va-trien-khai.md) *(Overall Architecture, 6-Layer Architecture, Deployment Diagram)*
  - [03. Thiết kế phần cứng & Firmware ESP32-S3](docs/design/03-thiet-ke-phan-cung-va-firmware.md) *(Hardware Block Diagram, Wiring Diagram, Edge Logic)*
  - [04. Thiết kế giao thức MQTT & Luồng dữ liệu](docs/design/04-thiet-ke-giao-thuc-mqtt-va-luong-du-lieu.md) *(Topics/Payloads & 3 Sequence Diagrams)*
  - [05. Thiết kế CSDL, Vòng đời thiết bị, Backend & REST API](docs/design/05-thiet-ke-csdl-api-va-backend.md) *(ERD 6 bảng, State Machine vòng đời 10 bước, 26 API endpoints)*
  - [06. Thiết kế giao diện Web SCADA Console](docs/design/06-thiet-ke-giao-dien-ui.md) *(UI Navigation & RBAC Screen Flow)*
  - [07. Thiết kế bảo mật, RBAC & Quyền riêng tư](docs/design/07-thiet-ke-bao-mat-va-quyen-rieng-tu.md) *(RBAC Matrix & STRIDE Threat Model DFD)*
  - [08. Kế hoạch kiểm thử, Đánh giá NFR & Kịch bản Demo 10 bước](docs/design/08-ke-hoach-kiem-thu-danh-gia-va-demo.md)
- [hardware/README.md](hardware/README.md) — Danh sách linh kiện (BOM), công suất, sơ đồ khối/GPIO, nối dây & hướng dẫn lắp ráp kiểm tra mạch thực tế.
- [tests/README.md](tests/README.md) — Mô tả chi tiết các ca kiểm thử chức năng, bảo mật & NFR benchmark.

---

## 10. Quy Định An Toàn, Đạo Đức & Công Khai Thư Viện Bên Thứ Ba

- **An toàn phần cứng:** Nguyên mẫu chỉ sử dụng nguồn DC 5V / 3.3V qua bộ nguồn USB cách ly, không đấu nối trực tiếp tải điện lưới 220V AC. Khi thử nghiệm lửa/khói chỉ dùng nguồn nhiệt nhỏ ở khoảng cách an toàn.
- **Bảo mật & Quyền riêng tư:** Dữ liệu cá nhân chỉ gồm `username`, `email`, `full_name` (phục vụ đăng nhập/phân quyền) và `ip_address` trong `audit_logs`. Camera hiện trường chỉ truyền stream qua backend có xác thực JWT (`get_current_user_query`) và chỉ chụp ảnh khi có sự kiện cảnh báo cháy hoặc test thủ công. Không commit tệp `.env` lên GitHub.
- **Thư viện mã nguồn mở sử dụng:**
  - Firmware: Arduino Core for ESP32, `DHTesp` (`beegee-tokyo`), `PubSubClient` (`knolleary`), `ArduinoJson` (`bblanchon`).
  - Backend & Tests: `FastAPI`, `Uvicorn`, `Pydantic`, `Supabase Python`, `paho-mqtt`, `httpx`, `bcrypt`, `PyJWT`, `pytest`.
  - Frontend: `React`, `React Router`, `Zustand`, `Recharts`, `Tailwind CSS`, `Lucide Icons`, `Axios`, `Vite`.

---

## 11. Thông Tin Nhóm & Phân Công Công Việc (Nhóm 14)

| STT | Họ và tên | Mã sinh viên | Vai trò / Phần việc phụ trách |
| :-: | :--- | :--- | :--- |
| 1 | **Nguyễn Hoàng Tùng** | `B23DCCN901` | Thiết kế phần cứng, lắp ráp ESP32-S3 + cảm biến & Firmware Edge Logic |
| 2 | **Nguyễn Công Hải Nam** | `B23DCCN583` | Thiết kế Database, Backend FastAPI, MQTT Worker, Rule Engine & Telegram/Camera |
| 3 | **Lê Bùi Quốc Huy** | `B23DCCN387` | Thiết kế & phát triển Web SCADA Frontend (React/TypeScript/Recharts), RBAC UI & Kiểm thử hệ thống |
