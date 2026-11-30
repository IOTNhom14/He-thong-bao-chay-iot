# 02. Kiến Trúc Hệ Thống, Phân Lớp & Triển Khai

Tài liệu này trình bày chi tiết các mô hình kiến trúc thuộc **Mục 6 (Sơ đồ kiến trúc tổng thể, Sơ đồ các lớp, Sơ đồ triển khai)** và **giải thích lý do kỹ thuật cho từng lựa chọn công nghệ** theo yêu cầu đề tài.

---

## 1. Sơ Đồ Kiến Trúc Tổng Thể (Overall System Architecture)

Hệ thống được thiết kế theo mô hình **Hybrid Edge-Cloud IoT**: kết hợp **xử lý tại biên (Edge Computing)** trên `ESP32-S3-DevKitC-1` để đảm bảo an toàn tức thời khi mất mạng, với **kiến trúc hướng sự kiện (Event-Driven)** qua **MQTT Broker** và **FastAPI Backend** để xử lý nghiệp vụ, cảnh báo đa kênh và quản trị tập trung.

![Sơ đồ kiến trúc tổng thể hệ thống](../images/03_overall_architecture_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Overall Architecture)</summary>

```mermaid
flowchart LR
    subgraph L1["Edge & Device Layer"]
        NODE["ESP32-S3-DevKitC-1 Node<br/>MQ-2 (GPIO 4), KY-026 50Hz (GPIO 5),<br/>DHT22 (GPIO 6), Active Buzzer (GPIO 7),<br/>Zero-Latency Edge Logic, NVS Flash, Captive Portal"]
        CAM["IP Camera / IP Webcam<br/>HTTP Shot JPEG & MJPEG (:8081)"]
    end

    subgraph L2["IoT Messaging Layer"]
        MQTT["Eclipse Mosquitto 2.0 Broker (:1883, QoS 1, LWT)<br/>- fire_alert/devices/{id}/telemetry<br/>- fire_alert/devices/{id}/status (Retain/LWT)<br/>- fire_alert/devices/{id}/commands<br/>- fire_alert/devices/{id}/ack"]
    end

    subgraph L3["Backend & Data Layer"]
        API["FastAPI Backend (:8000)<br/>- REST API (/api/v1)<br/>- JWT + RBAC + Audit Middleware<br/>- MQTT Worker (ThreadPool)<br/>- Fire Rule Engine (3 Levels + 60s Cooldown)<br/>- Notification Service & Camera Proxy"]
        DB[("Supabase PostgreSQL<br/>6 Tables + Auth Trigger")]
        API <-->|"HTTPS / SQL"| DB
    end

    subgraph L4["Application & Notification Layer"]
        WEB["React 19 Web SCADA Console<br/>Nginx (:3000) | Recharts | Zustand | Admin RBAC"]
        TG["Telegram App<br/>Emergency Photo & Text Alerts"]
    end

    NODE <-->|"MQTT Pub/Sub TCP/1883"| MQTT
    MQTT <-->|"MQTT Sub/Pub QoS 1"| API
    CAM -.->|"HTTP Snapshot / MJPEG"| API
    API -->|"HTTPS Bot API :443"| TG
    WEB <-->|"HTTP/REST JSON + JWT"| API
```

</details>

---

## 2. Sơ Đồ Kiến Trúc Các Lớp (6-Layer IoT Architecture)

Hệ thống được phân tách thành **6 lớp chức năng độc lập** đi kèm **trụ cột xuyên suốt về Bảo mật, RBAC và Quản lý vòng đời**, giúp dễ bảo trì, kiểm thử tách lớp và mở rộng nhiều node cảm biến:

