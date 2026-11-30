# 08. Kế Hoạch Kiểm Thử, Đánh Giá Hệ Thống, Chức Năng Nâng Cao & Kịch Bản Demo

Tài liệu này tổng hợp kế hoạch & kết quả kiểm chứng thực tế cho **Mục 7 (Kiểm thử và đánh giá)**, phân tích **Mục 5 (Các chức năng nâng cao)** và chi tiết hóa **Mục 8.4 (Kịch bản Demo sản phẩm 10 bước)** trong đề bài, đồng bộ với [tests/README.md](../../tests/README.md).

---

## 1. Chiến Lược & Môi Trường Kiểm Thử

Hệ thống được kiểm chứng ở **3 tầng độc lập**:
1. **Kiểm thử tự động hóa chức năng & bảo mật (`pytest`):** Sử dụng [tests/conftest.py](../../tests/conftest.py) giả lập `MockSupabase` in-memory, mock MQTT/Telegram và `FastAPI TestClient` để kiểm tra toàn vẹn logic API, RBAC, MQTTWorker và Rule Engine mà không phụ thuộc mạng ngoài (`14/14 PASSED`).
2. **Đo lường hiệu năng & khả năng mở rộng (`benchmark_nfr.py`):** Đo độ trễ xử lý, tỷ lệ mất gói, tải đồng thời `50` node, phục hồi ngắt kết nối MQTT và bộ nhớ đỉnh bằng `tracemalloc`.
3. **Kiểm thử tích hợp phần cứng & dịch vụ thật:** Kết hợp mạch thật `ESP32-S3-DevKitC-1`, Mosquitto Docker, Supabase Cloud, Camera IP và Telegram Bot qua [simulate_device.py](../../tests/simulate_device.py), [test_telegram.py](../../tests/test_telegram.py) và [test_camera_telegram.py](../../tests/test_camera_telegram.py).

---

## 2. Kết Quả Kiểm Thử Chức Năng (Mục 7.1 Đề Bài — `test_functional.py`)

| STT | Quy trình bắt buộc (Mục 7.1) | Ca kiểm thử (`tests/test_functional.py`) | Kết quả kỳ vọng & Đã kiểm chứng | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| 1 | Đăng nhập và phân quyền | `test_01_login_and_rbac_user_management` | Đăng nhập username/email, `/auth/me`, Admin tạo user, đổi role, gán thiết bị, khóa/mở khóa và xóa user. | **PASSED** |
| 2 | Đăng ký, kích hoạt thiết bị | `test_02_device_onboarding_and_provisioning` | Tạo thiết bị mới (`REGISTERED`), sinh `auth_token` riêng và phát lệnh `PROVISION_DEVICE`. | **PASSED** |
| 3 | Thiết bị gửi telemetry | `test_03_device_telemetry_ingestion_and_history` | `MQTTWorker` nhận telemetry, tự chuyển thiết bị sang `ACTIVE`, lưu chuỗi thời gian và trả về lịch sử đúng thứ tự. | **PASSED** |
| 4 | Dashboard cập nhật dữ liệu | `test_04_dashboard_device_list_aggregation` | `GET /devices` tổng hợp đúng `latest_temp`, `latest_gas`, `latest_humidity`, `latest_alarm`. | **PASSED** |
| 5 | Gửi và xác nhận lệnh điều khiển | `test_05_control_commands_and_ack_flow` | Phát lệnh `MUTE_BUZZER`, `UPDATE_THRESHOLD` (cập nhật DB), xử lý phản hồi `ACK` sang `ACKNOWLEDGED` / `FAILED`. | **PASSED** |
| 6 | Phát hiện thiết bị offline | `test_06_offline_detection_via_lwt` | Nhận bản tin LWT `OFFLINE`, cập nhật trạng thái thiết bị, sinh alert `DEVICE_OFFLINE` và gọi thông báo. | **PASSED** |
| 7 | Sinh và xử lý cảnh báo | `test_07_rule_engine_alerts_cooldown_and_acknowledge` | Kích hoạt `FIRE_EMERGENCY` / `SMOKE_WARNING`, kiểm tra Cooldown chống spam và `PUT /alerts/{id}/acknowledge`. | **PASSED** |
| 8 | Khóa hoặc ngừng sử dụng thiết bị | `test_08_device_lifecycle_maintenance_decommission_and_delete` | Chuyển `MAINTENANCE` → `DECOMMISSIONED`; chặn xóa trước khi thu hồi (`409`), cho phép xóa sau khi thu hồi (`200`). | **PASSED** |

