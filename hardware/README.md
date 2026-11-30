# Tài Liệu Thiết Kế Phần Cứng, Linh Kiện & Lắp Ráp Prototype

Tài liệu tổng hợp toàn bộ hồ sơ thiết kế phần cứng cho **Node cảm biến báo cháy thông minh IoT (ESP32-S3-DevKitC-1)**, bao gồm danh sách linh kiện (BOM), ước tính công suất, sơ đồ khối, bảng phân chân GPIO, sơ đồ đấu nối, quy trình lắp ráp kiểm tra và quy định an toàn điện — đồng bộ 100% với mã nguồn [firmware/src/main.cpp](../firmware/src/main.cpp).

---

## 1. Danh Sách Linh Kiện Phần Cứng (Bill of Materials - BOM)

### 1.1. Bảng Linh Kiện Chi Tiết (Cho 01 Node)

| STT | Tên linh kiện | Mã / Model khuyến nghị | Thông số kỹ thuật chính | Số lượng | Đơn giá tham khảo (VNĐ) | Thành tiền (VNĐ) | Vai trò trong hệ thống |
| :-: | :--- | :--- | :--- | :-: | --: | --: | :--- |
| 1 | Vi điều khiển Wi-Fi | **ESP32-S3-DevKitC-1** (N8R2 / N16R8) | Dual-core LX7 240MHz, Wi-Fi 2.4GHz, ADC 12-bit, Flash NVS, USB-UART/CDC | 1 | 150.000 | 150.000 | Bộ xử lý trung tâm, chạy Edge Logic & MQTT |
| 2 | Cảm biến khói & khí gas | **Module MQ-2** | Điện áp 5V DC, đầu ra Analog (`A0`) & Digital (`D0`), phát hiện LPG/Khói/CO (100–10.000 ppm) | 1 | 35.000 | 35.000 | Đo nồng độ khói/khí gas liên tục qua `GPIO 4` |
| 3 | Cảm biến nhiệt độ & độ ẩm | **Module DHT22** (AM2302) | Điện áp 3.3V–5V DC, dải -40°C đến 80°C (±0.5°C), độ ẩm 0–100% (±2%) | 1 | 55.000 | 55.000 | Giám sát nhiệt độ & độ ẩm môi trường qua `GPIO 6` |
| 4 | Cảm biến lửa hồng ngoại | **Module KY-026** (3 chân) | Điện áp 3.3V–5V DC, bước sóng IR 760–1100nm, góc quét ~60°, đầu ra `D0` (Active LOW) | 1 | 22.000 | 22.000 | Phát hiện tia lửa sớm tần số quét 50Hz qua `GPIO 5` |
| 5 | Còi báo động tại chỗ | **Active Buzzer 3.3V–5V** (hoặc KY-006) | Điện áp kích 3.3V DC, dòng ~20–30mA, âm lượng ~85dB | 1 | 12.000 | 12.000 | Cơ cấu chấp hành báo động âm thanh zero-latency qua `GPIO 7` |
| 6 | Bảng mạch thử nghiệm | **Breadboard 830 lỗ** (MB-102) | 630 lỗ mạch chính + 200 lỗ thanh nguồn | 1 | 25.000 | 25.000 | Lắp ráp nguyên mẫu không cần hàn |
| 7 | Dây nối tín hiệu | **Dây cắm Dupont** (Đực–Đực / Đực–Cái) | Lõi đồng nhiều sợi, dài 20cm | 1 bộ (20 sợi) | 15.000 | 15.000 | Kết nối các module với ESP32-S3 |
| 8 | Bộ cấp nguồn cách ly | **Adapter USB 5V – 2A + Cáp USB-C** | Đầu vào 220V AC cách ly chuẩn an toàn, đầu ra ổn áp 5V DC ≥ 1.5A | 1 | 35.000 | 35.000 | Cấp nguồn ổn định cho ESP32-S3 và cuộn nung MQ-2 |
| 9 | Camera giám sát hiện trường *(Tùy chọn)* | **Điện thoại cũ chạy IP Webcam** hoặc **ESP32-CAM** | Hỗ trợ HTTP Snapshot (`/shot.jpg`) / MJPEG (`/video`) qua Wi-Fi LAN | 0–1 | 0 *(tận dụng)* | 0 | Gửi ảnh hiện trường kèm cảnh báo Telegram & xem trực tiếp trên Dashboard |

