# 01. Phân Tích Bài Toán, Yêu Cầu Hệ Thống & Mô Hình Use Case

Tài liệu này trình bày đầy đủ nội dung **Mục 4.1 (Phân tích bài toán)** và hai mô hình thiết kế đầu vào thuộc **Mục 6 (Sơ đồ bối cảnh hệ thống, Sơ đồ Use Case)** cho đề tài **Hệ Thống Cảnh Báo Cháy Thông Minh IoT (Smart Fire Alert System)**.

---

## 1. Bối Cảnh Và Vấn Đề Cần Giải Quyết

Tại các hộ gia đình, nhà trọ, căn hộ chung cư mini và kho hàng nhỏ ở Việt Nam, sự cố cháy nổ thường khởi phát âm ỉ từ rò rỉ khí gas (`LPG`), chập điện gây khói, tăng nhiệt cục bộ hoặc tia lửa nhỏ khi chủ nhà vắng mặt hoặc vào ban đêm. Các giải pháp hiện hành bộc lộ 3 khoảng trống lớn:

1. **Đầu báo cháy/còi hú độc lập truyền thống:** Chỉ phát âm thanh tại chỗ. Khi không có người ở nhà hoặc cửa phòng cách âm đóng kín, không ai nhận được thông báo kịp thời; đồng thời không lưu được lịch sử thông số môi trường để truy vết nguyên nhân sau sự cố.
2. **Phần mềm quản lý/Web App thuần túy:** Chỉ quản lý tài sản, thiết bị hoặc nhật ký trên dữ liệu nhập thủ công; không có khả năng thu thập tín hiệu vật lý liên tục 24/7 và không thể phản ứng tức thời khi xảy ra cháy nổ.
3. **Hệ thống báo cháy chỉ dùng một cảm biến đơn lẻ:** Dễ bị **báo động giả** (như hơi nước/nấu ăn làm kích hoạt cảm biến khói) hoặc **phát hiện chậm** (cảm biến nhiệt độ tăng chậm khi đám cháy mới phát tia lửa).

---

## 2. Tại Sao Cần Giải Pháp IoT Thay Vì Ứng Dụng Web Thông Thường?

| Tiêu chí so sánh | Ứng dụng Web / Phần mềm quản lý thông thường | Giải pháp IoT đầu cuối (Smart Fire Alert) |
| :--- | :--- | :--- |
| **Nguồn dữ liệu đầu vào** | Phụ thuộc con người nhập liệu thủ công hoặc upload file định kỳ. | Vi điều khiển `ESP32-S3` đọc trực tiếp tín hiệu vật lý từ 3 loại cảm biến (`MQ-2`, `DHT22`, `KY-026`) liên tục 24/7 (quét lửa `50Hz`, telemetry `1s/lần`). |
| **Phản ứng khi mất Internet** | Hoàn toàn mất tác dụng khi đứt mạng hoặc server bảo trì. | **Edge Computing (0-latency):** `ESP32-S3` tự đánh giá ngưỡng cháy và kích hoạt còi `Active Buzzer` (`GPIO 7`) ngay lập tức ngay cả khi mất Wi-Fi/Broker. |
| **Điều khiển hai chiều & xác nhận** | Chỉ cập nhật trạng thái trong CSDL logic. | Gửi lệnh điều khiển thực tế xuống cơ cấu chấp hành (`MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD`) kèm phản hồi xác nhận thực thi (`ACK`) lưu vào Flash NVS. |
| **Giám sát tình trạng sống (Liveness)** | Không biết trạng thái kết nối thực tế của điểm đo. | Phát hiện thiết bị mất điện/mất mạng đột ngột qua **MQTT Last Will and Testament (LWT)** và sinh cảnh báo `DEVICE_OFFLINE`. |

---

## 3. Đối Tượng Sử Dụng Và Các Bên Liên Quan