![Sơ đồ kiến trúc phân lớp 6 tầng](../images/04_layered_architecture_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (6-Layer IoT Architecture)</summary>

```mermaid
flowchart TB
    L6["Layer 6: Application Layer<br/>React 19 SCADA Dashboard | Recharts Graphs | Admin RBAC Console | Telegram Bot Client"]
    L5["Layer 5: Data & Storage Layer<br/>Supabase PostgreSQL | 6 Tables (users, devices, telemetry, alerts, command_logs, audit_logs) | Indexes & Trigger"]
    L4["Layer 4: Backend & Processing Layer<br/>FastAPI REST API (/api/v1) | MQTTWorker (ThreadPool) | FireRuleEngine | NotificationService & Camera Proxy"]
    L3["Layer 3: Edge / Local Intelligence Layer<br/>ESP32-S3 Edge Alarm (0ms) | 50Hz Flame Latch (4s) | MQ-2 Auto-Calibration | NVS Flash + Captive Portal (192.168.4.1)"]
    L2["Layer 2: Connectivity & Protocol Layer<br/>Wi-Fi 2.4GHz (3-SSID Failover) | MQTT TCP/1883 (QoS 1, Retain, LWT) | HTTP/REST JSON & MJPEG Proxy | HTTPS Bot API"]
    L1["Layer 1: Physical Device Layer<br/>ESP32-S3-DevKitC-1 | MQ-2 Smoke/Gas | DHT22 Temp/Humidity | KY-026 IR Flame | Active Buzzer + BOOT + LED | IP Camera"]

    L1 --> L2 --> L3 --> L4 --> L5 --> L6
```

</details>

| Tầng | Tên lớp | Trách nhiệm chính & Giao diện kết nối |
| :-: | :--- | :--- |
| **1** | **Physical Device Layer** | Thu thập tín hiệu vật lý (Analog `MQ-2`, Digital `KY-026`, 1-Wire `DHT22`), phát âm thanh cảnh báo (`Active Buzzer`), nhận thao tác nút `BOOT`, hiển thị LED trạng thái và ghi hình hiện trường (`IP Camera`). |
| **2** | **Connectivity & Protocol Layer** | Đảm bảo kết nối mạng ổn định qua Wi-Fi 2.4GHz (tự động chuyển tối đa 3 SSID dự phòng), truyền tin IoT hai chiều bằng **MQTT TCP/1883**, giao tiếp giao diện qua **HTTP/REST JSON**, stream hình ảnh **MJPEG** và gọi **Telegram Bot HTTPS**. |
| **3** | **Edge / Local Intelligence Layer** | Thực thi logic báo cháy không phụ thuộc mạng trên `ESP32-S3`: lọc trung bình 10 mẫu ADC, quét lửa `50Hz` kèm chốt giữ `4s`, tự hiệu chuẩn mốc nền `MQ-2`, lưu cấu hình vào Flash `NVS` và cung cấp Web Captive Portal `192.168.4.1`. |
| **4** | **Backend & Processing Layer** | `MQTTWorker` lắng nghe topic và điều phối vào `ThreadPoolExecutor(max_workers=4)`, kiểm tra schema Pydantic, chạy `FireRuleEngine` 3 mức + Cooldown `60s`, proxy Camera và phục vụ `/api/v1/*` kèm xác thực JWT/RBAC. |
| **5** | **Data & Storage Layer** | Lưu trữ quan hệ và chuỗi thời gian trên `Supabase PostgreSQL` với 6 bảng chuẩn hóa, index `(device_id, recorded_at DESC)` và trigger `on_auth_user_created` đồng bộ tài khoản. |
| **6** | **Application Layer** | Cung cấp Web SCADA Console (`React 19 + TypeScript + Tailwind + Recharts`) cho `ADMIN`/`OPERATOR`/`VIEWER` và thông báo tức thời kèm ảnh trên ứng dụng **Telegram**. |

---

## 3. Phân Tích Và Giải Thích Lựa Chọn Công Nghệ

Mỗi lựa chọn kỹ thuật trong dự án đều được đánh giá dựa trên yêu cầu thời gian thực, độ tin cậy khi mất mạng, chi phí phần cứng và khả năng bảo trì:

| Thành phần | Công nghệ lựa chọn | Phương án thay thế đã cân nhắc | Lý do kỹ thuật lựa chọn |
| :--- | :--- | :--- | :--- |
| **Vi điều khiển** | **ESP32-S3-DevKitC-1** | Arduino Uno + ESP-01, ESP8266, Raspberry Pi | `ESP32-S3` tích hợp Wi-Fi 2.4GHz, CPU Dual-core 240MHz, ADC 12-bit, nhiều chân GPIO hơn ESP8266 (`GPIO 0,2,4,5,6,7` độc lập), có sẵn bộ nhớ **NVS Flash** lưu cấu hình/trạng thái vòng đời không mất khi mất điện và chi phí chỉ ~150.000 VNĐ (rẻ hơn ~10 lần so với Raspberry Pi). |
| **Tổ hợp cảm biến** | **MQ-2 + DHT22 + KY-026** | Chỉ dùng 1 cảm biến khói MQ-2 hoặc DHT11 | Kết hợp **Sensor Fusion** đa tiêu chí: `KY-026` bắt tia lửa hồng ngoại ngay tức thì (`50Hz`), `MQ-2` phát hiện rò rỉ gas/khói âm ỉ, `DHT22` đo nhiệt độ chính xác `±0.5°C` (tốt hơn DHT11) giúp phân tầng `FIRE_EMERGENCY` và giảm báo động giả. |
| **Giao thức IoT** | **MQTT (Mosquitto 2.0)** | HTTP Polling liên tục hoặc CoAP | MQTT có header tối giản (`2 bytes`), mô hình Pub/Sub bất đồng bộ 2 chiều cực phù hợp để đẩy telemetry `1s/lần` và nhận lệnh tức thời từ Backend; đặc biệt hỗ trợ cơ chế **Last Will and Testament (LWT)** phát hiện thiết bị đứt mạng đột ngột — điều HTTP Polling không có sẵn. |
| **Giao tiếp Frontend ↔ Backend** | **HTTP/REST JSON** | GraphQL hoặc gRPC-Web | RESTful API kết hợp FastAPI dễ kiểm thử, chuẩn hóa mã lỗi HTTP (`401`, `403`, `409`, `422`), tương thích hoàn toàn với Nginx proxy và tự động sinh tài liệu OpenAPI `/docs`. |
| **Backend Framework** | **Python FastAPI + Paho-MQTT + Pydantic** | Node.js Express hoặc Flask | FastAPI có hiệu năng cao, kiểm tra chặt chẽ kiểu dữ liệu đầu vào/dải vật lý cảm biến bằng **Pydantic** (`TelemetryPayload`), hỗ trợ `StreamingResponse` bất đồng bộ cho proxy MJPEG Camera và tích hợp tốt với `pytest`. |
| **Cơ sở dữ liệu** | **PostgreSQL (Supabase)** | SQLite cục bộ hoặc NoSQL MongoDB | Bài toán yêu cầu ràng buộc toàn vẹn chặt chẽ (ACID) giữa `users`, `devices`, `alerts`, `command_logs` và `audit_logs`; PostgreSQL hỗ trợ khóa ngoại `ON DELETE CASCADE / SET NULL`, cột `JSONB` cho tham số lệnh và Index B-Tree cho truy vấn telemetry chuỗi thời gian. |
| **Frontend Stack** | **React 19 + TypeScript + Tailwind + Recharts** | HTML/JS thuần hoặc Blynk/ThingsBoard có sẵn | Đáp ứng yêu cầu tự xây dựng hệ thống quản lý (không dùng dashboard có sẵn); TypeScript giảm lỗi kiểu dữ liệu API, Recharts vẽ mượt đồ thị cảm biến và Tailwind cho phép thiết kế giao diện SCADA dark-mode rõ nét. |
| **Đóng gói & Triển khai** | **Docker & Docker Compose** | Cài đặt thủ công từng dịch vụ trên máy host | Đóng gói đồng nhất 3 container (`mosquitto`, `backend`, `frontend`) trên mạng bridge riêng `fire_iot_network`, kèm `healthcheck` đảm bảo thứ tự khởi động chuẩn (`mosquitto` → `backend` → `frontend`) chỉ với một lệnh `docker compose up -d --build`. |

---

## 4. Sơ Đồ Triển Khai (Deployment Diagram)

Sơ đồ triển khai mô tả cách phân bổ các thành phần phần mềm lên hạ tầng vật lý (`ESP32-S3`, `IP Camera`), máy chủ `Docker Host` ([deployment/docker-compose.yml](../../deployment/docker-compose.yml)) và các dịch vụ đám mây (`Supabase`, `Telegram`):

![Sơ đồ triển khai hệ thống](../images/05_deployment_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Deployment Diagram)</summary>

```mermaid
flowchart LR
    subgraph HW["<<device>> Physical Hardware & LAN"]
        ESP["<<device>> ESP32-S3 Node<br/>firmware/main.cpp (v1.0.0) + NVS Flash"]
        CAM["<<device>> IP Camera / Smartphone<br/>IP Webcam HTTP (:8081)"]
        PC["<<device>> User Workstation<br/>Browser (React SCADA SPA)"]
    end

    subgraph DOCKER["<<executionEnvironment>> Docker Host (bridge: fire_iot_network)"]
        MOSQ["<<container>> fire_mqtt_broker<br/>eclipse-mosquitto:2.0 (:1883)"]
        BACK["<<container>> fire_fastapi_backend<br/>Python FastAPI / Uvicorn (:8000)"]
        FRONT["<<container>> fire_frontend<br/>Nginx + React Build (:3000 -> 80)"]
    end

    subgraph CLOUD["<<cloud>> External Cloud Services"]
        SUPA["<<cloud>> Supabase Cloud<br/>PostgreSQL + Auth"]
        TEL["<<cloud>> Telegram Cloud<br/>Bot API (HTTPS :443)"]
    end

    ESP <-->|"MQTT TCP/1883 (QoS 1, LWT)"| MOSQ
    PC <-->|"HTTP :3000"| FRONT
    FRONT <-->|"Nginx Proxy /api/v1 -> :8000"| BACK
    MOSQ <-->|"MQTT TCP/1883"| BACK
    CAM -.->|"HTTP Shot/MJPEG :8081"| BACK
    BACK <-->|"HTTPS / SQL"| SUPA
    BACK -->|"HTTPS :443"| TEL
```

</details>

### 4.1. Chi tiết cấu hình triển khai Docker Compose
Theo [deployment/docker-compose.yml](../../deployment/docker-compose.yml) (và file gốc [docker-compose.yml](../../docker-compose.yml)):
- **Mạng nội bộ `fire_iot_network` (driver `bridge`):** Cho phép container `backend` kết nối tới broker qua tên dịch vụ `MQTT_BROKER_HOST=mosquitto` ở cổng `1883`, và `frontend` Nginx proxy các request `/api/v1` sang `http://backend:8000`.
- **Container `fire_mqtt_broker` (`eclipse-mosquitto:2.0`):** Mở cổng `1883`, mount cấu hình read-only [mosquitto.conf](../../deployment/mosquitto/config/mosquitto.conf) và volume `data/`, `log/` để giữ bản tin Retain/persistence khi restart; có `healthcheck` kiểm tra cổng `1883` mỗi `5s`.
- **Container `fire_fastapi_backend`:** Build từ [backend/Dockerfile](../../backend/Dockerfile), nạp biến bí mật từ `.env` (không commit lên Git), chờ `mosquitto` đạt `service_healthy` mới khởi chạy, có `healthcheck` gọi `http://localhost:8000/api/v1/health`.
- **Container `fire_frontend`:** Build đa tầng từ [frontend/Dockerfile](../../frontend/Dockerfile) với `VITE_API_BASE_URL=/api/v1`, phục vụ qua Nginx cổng `3000:80` ([nginx.conf](../../frontend/nginx.conf)) sau khi `backend` đạt `service_healthy`.