> **Tổng chi phí ước tính cho 01 Node phần cứng hoàn chỉnh:** **~349.000 VNĐ** *(hoặc ~280.000–350.000 VNĐ tùy nhà cung cấp linh kiện)*. Nếu triển khai mô hình đa node (ví dụ 2 node: Phòng khách + Nhà bếp), tổng chi phí linh kiện khoảng **~650.000 – 700.000 VNĐ**.

### 1.2. Ước Tính Công Suất & Dòng Tiêu Thụ

| Thành phần | Điện áp hoạt động | Dòng bình thường | Dòng cực đại (khi truyền Wi-Fi / hú còi) | Công suất ước tính |
| :--- | :---: | :---: | :---: | :---: |
| **ESP32-S3-DevKitC-1** (Wi-Fi STA active) | 5V (qua USB/VIN) → 3.3V LDO | ~95 mA | ~240 mA | ~0.48 W – 1.20 W |
| **Cảm biến khói/gas MQ-2** (có cuộn nung heater) | 5V DC | ~150 mA | ~170 mA | ~0.75 W – 0.85 W |
| **Cảm biến nhiệt ẩm DHT22** | 3.3V DC | ~1.5 mA | ~2.5 mA | < 0.01 W |
| **Cảm biến lửa KY-026** | 3.3V DC | ~15 mA | ~20 mA | ~0.05 W – 0.07 W |
| **Active Buzzer (`GPIO 7`, Drive Cap 40mA)** | 3.3V DC | 0 mA (im lặng) | ~30 mA (khi hú) | 0 W – 0.10 W |
| **Tổng toàn Node** | **5V DC** | **~261.5 mA (~1.31 W)** | **~462.5 mA (~2.31 W)** | **Khuyến nghị nguồn 5V ≥ 1.5A – 2A** |

> [!TIP]
> Do cuộn nung của cảm biến **MQ-2** tiêu thụ ~150mA liên tục, tuyệt đối không cấp nguồn từ cổng USB công suất yếu hoặc pin cúc áo; cần sử dụng bộ nguồn USB **5V – 2A** ổn định để tránh sụt áp gây reset ESP32-S3 khi phát Wi-Fi.

---

## 2. Sơ Đồ Khối Phần Cứng & Sơ Đồ Nối Dây

### 2.1. Sơ Đồ Khối Phần Cứng (Hardware Block Diagram)

![Sơ đồ khối phần cứng Node ESP32-S3](images/hardware_block_diagram.png)

<details>
<summary>Xem mã nguồn sơ đồ khối Mermaid</summary>

```mermaid
flowchart LR
    PSU["Nguồn USB 5V - 2A<br/>(Cách ly an toàn)"] -->|5V DC| MQ2["Cảm biến Khói/Gas MQ-2<br/>(Cuộn nung 5V)"]
    PSU -->|5V -> LDO 3.3V| MCU["ESP32-S3-DevKitC-1<br/>(Wi-Fi 2.4GHz + NVS Flash)"]

    MQ2 -->|"A0 Analog (GPIO 4)"| MCU
    KY026["Cảm biến Lửa KY-026<br/>(3.3V - 5V)"] -->|"D0 Digital 50Hz (GPIO 5)"| MCU
    DHT22["Cảm biến Nhiệt Ẩm DHT22<br/>(3.3V)"] <-->|"DATA 1-Wire (GPIO 6)"| MCU
    BOOT["Nút nhấn BOOT<br/>(GPIO 0 - Giữ 3s AP Mode)"] -->|"INPUT_PULLUP"| MCU

    MCU -->|"GPIO 7 (Drive 40mA)"| BUZ["Còi Active Buzzer<br/>(Báo động tại chỗ)"]
    MCU <-->|"Wi-Fi MQTT TCP/1883"| BROKER["MQTT Broker & Backend"]
```

</details>

### 2.2. Bảng Phân Chân GPIO (Pinout Mapping)