| Nhóm đối tượng | Vai trò trong hệ thống | Nhu cầu & quyền lợi chính |
| :--- | :--- | :--- |
| **Quản trị viên (`ADMIN`)** | Quản trị toàn bộ hạ tầng IoT, người dùng và bảo mật. | Tạo/khóa/phân quyền người dùng, phân công thiết bị cho `OPERATOR`, đăng ký (`onboarding`), cấp phát (`provision`), tạm ngưng bảo trì (`MAINTENANCE`), thu hồi (`DECOMMISSIONED`) thiết bị và kiểm tra `audit_logs`. |
| **Người vận hành / Chủ sở hữu (`OPERATOR`)** | Giám sát và trực tiếp xử lý sự cố tại khu vực được phân công. | Theo dõi chỉ số realtime, xem Camera trực tiếp, nhận cảnh báo Telegram kèm ảnh, gửi lệnh tắt còi tạm thời (`MUTE_BUZZER`), thử còi (`TEST_ALARM`), cập nhật ngưỡng (`UPDATE_THRESHOLD`) và xác nhận xử lý cảnh báo (`ACKNOWLEDGE`) **chỉ đối với thiết bị được gán**. |
| **Người xem (`VIEWER`)** | Thành viên gia đình, bảo vệ hoặc người giám sát chỉ đọc. | Xem Dashboard, biểu đồ telemetry lịch sử, lịch sử cảnh báo và luồng Camera, nhưng **bị chặn hoàn toàn** các thao tác điều khiển hoặc thay đổi cấu hình. |
| **Thiết bị IoT (`ESP32-S3 Node`)** | Nút cảm biến & chấp hành tại hiện trường. | Thu thập dữ liệu, báo động tại chỗ, gửi telemetry/status/ACK qua MQTT và nhận lệnh cấu hình/vòng đời từ xa. |
| **Hệ thống phụ trợ (`IP Camera`, `Telegram`, `Supabase`)** | Xác minh hình ảnh, thông báo di động và lưu trữ bền vững. | Cung cấp snapshot JPEG/stream MJPEG, đẩy cảnh báo khẩn cấp qua Telegram và lưu trữ ACID trên PostgreSQL. |

---

## 4. Mục Tiêu Và Phạm Vi Triển Khai

### 4.1. Mục tiêu của hệ thống
1. **Phát hiện cháy sớm bằng Sensor Fusion:** Kết hợp 3 thông số vật lý (khí gas/khói `MQ-2`, nhiệt độ/độ ẩm `DHT22`, tia lửa hồng ngoại `KY-026`) để phát hiện nhanh và phân tầng mức độ rủi ro (`FIRE_EMERGENCY`, `SMOKE_WARNING`, `HIGH_TEMP_WARNING`).
2. **Đảm bảo an toàn tại chỗ không độ trễ:** Vòng lặp biên trên `ESP32-S3` hú còi ngay tại hiện trường khi có lửa hoặc vượt ngưỡng, không phụ thuộc kết nối Internet.
3. **Giám sát từ xa và cảnh báo đa kênh có xác minh hình ảnh:** Cập nhật giao diện Web SCADA, tự động chụp ảnh từ Camera hiện trường gửi qua **Telegram Bot** với cơ chế chống spam (`Cooldown 60s`).
4. **Quản trị vòng đời & bảo mật đầy đủ:** Áp dụng RBAC 3 vai trò, cô lập phạm vi thiết bị của `OPERATOR`, xác thực JWT, băm mật khẩu `bcrypt`, thu hồi thiết bị (`DECOMMISSIONED`) và lưu vết `audit_logs`.

### 4.2. Phạm vi triển khai
- **Trong phạm vi nguyên mẫu đồ án:**
  - Phần cứng: 1–2 node `ESP32-S3-DevKitC-1` dùng nguồn USB `5V - 2A` cách ly an toàn, tích hợp `MQ-2`, `DHT22`, `KY-026`, `Active Buzzer`, nút `BOOT` và đèn `LED` trạng thái; kết hợp Camera IP / điện thoại chạy `IP Webcam` trong mạng LAN.
  - Phần mềm: Stack Docker Compose (`Mosquitto 2.0`, `FastAPI Backend`, `Nginx + React Frontend`) kết nối `Supabase PostgreSQL` và `Telegram Bot API`.
  - Kiểm thử: Bộ kiểm thử chức năng, bảo mật tự động (`pytest`) và đo lường tải mô phỏng (`50` node đồng thời).