---

## 3. Kết Quả Kiểm Thử Bảo Mật (Mục 4.5 Đề Bài — `test_security.py`)

| STT | Kịch bản kiểm thử bảo mật | Ca kiểm thử (`tests/test_security.py`) | Kết quả đã kiểm chứng | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| 1 | `VIEWER` bị chặn thao tác ghi/quản trị | `test_sec_01_viewer_forbidden_on_write_and_admin_endpoints` | `VIEWER` gọi API điều khiển, ACK cảnh báo, sửa camera, quản trị user/device/audit đều bị chặn `403 Forbidden`. | **PASSED** |
| 2 | Cô lập thiết bị theo `OPERATOR` | `test_sec_02_operator_isolated_to_assigned_devices_only` | `OPERATOR` thao tác được trên `ESP32_FIRE_001` (được gán), bị chặn `403` trên `ESP32_FIRE_002` (của người khác). | **PASSED** |
| 3 | Chặn thiết bị chưa đăng ký / đã thu hồi | `test_sec_03_decommissioned_and_unregistered_device_blocked` | Node lạ hoặc đã `DECOMMISSIONED` bị từ chối telemetry MQTT và bị chặn điều khiển (`400 Bad Request`). | **PASSED** |
| 4 | Mật khẩu băm, token sai/hết hạn & tài khoản khóa | `test_sec_04_invalid_expired_missing_token_and_inactive_user_rejected` | Kiểm tra `bcrypt` hash, chặn thiếu/sai/hết hạn JWT (`401`), chặn user bị khóa `is_active=false` (`403`). | **PASSED** |
| 5 | Từ chối dữ liệu đầu vào không hợp lệ | `test_sec_05_invalid_input_and_malformed_telemetry_rejected` | Loại bỏ telemetry ngoài dải vật lý, từ chối action sai & URL camera không an toàn (`422`). | **PASSED** |
| 6 | Admin tự bảo vệ & Audit Log | `test_sec_06_admin_self_protection_and_audit_logging` | Chặn Admin tự khóa/hạ quyền/tự xóa (`400`) và xác minh `GET /audit-logs` ghi nhận đủ thao tác. | **PASSED** |

---

## 4. Kết Quả Đo Lường Chỉ Tiêu Phi Chức Năng (Mục 7.2 Đề Bài — `benchmark_nfr.py`)

Kết quả ghi nhận thực tế khi chạy `python tests/benchmark_nfr.py` trên pipeline xử lý Backend (`MockSupabase` in-memory + `MQTTWorker` + `FastAPI TestClient`):

| Chỉ tiêu phi chức năng (Mục 7.2) | Phương pháp đo | Dữ liệu đo thực tế | Nhận xét & Đánh giá |
| :--- | :--- | :--- | :--- |
| **Độ trễ xử lý Telemetry** | Đo `200` gói qua `MQTTWorker._handle_telemetry` + truy vấn API | Avg: **`0.374 ms`** · p50: **`0.205 ms`** · p95: **`0.330 ms`** · p99: **`4.113 ms`** | Đạt yêu cầu (`< 50 ms`), xử lý nội bộ dưới 1ms ở p95. |
| **Độ trễ lệnh Điều khiển → ACK** | Đo `50` chu trình `POST /control` → `MQTTWorker._handle_ack` | Avg: **`2.477 ms`** · p50: **`2.450 ms`** · p95: **`2.866 ms`** | Đạt yêu cầu (`< 50 ms`), phản hồi trạng thái gần như tức thời. |
| **Tỷ lệ mất bản tin** | Đối chiếu số bản tin phát (`200` gói) và số bản ghi lưu DB | **`0.00%`** (`200/200` bản ghi được lưu đầy đủ) | Đạt `0%` mất gói trên pipeline xử lý. |
| **Khả năng chịu tải & mở rộng** | Giả lập **`50` node** × `10` gói gửi song song bằng `16` threads | **`500/500` gói** hoàn tất trong **`0.293 s`** (~**`1706 msg/s`**) | Đạt; `ThreadPoolExecutor` xử lý tốt tải đồng thời nhiều node. |
| **Phục hồi sau mất & nối lại MQTT** | Gọi `on_disconnect` → `on_connect` kiểm tra re-subscribe | Mất kết nối: `True` → Khôi phục & đăng ký lại `3` topic: `True` | Đạt; Worker tự khôi phục subscription khi Broker phục hồi. |
| **Mức sử dụng bộ nhớ đỉnh** | Đo bằng `tracemalloc` trong suốt quá trình chạy benchmark tải | **`1.54 MB`** (peak memory) | Rất gọn nhẹ và ổn định cho container Backend. |

