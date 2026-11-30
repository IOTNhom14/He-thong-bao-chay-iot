# Bộ Kiểm Thử & Đo Lường Hệ Thống (`tests/`)

Thư mục này chứa toàn bộ kịch bản kiểm thử tự động (chức năng & bảo mật), kịch bản đo lường chỉ tiêu phi chức năng (NFR) và các script giả lập phần cứng / cảnh báo Telegram + Camera.

---

## 1. Danh Sách Các Tệp Kiểm Thử

| Tệp | Mục đích | Yêu cầu dịch vụ ngoài |
| :--- | :--- | :--- |
| [conftest.py](conftest.py) | `MockSupabase` in-memory + mock MQTT/Telegram + FastAPI `TestClient` + dữ liệu seed (`admin`, `operator`, `viewer`, `ESP32_FIRE_001`, `ESP32_FIRE_002`) | Không |
| [test_functional.py](test_functional.py) | Kiểm thử tự động **8 quy trình chức năng bắt buộc (Mục 7.1 đề bài)** | Không |
| [test_security.py](test_security.py) | Kiểm thử tự động **6 kịch bản bảo mật (Mục 4.5 đề bài)** | Không |
| [benchmark_nfr.py](benchmark_nfr.py) | Đo lường độ trễ telemetry, độ trễ lệnh điều khiển, tỷ lệ mất gói, tải 50 node đồng thời & phục hồi MQTT (Mục 7.2 đề bài) | Không |
| [simulate_device.py](simulate_device.py) | Giả lập ESP32 gửi gói tin `status` ONLINE và `telemetry` vượt ngưỡng qua MQTT Broker | Có (Mosquitto) |
| [test_telegram.py](test_telegram.py) | Kiểm thử gửi tin nhắn cảnh báo HTML tới Telegram Bot API | Có (`TELEGRAM_*`) |
| [test_camera_telegram.py](test_camera_telegram.py) | Kiểm thử trích xuất frame ảnh JPEG từ Camera IP / MJPEG và gửi ảnh lên Telegram | Có (Camera + Telegram) |

---

## 2. Hướng Dẫn Chạy Kiểm Thử Tự Động (Pytest & NFR Benchmark)

Tạo môi trường ảo Python và cài đặt thư viện từ `backend/requirements.txt`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

Chạy toàn bộ **14 test cases chức năng & bảo mật**:

```bash
pytest tests/test_functional.py tests/test_security.py -v
```

Chạy đo lường **chỉ tiêu phi chức năng (NFR Benchmark)**:

```bash
python tests/benchmark_nfr.py
```

---

## 3. Tóm Tắt Các Kịch Bản Đã Kiểm Thử

### A. Kiểm thử chức năng (`tests/test_functional.py` — Mục 7.1)
1. `test_01_login_and_rbac_user_management`: Đăng nhập bằng username/email, `/auth/me`, Admin tạo/sửa vai trò/gán thiết bị/khóa-mở khóa/xóa người dùng.
2. `test_02_device_onboarding_and_provisioning`: Đăng ký thiết bị mới (`REGISTERED`), sinh `auth_token` riêng và phát lệnh `PROVISION_DEVICE`.
3. `test_03_device_telemetry_ingestion_and_history`: Nhận telemetry qua MQTT, tự động chuyển `ACTIVE`, lưu time-series và truy vấn lịch sử đúng thứ tự thời gian.
4. `test_04_dashboard_device_list_aggregation`: Tổng hợp danh sách thiết bị kèm chỉ số đo gần nhất (`latest_temp`, `latest_gas`, `latest_humidity`, `latest_alarm`).
5. `test_05_control_commands_and_ack_flow`: Phát lệnh `MUTE_BUZZER`, `UPDATE_THRESHOLD` (cập nhật DB) và xử lý phản hồi `ACK` (`ACKNOWLEDGED` / `FAILED`).
6. `test_06_offline_detection_via_lwt`: Nhận bản tin LWT `OFFLINE`, cập nhật trạng thái thiết bị, tạo cảnh báo `DEVICE_OFFLINE` và gửi thông báo.
7. `test_07_rule_engine_alerts_cooldown_and_acknowledge`: Đánh giá `FIRE_EMERGENCY`, `SMOKE_WARNING`, cơ chế cooldown chống spam, và xác nhận xử lý cảnh báo (`ACKNOWLEDGED`).
8. `test_08_device_lifecycle_maintenance_decommission_and_delete`: Chuyển `MAINTENANCE` → `DECOMMISSIONED`, chặn xóa khi chưa thu hồi (`409 Conflict`), cho phép xóa sau khi đã thu hồi.