- **Ngoài phạm vi nguyên mẫu (an toàn & giới hạn):**
  - Không đấu nối trực tiếp thiết bị chấp hành công suất lớn vào điện lưới `220V AC` (như máy bơm chữa cháy, van điện từ công nghiệp) nếu chưa có mạch cách ly quang và bảo vệ công nghiệp.
  - Không triển khai cập nhật firmware OTA qua mạng hoặc mô hình AI thị giác máy tính trong phiên bản `v1.0.0` (được định hướng phát triển ở [08-ke-hoach-kiem-thu-danh-gia-va-demo.md](08-ke-hoach-kiem-thu-danh-gia-va-demo.md)).

---

## 5. Các Kịch Bản Sử Dụng Chính

1. **Kịch bản 1 — Onboarding thiết bị & Cấu hình Wi-Fi tại hiện trường:** Kỹ thuật viên cấp nguồn cho `ESP32-S3`, nhấn giữ nút `BOOT` 3 giây để bật Captive Portal (`http://192.168.4.1`), cấu hình Wi-Fi 2.4GHz, IP Broker và ngưỡng; Admin đăng ký thiết bị (`REGISTERED`) trên `/admin`, cấp phát `device_id` + `auth_token` (`PROVISION_DEVICE`) và gán cho `OPERATOR`.
2. **Kịch bản 2 — Giám sát bình thường (Steady-State Monitoring):** Node `ESP32-S3` đọc cảm biến và gửi telemetry mỗi `1 giây` qua MQTT; Backend lưu chuỗi thời gian vào `telemetry`, cập nhật `last_seen` và hiển thị trên Dashboard cùng biểu đồ Recharts.
3. **Kịch bản 3 — Phát hiện cháy & Cảnh báo đa kênh kèm ảnh:** Khi `KY-026` bắt được tia lửa hoặc `MQ-2` + `DHT22` đồng thời vượt ngưỡng, `ESP32-S3` hú còi tại chỗ ngay lập tức (`0ms` trễ mạng); Backend `FireRuleEngine` ghi nhận `FIRE_EMERGENCY` vào bảng `alerts`, trích xuất 1 frame JPEG từ Camera của node đó và gửi tin nhắn HTML + ảnh qua Telegram Bot.
4. **Kịch bản 4 — Xử lý cảnh báo & Điều khiển từ xa kèm ACK:** `OPERATOR` xem Camera xác minh, bấm tắt còi tạm thời (`MUTE_BUZZER` 60s) hoặc điều chỉnh ngưỡng (`UPDATE_THRESHOLD`), rồi nhấn xác nhận xử lý cảnh báo (`ACKNOWLEDGE`). Lệnh đi qua MQTT xuống ESP32-S3, thiết bị lưu Flash NVS và gửi bản tin `ACK` để cập nhật trạng thái lệnh sang `ACKNOWLEDGED`.
5. **Kịch bản 5 — Mất kết nối đột ngột (Offline LWT) & Hoạt động biên độc lập:** Khi rút nguồn hoặc ngắt Wi-Fi của `ESP32-S3`, Broker phát bản tin **LWT (`OFFLINE`)**, Backend đánh dấu thiết bị `OFFLINE`, tạo cảnh báo `DEVICE_OFFLINE` và báo Telegram. Trong lúc mất mạng, ESP32-S3 vẫn tự hú còi nếu phát hiện cháy và tự động kết nối lại khi mạng khôi phục.
6. **Kịch bản 6 — Bảo trì & Thu hồi thiết bị (`DECOMMISSIONED`):** Admin chuyển thiết bị sang `MAINTENANCE` (tạm ngưng báo động khi vệ sinh cảm biến) hoặc `DECOMMISSIONED` (thu hồi vĩnh viễn). Sau khi thu hồi, mọi gói telemetry tiếp theo từ ID đó bị Backend chặn (`SECURITY BLOCK`), API điều khiển trả về `400`, và Admin mới có thể xóa liên kết thiết bị.