> **Lưu ý phạm vi đo:** Số liệu benchmark trên được đo ở tầng xử lý Backend in-memory (`tests/benchmark_nfr.py`) để cô lập hiệu năng xử lý của code Backend/Worker không bị nhiễu bởi độ trễ mạng Internet tới Supabase Cloud. Trong triển khai thực tế có kết nối Internet tới Supabase Cloud và mạng LAN Wi-Fi, độ trễ đầu cuối từ cảm biến đến Dashboard dao động trong khoảng dưới `1–2 giây` (phù hợp với chu kỳ đẩy telemetry `1 giây/lần`).

---

## 5. Đánh Giá Chức Năng Nâng Cao & Hướng Phát Triển (Mục 5 Đề Bài)

### 5.1. Các hướng nâng cao đã triển khai trong phiên bản `v1.0.0` (theo Mục 5.3)
- **Edge Computing (0-latency Local Alarm):** Toàn bộ thuật toán đánh giá đa cảm biến (`MQ-2` + `DHT22` + `KY-026` 50Hz) và kích hoạt còi `GPIO 7` chạy trực tiếp trên `ESP32-S3`, đảm bảo hoạt động ngay cả khi mất mạng.
- **Rule Engine phân tầng & Tự động hóa cảnh báo:** Hỗ trợ 3 mức độ rủi ro, cơ chế `Cooldown 60s` và tích hợp dịch vụ bên thứ ba (**Telegram Bot API** + trích xuất frame **IP Camera**).
- **Triển khai bằng Docker & Docker Compose:** Đóng gói hoàn chỉnh 3 dịch vụ `mosquitto`, `backend`, `frontend` kèm Healthcheck.
- **Đánh giá khả năng mở rộng bằng thiết bị mô phỏng:** Giả lập `50` node chạy song song qua `benchmark_nfr.py` và `simulate_device.py`.

### 5.2. Hạn chế hiện tại & Hướng phát triển tiếp theo (OTA & AI — Mục 5.1, 5.2)
1. **Cập nhật Firmware từ xa (OTA — Mục 5.1):** Bổ sung endpoint upload file `.bin` kèm chữ ký SHA-256 trên Backend, phát lệnh MQTT `OTA_UPDATE` xuống `ESP32-S3` dùng `Update.h` (Dual-partition rollback nếu flash lỗi) và ghi nhận kết quả chuyển phiên bản firmware về Backend.
2. **Tích hợp AI gắn với dữ liệu hệ thống (Mục 5.2):**
   - *Phát hiện bất thường chuỗi thời gian:* Huấn luyện mô hình nhẹ (`Isolation Forest` hoặc `LSTM Autoencoder`) trên dữ liệu lịch sử `telemetry` để phát hiện cảm biến `MQ-2` bị trôi nền/hỏng hoặc tốc độ tăng nhiệt bất thường trước khi chạm ngưỡng cứng.
   - *Nhận diện khói/lửa bằng Thị giác máy tính:* Chạy mô hình `YOLOv8-nano` trên Backend đối với ảnh trích xuất từ `IP Camera` để xác nhận chéo cháy thật, loại bỏ triệt để báo động giả.