### B. Kiểm thử bảo mật (`tests/test_security.py` — Mục 4.5)
1. `test_sec_01_viewer_forbidden_on_write_and_admin_endpoints`: Chặn `VIEWER` (`403 Forbidden`) khi điều khiển, xác nhận cảnh báo, sửa camera, quản trị user/device/audit.
2. `test_sec_02_operator_isolated_to_assigned_devices_only`: `OPERATOR` chỉ thao tác được trên thiết bị được phân công (`ESP32_FIRE_001`), bị chặn `403` trên thiết bị của người khác (`ESP32_FIRE_002`).
3. `test_sec_03_decommissioned_and_unregistered_device_blocked`: Chặn thiết bị chưa đăng ký hoặc đã `DECOMMISSIONED` đẩy dữ liệu MQTT và chặn gửi lệnh điều khiển (`400`).
4. `test_sec_04_invalid_expired_missing_token_and_inactive_user_rejected`: Kiểm tra mật khẩu băm `bcrypt`, chặn thiếu token, token sai/hết hạn (`401`) và tài khoản bị vô hiệu hóa (`403`).
5. `test_sec_05_invalid_input_and_malformed_telemetry_rejected`: Từ chối dữ liệu cảm biến ngoài dải vật lý, action không hợp lệ (`422`), URL camera không an toàn (`422`).
6. `test_sec_06_admin_self_protection_and_audit_logging`: Chặn Admin tự khóa/hạ quyền/tự xóa (`400`) và kiểm tra ghi nhận/truy vấn `audit_logs`.

---

## 4. Kết Quả Kiểm Chứng Thực Tế (Mock In-Memory Pipeline)

Kết quả ghi nhận khi chạy `.venv/bin/pytest tests/test_functional.py tests/test_security.py -v` và `.venv/bin/python tests/benchmark_nfr.py`:

- **Kiểm thử tự động (`pytest`):** **14/14 PASSED** (`8` functional + `6` security) trong `13.11s`.
- **Đo lường chỉ tiêu phi chức năng (`benchmark_nfr.py`):**

| Chỉ tiêu đo | Phương pháp đo | Kết quả đo thực tế | Đánh giá |
| :--- | :--- | :--- | :--- |
| Độ trễ xử lý Telemetry (200 gói) | `MQTTWorker._handle_telemetry` + API query (in-memory DB) | Avg: **0.374 ms** · p50: **0.205 ms** · p95: **0.330 ms** · p99: **4.113 ms** | Đạt (< 50 ms) |
| Độ trễ lệnh Điều khiển → ACK (50 lệnh) | `POST /control` → `_handle_ack` (in-memory DB) | Avg: **2.477 ms** · p50: **2.450 ms** · p95: **2.866 ms** | Đạt (< 50 ms) |
| Tỷ lệ mất bản tin (200 gói liên tiếp) | So sánh số gói gửi và bản ghi lưu DB | **0.00%** (200/200 bản ghi) | Đạt (0% mất gói) |
| Khả năng mở rộng đa thiết bị (50 node) | 50 node × 10 gói gửi đồng thời (16 threads) | **500/500 gói** trong **0.293s** (~**1706 msg/s**) | Đạt |
| Phục hồi kết nối MQTT | `on_disconnect` → `on_connect` re-subscribe | Mất kết nối: `True` → Khôi phục & đăng ký lại 3 topics: `True` | Đạt |
| Mức sử dụng bộ nhớ (Peak Memory) | `tracemalloc` trong quá trình chạy tải | **1.54 MB** | Ổn định |