---

## 6. Yêu Cầu Chức Năng (Functional Requirements)

| Mã YC | Nhóm chức năng | Mô tả yêu cầu | Thành phần đáp ứng |
| :--- | :--- | :--- | :--- |
| **FR-01** | Thu thập & Xử lý biên | Đọc `MQ-2` (ppm), `DHT22` (°C, %), `KY-026` (lửa IR); gắn `device_id`; hú còi 0-latency tại chỗ; lưu cấu hình NVS Flash và Captive Portal; tự kết nối lại khi mất mạng. | [firmware/src/main.cpp](../../firmware/src/main.cpp) |
| **FR-02** | Truyền thông IoT | Sử dụng MQTT Pub/Sub qua `Mosquitto` với 4 topic (`telemetry`, `status`, `commands`, `ack`), JSON có `timestamp` và đơn vị đo, hỗ trợ QoS 1 và LWT phát hiện offline. | [worker.py](../../backend/app/mqtt/worker.py) |
| **FR-03** | Quản lý người dùng & RBAC | Đăng nhập bằng username/email, xác thực JWT, băm mật khẩu `bcrypt`, quản lý trạng thái khóa/mở tài khoản, phân quyền 3 vai trò (`ADMIN`, `OPERATOR`, `VIEWER`), gán thiết bị cho `OPERATOR`. | [auth.py](../../backend/app/api/v1/endpoints/auth.py), [users.py](../../backend/app/api/v1/endpoints/users.py) |
| **FR-04** | Quản lý vòng đời thiết bị | Hỗ trợ đầy đủ vòng đời (`REGISTERED` → `PROVISIONED` → `ACTIVE` ↔ `OFFLINE`/`MAINTENANCE` → `DECOMMISSIONED` → xóa), cấu hình ngưỡng/camera từ xa, theo dõi phiên bản firmware. | [devices.py](../../backend/app/api/v1/endpoints/devices.py) |
| **FR-05** | Quản lý dữ liệu Telemetry | Tiếp nhận, kiểm tra hợp lệ bằng Pydantic, lưu chuỗi thời gian vào PostgreSQL, truy vấn lịch sử phục vụ vẽ đồ thị trên Dashboard. | [telemetry.py](../../backend/app/api/v1/endpoints/telemetry.py), [mqtt.py](../../backend/app/schemas/mqtt.py) |
| **FR-06** | Giám sát & Cảnh báo | Rule Engine 3 mức (`FIRE_EMERGENCY`, `SMOKE_WARNING`, `HIGH_TEMP_WARNING`) + `DEVICE_OFFLINE`, Cooldown 60s, gửi Telegram kèm ảnh Camera, lưu lịch sử và cho phép `ACKNOWLEDGE`. | [rule_engine.py](../../backend/app/services/rule_engine.py), [alerts.py](../../backend/app/api/v1/endpoints/alerts.py) |
| **FR-07** | Điều khiển cơ cấu chấp hành | Gửi lệnh (`MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD`) có kiểm tra quyền ở Backend, lưu `command_logs` và cập nhật trạng thái `ACK` từ thiết bị. | [control.py](../../backend/app/api/v1/endpoints/control.py) |
| **FR-08** | Giao diện Web SCADA | Giao diện React trực quan gồm Đăng nhập, Dashboard realtime, biểu đồ Recharts, xem Live Camera MJPEG, xử lý cảnh báo, điều khiển thiết bị và trang quản trị `/admin` (User, Device, Audit Log). | [frontend/src/pages/](../../frontend/src/pages) |

---

## 7. Yêu Cầu Phi Chức Năng (Non-Functional Requirements)