3. **Bảo mật Production toàn diện:** Bật `HTTPS/TLS` trên Nginx và `MQTTS (8883) + ACL` theo từng `device_id` trên Mosquitto.

---

## 6. Kịch Bản Demo Trực Tiếp Sản Phẩm (10 Bước — Mục 8.4 Đề Bài)

| Bước | Nội dung Demo (theo Mục 8.4) | Thao tác thực hiện trực tiếp | Kết quả kỳ vọng quan sát được |
| :-: | :--- | :--- | :--- |
| **1** | Đăng nhập bằng các vai trò khác nhau | Đăng nhập lần lượt `admin`, `operator`, `viewer` trên `/login`. | Giao diện hiển thị đúng vai trò; chỉ `ADMIN` thấy và vào được trang `/admin`. |
| **2** | Đăng ký hoặc kích hoạt một thiết bị | Vào `/admin` → Tab `DEVICES` → tạo mới hoặc kích hoạt `ESP32_FIRE_001` (`PROVISION_DEVICE`). | Thiết bị xuất hiện với `auth_token` riêng và chuyển sang `ACTIVE` khi ESP32 gửi status/telemetry. |
| **3** | Thiết bị gửi dữ liệu cảm biến | Mở Serial Monitor của `ESP32-S3` đang chạy thật (`115200 baud`). | Log hiển thị định kỳ mỗi `1s` chỉ số `Gas`, `Temp`, `Flame`, `Alarm` và bản tin MQTT telemetry. |
| **4** | Dashboard hiển thị dữ liệu thời gian thực | Mở `/` (`DashboardPage`) và chọn `ESP32_FIRE_001` (`DeviceDetailModal`). | Thẻ thiết bị & biểu đồ Recharts cập nhật chỉ số từng giây; xem được Camera live stream. |
| **5** | Gửi lệnh điều khiển và nhận phản hồi | Bấm `TEST_ALARM` (`10s`) rồi bấm `MUTE_BUZZER` trên Dashboard. | Còi `Active Buzzer` trên mạch hú rồi tắt theo lệnh; bảng lịch sử lệnh chuyển từ `SENT` → `ACKNOWLEDGED`. |
| **6** | Thay đổi cấu hình thiết bị | Cập nhật `smoke_threshold` / `temp_threshold` trên modal điều khiển. | ESP32 nhận lệnh `UPDATE_THRESHOLD`, lưu vào NVS Flash, trả `ACK` và áp dụng ngưỡng mới ngay. |
| **7** | Ngắt kết nối để phát hiện thiết bị offline | Rút cáp nguồn hoặc ngắt Wi-Fi của `ESP32-S3` (hoặc test LWT). | Sau timeout keepalive, Broker phát **LWT**, Dashboard báo `OFFLINE`, bảng `alerts` ghi `DEVICE_OFFLINE` và Telegram nhận cảnh báo. |
| **8** | Kích hoạt một cảnh báo | Đưa tia lửa bật lửa (`15–30cm`) trước `KY-026` hoặc khói/gas nhẹ gần `MQ-2`. | Còi trên mạch hú `0-latency`, `AlarmBanner` đỏ bật trên Web, `alerts` ghi `FIRE_EMERGENCY` và **Telegram nhận tin nhắn kèm ảnh chụp Camera**. |
| **9** | Thử một thao tác không được cấp quyền | Đăng nhập bằng `viewer` hoặc `operator` và thử điều khiển node không được gán / vào `/admin`. | Giao diện chặn hoặc chuyển `/403`; gọi API trực tiếp trả về **`403 Forbidden`**. |
| **10** | Khóa / Decommission & chứng minh không còn kết nối | `ADMIN` chuyển thiết bị sang `DECOMMISSIONED`; thử gửi telemetry giả lập (`simulate_device.py`) và gửi lệnh điều khiển. | `MQTTWorker` log `[SECURITY BLOCK]` từ chối nhận dữ liệu; API điều khiển trả `400`; chỉ sau `DECOMMISSIONED` mới xóa được liên kết thiết bị. |