| Chân ESP32-S3 | Hằng số trong Firmware | Chế độ chân | Thiết bị / Module kết nối | Chân trên Module | Mức logic / Ý nghĩa |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GPIO 0** | `BOOT_BTN_PIN` | `INPUT_PULLUP` | Nút nhấn `BOOT` có sẵn trên bo | — | Nhấn giữ **≥ 3 giây** (`LOW`) để bật Wi-Fi AP Captive Portal Onboarding |
| **GPIO 4** | `MQ2_PIN` | `ADC1_CH3` (12-bit) | Cảm biến khói/khí gas **MQ-2** | `A0` (Analog Out) | Giá trị ADC `0–4095`, quy đổi sang nồng độ `ppm` |
| **GPIO 5** | `FLAME_PIN` | `INPUT_PULLUP` | Cảm biến lửa hồng ngoại **KY-026** (3 chân) | `D0` (Digital Out) | Quét nhanh **50Hz (20ms/lần)**; mức **`LOW`** trong 40ms liên tiếp = phát hiện lửa |
| **GPIO 6** | `DHTPIN` | Digital 1-Wire | Cảm biến nhiệt độ & độ ẩm **DHT22** | `DATA` (`OUT`) | Đọc chu kỳ **2.5 giây/lần** (thư viện `DHTesp`) |
| **GPIO 7** | `BUZZER_PIN` | `OUTPUT` (`GPIO_DRIVE_CAP_3`) | Module **Active Buzzer** (hoặc KY-006) | `S` / `I/O` (+) | Xuất mức **`HIGH` (3.3V, tối đa 40mA)** khi kích hoạt báo động cục bộ hoặc `TEST_ALARM` |
| **5V / VIN** | — | Nguồn vào/ra 5V | Cảm biến **MQ-2** | `VCC` | Cấp 5V DC cho bộ gia nhiệt (heater) của MQ-2 |
| **3V3** | — | Nguồn 3.3V | **DHT22**, **KY-026** | `VCC` | Cấp 3.3V DC chuẩn logic cho ESP32-S3 |
| **GND** | — | Mass chung | Tất cả module (`MQ-2`, `DHT22`, `KY-026`, `Buzzer`) | `GND` / `-` | Bắt buộc nối chung **GND** |

### 2.3. Sơ Đồ Nối Dây Chi Tiết (Wiring & Pinout Schematic)

![Sơ đồ nối dây chi tiết ESP32-S3](images/wiring_diagram.png)

<details>
<summary>Xem sơ đồ nối dây dạng text (ASCII)</summary>

```text
                    +-------------------------------------------+
                    |           ESP32-S3-DevKitC-1              |
                    |                                           |
   [USB 5V 2A] ---->| 5V / VIN                           GPIO 4 |<--- [MQ-2: A0]
                    |                                           |
        +---------->| 3V3                                GPIO 5 |<--- [KY-026: D0]
        |           |                                           |
        |   +------>| GND (Chung Mass)                   GPIO 6 |<--> [DHT22: DATA]
        |   |       |                                           |
        |   |       | GPIO 0 (Nút BOOT onboard)          GPIO 7 |---> [Active Buzzer: S (+)]
        |   |       +-------------------------------------------+
        |   |
        |   +------------------------------------------------------------------------+
        |                                                                            |
   =====+==== Đấu nguồn các Module ==================================================+=====
   - MQ-2:          VCC ---> 5V (ESP32)    | GND ---> GND                            |
   - DHT22:         VCC ---> 3V3 (ESP32)   | GND ---> GND  | (Nếu dùng DHT22 rời 4 chân, thêm R kéo lên 10k giữa VCC & DATA)
   - KY-026:        VCC ---> 3V3 (ESP32)   | GND ---> GND                            |
   - Active Buzzer: (-) ---> GND (ESP32)   | (+) / S ---> GPIO 7                     |
```

</details>

> [!WARNING]
> **Lưu ý điện áp chân `A0` của MQ-2:** ADC của ESP32-S3 chỉ chịu tối đa **3.3V**. Nhiều module MQ-2 cấp nguồn 5V có điện áp đầu ra `A0` có thể tiến gần 4V–5V khi nồng độ khí gas rất cao. Khi thử nghiệm thực tế dài hạn, khuyến nghị lắp thêm **cầu phân áp** (ví dụ `R1 = 1kΩ` nối từ `A0` vào `GPIO 4`, `R2 = 2kΩ` nối từ `GPIO 4` xuống `GND`) để giới hạn áp vào `GPIO 4` ≤ 3.3V, bảo vệ chân ADC của ESP32-S3.

---

## 3. Quy Trình Lắp Ráp & Kiểm Tra Phần Cứng (Hardware Checklist)