| Mã YC | Chỉ tiêu chất lượng | Mục tiêu thiết kế |
| :--- | :--- | :--- |
| **NFR-01** | **Độ trễ báo động tại chỗ** | `< 100 ms` từ thời điểm cảm biến `KY-026` (quét 50Hz / 20ms, xác nhận 40ms) phát hiện lửa đến khi còi `GPIO 7` kêu (không phụ thuộc mạng). |
| **NFR-02** | **Độ trễ xử lý Backend** | Thời gian xử lý gói telemetry từ `MQTTWorker` vào DB và sẵn sàng trên API `< 50 ms`; thời gian phát lệnh điều khiển → ghi nhận `ACK` `< 50 ms` (trên pipeline xử lý nội bộ). |
| **NFR-03** | **Độ tin cậy truyền thông** | Tỷ lệ mất gói tin `= 0%` ở điều kiện mạng ổn định với MQTT QoS 1 cho lệnh/trạng thái; tự động retry ghi DB `3` lần và tự reconnect Wi-Fi/MQTT khi mạng gián đoạn. |
| **NFR-04** | **Khả năng mở rộng (Scalability)** | Backend sử dụng `ThreadPoolExecutor` xử lý đồng thời tối thiểu `50` node thiết bị gửi bản tin song song mà không nghẽn luồng MQTT chính. |
| **NFR-05** | **Bảo mật & Kiểm toán** | Mật khẩu băm `bcrypt`, token JWT có thời hạn (`24h`), kiểm tra quyền ở Backend (trả `401`/`403`), thiết bị có `auth_token` riêng, ghi `audit_logs` cho thao tác quản trị, không lộ bí mật trên GitHub. |
| **NFR-06** | **Tính khả dụng & Triển khai** | Đóng gói toàn bộ dịch vụ bằng Docker Compose kèm Healthcheck (`mosquitto`, `backend`, `frontend`) và chính sách `restart: unless-stopped`. |

---

## 8. Các Ràng Buộc Và Tiêu Chí Đánh Giá Thành Công

### 8.1. Các ràng buộc của hệ thống
- **Chi phí:** Giới hạn dưới `500.000 VNĐ/node` để phù hợp triển khai thực tế cho hộ gia đình/phòng trọ (thực tế đạt **~349.000 VNĐ/node** theo [hardware/README.md](../../hardware/README.md)).
- **Năng lượng & Phần cứng:** Cuộn nung `MQ-2` tiêu thụ ~150mA ở `5V`, nên toàn node yêu cầu bộ nguồn cách ly tối thiểu `5V – 1.5A/2A` (không chạy bằng pin cúc áo hay cổng USB yếu).
- **Mạng:** `ESP32-S3` chỉ hỗ trợ Wi-Fi chuẩn `2.4GHz` (không kết nối được băng tần `5GHz`).
- **An toàn & Quyền riêng tư:** Sử dụng nguồn DC điện áp thấp (`5V / 3.3V`), không đấu tải `220V AC`; Camera chỉ xem được qua proxy Backend có xác thực JWT và chỉ chụp ảnh khi có cảnh báo hoặc test chủ động.

### 8.2. Tiêu chí đánh giá mức độ thành công của sản phẩm
1. Hệ thống chạy hoàn chỉnh **End-to-End** trên phần cứng `ESP32-S3` thật: cảm biến → MQTT → Backend/DB → Dashboard → điều khiển còi/ngưỡng → `ACK`.
2. Vượt qua **100% kịch bản kiểm thử chức năng (`8/8`)** và **kiểm thử bảo mật (`6/6`)** trong bộ `pytest`.
3. Đạt các ngưỡng định lượng trong `tests/benchmark_nfr.py` (độ trễ xử lý `< 50ms`, tỷ lệ mất gói `0%`, chịu tải `50` node song song, phục hồi reconnect MQTT).
4. Thực hiện thành công đầy đủ **10 bước Demo trực tiếp** theo Mục 8.4 của đề bài.

---

## 9. Sơ Đồ Bối Cảnh Hệ Thống (System Context Diagram)

