# 03. Thiết Kế Phần Cứng & Firmware Nhúng (ESP32-S3)

Tài liệu này mô tả chi tiết **Mục 4.2 (Thiết bị IoT)** và hai sơ đồ bắt buộc trong **Mục 6 (Sơ đồ khối phần cứng, Sơ đồ kết nối cảm biến và cơ cấu chấp hành)**, đồng bộ 100% với [hardware/README.md](../../hardware/README.md) và [firmware/src/main.cpp](../../firmware/src/main.cpp).

---

## 1. Sơ Đồ Khối Phần Cứng (Hardware Block Diagram)

Mỗi Node cảm biến báo cháy sử dụng vi điều khiển trung tâm **ESP32-S3-DevKitC-1** kết hợp 3 cảm biến đầu vào (`MQ-2`, `KY-026`, `DHT22`), nút nhấn vật lý `BOOT`, đèn `LED` trạng thái và cơ cấu chấp hành `Active Buzzer`:

![Sơ đồ khối phần cứng Node ESP32-S3](../../hardware/images/hardware_block_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (Hardware Block Diagram)</summary>

```mermaid
flowchart LR
    PSU["Nguồn USB 5V - 2A<br/>(Cách ly an toàn)"] -->|"5V DC"| MQ2["Cảm biến Khói/Gas MQ-2<br/>(Cuộn nung 5V)"]
    PSU -->|"5V -> LDO 3.3V"| MCU["ESP32-S3-DevKitC-1<br/>(Wi-Fi 2.4GHz + NVS Flash)"]

    MQ2 -->|"A0 Analog (GPIO 4)"| MCU
    KY026["Cảm biến Lửa KY-026<br/>(3.3V - 5V)"] -->|"D0 Digital 50Hz (GPIO 5)"| MCU
    DHT22["Cảm biến Nhiệt Ẩm DHT22<br/>(3.3V)"] <-->|"DATA 1-Wire (GPIO 6)"| MCU
    BOOT["Nút nhấn BOOT<br/>(GPIO 0 - Giữ 3s AP Mode)"] -->|"INPUT_PULLUP"| MCU

    MCU -->|"GPIO 7 (Drive 40mA)"| BUZ["Còi Active Buzzer<br/>(Báo động tại chỗ)"]
    MCU -->|"GPIO 2"| LED["Status LED<br/>(Chỉ thị vòng đời)"]
    MCU <-->|"Wi-Fi MQTT TCP/1883"| BROKER["MQTT Broker & Backend"]
```

</details>

---

## 2. Sơ Đồ Kết Nối Cảm Biến, Cơ Cấu Chấp Hành & Bảng Phân Chân GPIO

![Sơ đồ nối dây chi tiết ESP32-S3](../../hardware/images/wiring_diagram.png)

### 2.1. Bảng phân chân GPIO chính thức trong Firmware

| Chân ESP32-S3 | Hằng số trong `main.cpp` | Chế độ chân | Linh kiện kết nối | Chân Module | Vai trò & Mức logic |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`GPIO 0`** | `BOOT_BTN_PIN` | `INPUT_PULLUP` | Nút nhấn `BOOT` onboard | — | Nhấn giữ **`LOW` ≥ 3 giây** để bật Wi-Fi AP Captive Portal (`192.168.4.1`). |
| **`GPIO 2`** | `STATUS_LED_PIN` | `OUTPUT` | Đèn LED chỉ thị trạng thái | — | Sáng đứng (`ACTIVE` + MQTT connected), nháy nhanh `200ms` (mất MQTT), nháy chậm `2s` (`MAINTENANCE`), tắt (`DECOMMISSIONED`). |
| **`GPIO 4`** | `MQ2_PIN` | `ADC1_CH3` (12-bit) | Cảm biến khói/gas **MQ-2** | `A0` | Đọc giá trị `0–4095`, lấy trung bình `10` mẫu và quy đổi sang nồng độ `ppm`. |
| **`GPIO 5`** | `FLAME_PIN` | `INPUT_PULLUP` | Cảm biến lửa IR **KY-026** | `D0` | Quét `50Hz` (`20ms/lần`); mức **`LOW` 2 lần liên tiếp (40ms)** xác nhận có tia lửa. |
| **`GPIO 6`** | `DHTPIN` | Digital 1-Wire | Cảm biến nhiệt ẩm **DHT22** | `DATA` | Đọc chu kỳ `2.5 giây/lần` qua thư viện `DHTesp`. |
| **`GPIO 7`** | `BUZZER_PIN` | `OUTPUT` (`GPIO_DRIVE_CAP_3`) | **Active Buzzer** 3.3V–5V | `S` / `+` | Xuất **`HIGH` (3.3V, drive max 40mA)** khi kích hoạt báo động cục bộ hoặc `TEST_ALARM`. |
| **`5V / VIN`** | — | Nguồn 5V DC | **MQ-2** | `VCC` | Cấp nguồn cho cuộn nung (heater) của cảm biến MQ-2. |
| **`3V3`** | — | Nguồn 3.3V DC | **DHT22**, **KY-026** | `VCC` | Cấp nguồn logic 3.3V chuẩn ESP32-S3. |
| **`GND`** | — | Mass chung | Tất cả module | `GND` / `-` | Bắt buộc nối chung mass để đảm bảo chuẩn mức tín hiệu. |

---

## 3. Danh Sách Linh Kiện (BOM) & Phân Tích Công Suất

Chi tiết đầy đủ đơn giá và quy trình lắp ráp xem tại [hardware/README.md](../../hardware/README.md). Tóm tắt thông số kỹ thuật cho **01 Node phần cứng**:

- **Tổng chi phí ước tính:** **~349.000 VNĐ/node** (gồm `ESP32-S3-DevKitC-1`, `MQ-2`, `DHT22`, `KY-026`, `Active Buzzer`, Breadboard 830 lỗ, dây Dupont, Adapter USB `5V - 2A`). Camera hiện trường tận dụng điện thoại cũ chạy `IP Webcam` hoặc `ESP32-CAM`.
- **Ước tính dòng tiêu thụ:**
  - Chế độ bình thường: **~261.5 mA (~1.31 W)** (trong đó cuộn nung `MQ-2` chiếm ~150 mA liên tục, `ESP32-S3` Wi-Fi STA ~95 mA).
  - Chế độ cực đại (phát Wi-Fi + hú còi): **~462.5 mA (~2.31 W)**.
  - **Kết luận thiết kế nguồn:** Bắt buộc dùng Adapter USB cách ly `5V ≥ 1.5A – 2A` để tránh sụt áp gây reset brownout cho ESP32-S3.

---

## 4. Thiết Kế Kiến Trúc Firmware (`firmware/src/main.cpp` — `v1.0.0`)

Firmware được biên dịch bằng **PlatformIO** trên nền tảng `espressif32` ([firmware/platformio.ini](../../firmware/platformio.ini)) với các thư viện `DHTesp`, `PubSubClient` (buffer `512 bytes`), `ArduinoJson`, `Preferences` (NVS Flash), `WebServer` và `DNSServer`.

### 4.1. Thuật toán đọc cảm biến & Chống nhiễu tại biên
1. **Cảm biến khói/gas `MQ-2` (`readFilteredGasPpm`):**
   - Mỗi chu kỳ `1s`, lấy trung bình **10 mẫu ADC 12-bit** liên tiếp (`delay(2)` mỗi mẫu) để triệt tiêu nhiễu gai điện áp.
   - Quy đổi sang đơn vị `ppm`: `ppm = (avgRaw / 4095.0) * 1800.0 + 100.0` (làm tròn 1 chữ số thập phân).
   - **Tự hiệu chuẩn mức nền (`calibrateSensorsBaseline`):** Khi khởi động hoặc nhận lệnh `RECALIBRATE_SENSORS`, thiết bị đo 8 mẫu lấy giá trị nền `baselineGasPpm` và tự đặt ngưỡng `gasThresholdPpm = baselineGasPpm + GAS_DELTA_TRIGGER` (`55.0 ppm`), đồng thời lưu vào Flash NVS.
2. **Cảm biến lửa hồng ngoại `KY-026` (`pollDigitalFlameSensorFast`):**
   - Quét non-blocking ở tần số **`50Hz` (`20ms/lần`)** trên `GPIO 5`.
   - Để chống nhiễu xung ngắn, đòi hỏi chân `D0` ở mức `LOW` **2 lần quét liên tiếp (`40ms`)** mới bật `flameDetected = true` và gọi ngay `evaluateEdgeAlarmLogic()`.
   - Áp dụng **chốt giữ báo động `FLAME_HOLD_MS = 4000ms` (4 giây)** để đảm bảo các gói telemetry chu kỳ `1s` chắc chắn ghi nhận được sự kiện tia lửa ngay cả khi ngọn lửa chớp tắt nhanh.
3. **Cảm biến nhiệt độ/độ ẩm `DHT22`:** Đọc non-blocking mỗi **`2.5 giây/lần`** để phù hợp tốc độ lấy mẫu phần cứng của cảm biến AM2302 (`0.5Hz`), tránh lỗi timeout đọc lặp.

### 4.2. Thuật toán báo động tại biên không độ trễ (Zero-Latency Edge Logic)
Hàm `evaluateEdgeAlarmLogic()` và `updateBuzzerSiren()` hoạt động hoàn toàn độc lập với Wi-Fi/MQTT:
- **Điều kiện kích hoạt (`dangerCondition`):**
  $$\text{dangerCondition} = (\text{flameDetected}) \;\lor\; (\text{currentGasPpm} \ge \text{gasThresholdPpm}) \;\lor\; (\text{currentTemp} \ge \text{tempThresholdC})$$
- **Điều kiện hú còi thực tế (`shouldRing`):**
  $$\text{shouldRing} = (\text{lifecycleState} == \text{STATE\_ACTIVE}) \;\land\; (\text{dangerCondition} \lor \text{isTestAlarmActive}) \;\land\; (!\text{isMuted})$$
- Khi `shouldRing == true`, chân `GPIO 7` xuất mức `HIGH` (`3.3V`, `GPIO_DRIVE_CAP_3` 40mA) tức thì (`< 50ms` từ lúc có tia lửa). Khi hết thời gian `MUTE_BUZZER` hoặc `TEST_ALARM`, thiết bị tự khôi phục trạng thái không cần lệnh từ Server.

### 4.3. Quản lý cấu hình bền vững (NVS Flash) & Wi-Fi Captive Portal
- **Namespace `fire_iot` trong NVS Flash:** Lưu `dev_id`, `token`, 3 cặp Wi-Fi (`ssid`/`pass`, `ssid2`/`pass2`, `ssid3`/`pass3`), `broker`, `port`, `m_user`, `m_pass`, `state` (vòng đời), `gas_thr`, `temp_thr`. Mọi cấu hình không bị mất khi mất điện.
- **Captive Portal Onboarding (`http://192.168.4.1`):**
  - Tự bật khi không kết nối được cả 3 Wi-Fi hoặc khi người dùng nhấn giữ nút `BOOT` (`GPIO 0`) **`≥ 3 giây`**.
  - Phát điểm truy cập `FireAlert-Node-{device_id}` kèm `DNSServer` chuyển hướng mọi OS probe (`/generate_204`, `/hotspot-detect.html`, `/ncsi.txt`, ...) về giao diện web cấu hình trực quan ngay trên ESP32.

### 4.4. Xử lý mất kết nối & Tự động khôi phục mạng
- **Wi-Fi Failover:** Thử lần lượt tối đa `3` SSID đã lưu trong NVS khi khởi động; khi mất kết nối trong quá trình chạy, cứ mỗi `30s` tự động xoay vòng thử lại các SSID dự phòng (`activeWifiSlot`), đồng thời vẫn duy trì Edge Alarm 100% bình thường.
- **MQTT Reconnect & LWT:** Khi có Wi-Fi mà mất Broker, `connectMQTT()` thử kết nối lại mỗi `3s` (non-blocking), đăng ký lại topic `commands` (`QoS 1`) và phát lại trạng thái `ONLINE` (Retain) ngay khi nối lại thành công.
- **Đồng bộ thời gian NTP:** Gọi `configTime(7 * 3600, 0, "pool.ntp.org", "time.nist.gov")` để gắn Unix epoch timestamp chính xác vào gói telemetry.

### 4.5. Bảng các lệnh điều khiển Firmware hỗ trợ (`mqttCallback`)

| Action | Tham số (`params`) | Hành vi thực thi trên ESP32-S3 |
| :--- | :--- | :--- |
| `MUTE_BUZZER` | `duration_sec` (mặc định `60`) | Tắt còi tạm thời trong `duration_sec` giây (`isMuted = true`), tự mở lại khi hết giờ; gửi `ACK`. |
| `TEST_ALARM` | `duration_sec` (mặc định `10`) | Hú còi kiểm tra phần cứng trong `duration_sec` giây (từ chối `FAILED` nếu đang `DECOMMISSIONED`). |
| `UPDATE_THRESHOLD` | `smoke_threshold`, `temp_threshold` | Cập nhật ngưỡng mới, ghi vào NVS Flash, đánh giá lại Edge Logic; gửi `ACK`. |
| `ACKNOWLEDGE_ALARM` | — | Tạm ngắt còi `30s`, xóa chốt lửa hiện tại và đồng bộ trạng thái đã xử lý. |
| `SET_LIFECYCLE` / `SET_DEVICE_STATE` / `ENABLE_DEVICE` / `DISABLE_DEVICE` / `DECOMMISSION_DEVICE` | `state` (`ACTIVE` / `MAINTENANCE` / `DECOMMISSIONED`) hoặc `enabled` | Chuyển trạng thái vòng đời, lưu NVS, ngắt còi & ngừng đẩy telemetry nếu là `MAINTENANCE` hoặc `DECOMMISSIONED`, phát lại `status` lên MQTT. |
| `PROVISION_DEVICE` | `new_device_id`, `device_token` | Ghi đè `cfgDeviceId` và `cfgDeviceToken` vào NVS, trả `ACK`, ngắt kết nối MQTT và tự kết nối lại bằng định danh mới. |
| `RECALIBRATE_SENSORS` | — | Đo lại mức nền `MQ-2` (8 mẫu) và cập nhật ngưỡng mới vào NVS. |
| `FACTORY_RESET` | — | Xóa trắng namespace `fire_iot` trong NVS và `ESP.restart()`. |
| `DISCONNECT_WIFI` | — | Ngắt Wi-Fi STA tạm thời và bật AP Captive Portal phục vụ cấu hình lại tại chỗ. |

---

## 5. Quy Định An Toàn Phần Cứng (Mục 10 Đề Bài)

1. **Cách ly điện áp thấp:** Toàn bộ nguyên mẫu sử dụng nguồn DC `5V / 3.3V` từ Adapter USB cách ly, tuyệt đối không đấu nối trực tiếp điện lưới `220V AC`.
2. **Bảo vệ chân ADC (`GPIO 4`):** Chân ADC của ESP32-S3 chịu tối đa `3.3V`; khi thử nghiệm dài hạn với nồng độ gas rất cao trên module `MQ-2` nguồn `5V`, khuyến nghị thêm cầu phân áp (`R1 = 1kΩ`, `R2 = 2kΩ`) để giới hạn áp `A0 ≤ 3.3V`.
3. **Thử nghiệm khói/lửa an toàn:** Thử cảm biến lửa ở khoảng cách `15–30 cm`, không đốt vật liệu dễ cháy trong phòng kín, và chờ `30–60 giây` làm nóng cuộn nung `MQ-2` trước khi hiệu chuẩn nền.