1. **Kiểm tra nguồn & chống chập:**
   - Lắp ESP32-S3-DevKitC-1 lên breadboard 830 lỗ trước khi cắm dây.
   - Đấu đường nguồn `5V`, `3V3` và `GND` chung cho tất cả module cảm biến; kiểm tra không chạm chập `VCC` và `GND` trước khi cắm cáp USB.
2. **Đấu nối cảm biến và cơ cấu chấp hành theo Bảng Phân Chân ở Mục 2:**
   - `MQ-2 (A0)` → `GPIO 4` (nguồn `5V`).
   - `KY-026 (D0)` → `GPIO 5` (nguồn `3V3`).
   - `DHT22 (DATA)` → `GPIO 6` (nguồn `3V3`).
   - `Active Buzzer (+)` → `GPIO 7`, `(-)` → `GND`.
3. **Nạp firmware & kiểm tra Serial Monitor (115200 baud):**
   - Mở thư mục `firmware/` bằng PlatformIO, nạp code lên ESP32-S3.
   - Quan sát log hiệu chuẩn nền MQ-2 lúc khởi động:
     ```text
     [CALIB] Dang do muc nen khoi/gas (MQ-2)...
     [CALIB] Muc nen: 352.0 ppm -> Nguong bao dong: 407.0 ppm
     ```
   - Chờ ~30–60 giây để MQ-2 ổn định nhiệt, sau đó kiểm tra log định kỳ mỗi giây:
     ```text
     [EDGE | ESP32_FIRE_001] Gas: 355.0/407.0 ppm (ADC: 580) | Temp:29.5C | Flame:NO (Pin5=1) | Alarm:OFF
     ```
4. **Kiểm tra ngưỡng phần cứng tại chỗ (Zero-latency Edge Test):**
   - **Test cảm biến lửa:** Đưa bật lửa/nguồn IR trước đầu dò `KY-026` → `Pin5` chuyển về `0` (`LOW`), sau 40ms `Flame:YES`, còi `GPIO 7` hú ngay lập tức kể cả khi chưa có Wi-Fi/MQTT.
   - **Test cảm biến khí gas:** Đưa khói hoặc khí gas nhẹ gần `MQ-2` → `Gas` vượt `gasThresholdPpm` → `Alarm:ON`, còi hú tại chỗ và bắn telemetry lên Broker.
   - **Test Captive Portal:** Nhấn giữ nút `BOOT` (`GPIO 0`) trong **3 giây** → còi kêu 3 tiếng bíp, ESP32 phát Wi-Fi `FireAlert-Node-ESP32_FIRE_001` tại `http://192.168.4.1`.

---

## 4. Quy Định An Toàn Phần Cứng 

1. **Không đấu nối trực tiếp điện lưới 220V AC:** Toàn bộ nguyên mẫu sử dụng nguồn DC điện áp thấp (5V / 3.3V) qua adapter USB cách ly tiêu chuẩn. Không đấu relay trực tiếp vào tải điện lưới 220V nếu không có mạch cách ly quang (optocoupler), vỏ bảo vệ và cầu chì bảo vệ phù hợp.
2. **Thử nghiệm an toàn với nguồn lửa/khói:** Khi demo cảm biến lửa `KY-026` và cảm biến khói `MQ-2`, sử dụng bật lửa ở khoảng cách an toàn (15–30cm), khói hương hoặc khí gas bật lửa chưa châm lửa trong thời gian ngắn; tuyệt đối không đốt vật liệu dễ cháy trong phòng kín.
3. **Thời gian làm nóng cảm biến (Preheat):** Cảm biến `MQ-2` cần khoảng **30–60 giây** ổn định nhiệt sau khi cấp nguồn để giá trị nền (`baselineGasPpm`) chính xác. Có thể nhấn nút **Hiệu chuẩn nền** (`RECALIBRATE_SENSORS` qua Web Portal `/recal` hoặc lệnh MQTT) sau khi cảm biến đã ấm.
4. **Dòng cấp còi Buzzer:** Nếu sử dụng còi công suất lớn hơn 40mA hoặc còi 5V/12V, cần điều khiển gián tiếp qua transistor NPN (`2N2222` / `S8050`) + điện trở cực B `1kΩ` thay vì kéo trực tiếp từ `GPIO 7`.

---

## 5. Hình Ảnh Nguyên Mẫu Phần Cứng Thực Tế

![Ảnh mạch nguyên mẫu IoT thực tế](./images/mach.jpg)