Sơ đồ bối cảnh xác định ranh giới giữa **Smart Fire Alert IoT System** với các tác nhân con người (`Admin`, `Operator`, `Viewer`) và các hệ thống bên ngoài (`ESP32-S3 IoT Nodes`, `IP Camera`, `Telegram Bot API`, `Supabase PostgreSQL Cloud`).

![Sơ đồ bối cảnh hệ thống](../images/01_system_context_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (System Context Diagram)</summary>

```mermaid
flowchart TB
    ADMIN["Admin<br/>(Quản trị viên)"]
    OPERATOR["Operator<br/>(Người vận hành thiết bị được gán)"]
    VIEWER["Viewer<br/>(Người xem chỉ đọc)"]

    SYS["<<system>><br/>Smart Fire Alert IoT System<br/>(ESP32-S3 + Mosquitto + FastAPI + Web SCADA)"]

    NODES["<<external system>><br/>ESP32-S3 IoT Nodes<br/>(MQ-2, DHT22, KY-026, Active Buzzer)"]
    CAM["<<external system>><br/>IP Camera / IP Webcam<br/>(:8081 HTTP Snapshot / MJPEG)"]
    TG["<<external system>><br/>Telegram Bot API<br/>(HTTPS :443)"]
    DB["<<external system>><br/>Supabase PostgreSQL Cloud<br/>(Database & Auth)"]

    ADMIN <-->|"Quản lý User/RBAC, Onboarding,<br/>Lifecycle, Audit Log (HTTPS/REST)"| SYS
    OPERATOR <-->|"Giám sát node được gán, Điều khiển,<br/>Xác nhận cảnh báo (HTTPS/REST)"| SYS
    SYS -->|"Dashboard realtime, Biểu đồ,<br/>Cảnh báo, Camera (HTTPS/REST)"| VIEWER

    NODES <-->|"Telemetry, Status/LWT, ACK & Commands<br/>(MQTT TCP/1883)"| SYS
    CAM -->|"Snapshot JPEG & Stream MJPEG"| SYS
    SYS -->|"Cảnh báo khẩn cấp + Ảnh hiện trường"| TG
    SYS <-->|"Lưu trữ ACID & Xác thực (SQL/REST)"| DB
```

</details>

---

## 10. Sơ Đồ Use Case Và Đặc Tả Trường Hợp Sử Dụng

### 10.1. Sơ đồ Use Case tổng quát (UML 2.5)

![Sơ đồ Use Case hệ thống](../images/02_use_case_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Use Case Overview)</summary>

```mermaid
flowchart LR
    V["Viewer"]
    O["Operator"]
    A["Admin"]
    D["ESP32-S3 Device"]
    C["IP Camera"]
    T["Telegram Bot"]

    O -->|"extends"| V
    A -->|"extends"| O

    subgraph SYS["Smart Fire Alert IoT System"]
        UC1(["Login / Authenticate"])
        UC2(["View Realtime Dashboard & Charts"])
        UC3(["View Alert History"])
        UC4(["View Live Camera Stream"])
        UC5(["Send Control Commands"])
        UC6(["Verify RBAC & Device Ownership"])
        UC7(["Acknowledge Fire Alert"])
        UC8(["Link / Unlink Camera"])
        UC9(["Manage Users & RBAC Roles"])
        UC10(["Assign Devices to Operator"])
        UC11(["Onboard & Provision Device"])
        UC12(["Manage Device Lifecycle"])
        UC13(["View Security Audit Logs"])
        UC14(["Publish Sensor Telemetry & Heartbeat"])
        UC15(["Detect Fire & Trigger Edge Alarm"])
        UC16(["Evaluate Rule Engine & Send Telegram Alert"])
        UC17(["Capture Camera Snapshot"])
        UC18(["Detect Offline Device via LWT"])

        UC5 -.->|"<<include>>"| UC6
        UC16 -.->|"<<include>>"| UC17
    end

    V --- UC1
    V --- UC2
    V --- UC3
    V --- UC4
    O --- UC5
    O --- UC7
    O --- UC8
    A --- UC9
    A --- UC10
    A --- UC11
    A --- UC12
    A --- UC13
    D --- UC14
    D --- UC15
    D --- UC18
    UC17 --- C
    UC16 --- T
    UC18 --- T
```

</details>

### 10.2. Bảng đặc tả các Use Case cốt lõi

| Mã UC | Tên Use Case | Tác nhân chính | Tiền điều kiện | Luồng sự kiện chính & Hậu điều kiện |
| :--- | :--- | :--- | :--- | :--- |
| **UC-01** | Đăng nhập & Xác thực | `Viewer`, `Operator`, `Admin` | Có tài khoản hợp lệ (`is_active = true`). | Nhập `username` hoặc `email` + `password` → Backend kiểm tra `bcrypt` hash → trả về JWT (`24h`) và thông tin vai trò. |
| **UC-02** | Giám sát Dashboard & Lịch sử | `Viewer`, `Operator`, `Admin` | Đã đăng nhập (có JWT). | Xem thẻ trạng thái thiết bị (`ONLINE`/`OFFLINE`/`MAINTENANCE`), biểu đồ Recharts `MQ-2`/`DHT22`, xem Camera MJPEG qua proxy JWT và bảng cảnh báo. |
| **UC-03** | Điều khiển thiết bị từ xa | `Operator` (được gán), `Admin` | Thiết bị không ở trạng thái `DECOMMISSIONED`. | Chọn `MUTE_BUZZER` / `TEST_ALARM` / `UPDATE_THRESHOLD` → Backend kiểm tra `require_roles` + `ensure_device_access` → ghi `command_logs` (`SENT`) → phát MQTT → ESP32 thực thi & gửi `ACK` → cập nhật `ACKNOWLEDGED`. |
| **UC-04** | Xử lý & Xác nhận cảnh báo | `Operator` (được gán), `Admin` | Có bản ghi `alerts` trạng thái `TRIGGERED`. | Nhấn xác nhận cảnh báo (`PUT /alerts/{id}/acknowledge`) → Backend cập nhật `status = ACKNOWLEDGED`, `acknowledged_by`, `resolved_at` và ghi `audit_logs`. |
| **UC-05** | Phát hiện cháy tại biên & Cảnh báo đa kênh | `ESP32-S3`, `IP Camera`, `Telegram Bot` | Thiết bị ở trạng thái `ACTIVE`. | `ESP32-S3` phát hiện lửa/khói/nhiệt vượt ngưỡng → hú còi `GPIO 7` tại chỗ (`0ms`) → gửi MQTT telemetry → `FireRuleEngine` ghi bảng `alerts`, chụp snapshot Camera và gửi ảnh + HTML qua Telegram (cooldown `60s`). |
| **UC-06** | Phát hiện thiết bị mất kết nối (LWT) | `ESP32-S3`, `Mosquitto`, `Telegram Bot` | Thiết bị đã kết nối MQTT có đăng ký LWT. | Thiết bị mất điện/mất Wi-Fi → Broker tự phát bản tin LWT `OFFLINE` → Backend chuyển trạng thái sang `OFFLINE`, tạo alert `DEVICE_OFFLINE` và gửi Telegram. |
| **UC-07** | Quản lý người dùng & Phân quyền | `Admin` | Đăng nhập với vai trò `ADMIN`. | Tạo tài khoản, đổi role, khóa/mở khóa, xóa user (chặn tự thao tác chính mình), gán/hủy gán thiết bị cho `OPERATOR`; mọi thao tác ghi `audit_logs`. |
| **UC-08** | Onboarding, Provision & Vòng đời thiết bị | `Admin` | Đăng nhập với vai trò `ADMIN`. | Đăng ký thiết bị mới (`REGISTERED`, sinh `auth_token` riêng), cấp phát ID (`PROVISION_DEVICE`), chuyển `ACTIVE`/`MAINTENANCE`/`DECOMMISSIONED` và chỉ cho xóa sau khi đã `DECOMMISSIONED`. |
