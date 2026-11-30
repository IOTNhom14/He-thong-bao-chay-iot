# 06. Thiết Kế Giao Diện Người Dùng (Web SCADA Console)

Tài liệu này mô tả thiết kế giao diện người dùng theo **Mục 4.6 Đề bài**, đồng bộ trực tiếp với mã nguồn tại [frontend/src/](../../frontend/src).

---

## 1. Lựa Chọn Công Nghệ Frontend & Lý Do Kỹ Thuật

| Công nghệ | Vai trò | Lý do lựa chọn |
| :--- | :--- | :--- |
| **React 19 + TypeScript** | Framework UI & Kiểm tra kiểu tĩnh | Tách biệt rõ các thành phần giao diện tái sử dụng (`DeviceCard`, `MetricCard`, `AlarmBanner`, `DeviceDetailModal`), bắt lỗi hợp đồng dữ liệu REST API ngay lúc biên dịch. |
| **Vite + Tailwind CSS** | Công cụ build & Styling | Tốc độ build nhanh khi đóng gói Docker multi-stage; Tailwind CSS giúp xây dựng giao diện **Web SCADA Console nền tối (`#090a0f`)** có độ tương phản cao cho cảnh báo đỏ/hổ phách/xanh. |
| **Recharts** | Trực quan hóa dữ liệu cảm biến | Vẽ mượt đồ thị đa chuỗi thời gian (`gas_ppm`, `temperature`, `humidity`) kèm đường tham chiếu ngưỡng báo động. |
| **Axios + React Router v7** | Giao tiếp API & Điều hướng RBAC | Tự động đính kèm header `Authorization: Bearer <token>` từ `AuthContext` và bảo vệ tuyến đường bằng `ProtectedRoute`. |
| **Nginx (`nginx.conf`)** | Web Server & Reverse Proxy | Phục vụ file tĩnh SPA trên cổng `3000` (`80` trong container) và proxy `/api/v1/*` trực tiếp vào container `backend:8000` để tránh lỗi CORS. |

---

## 2. Sơ Đồ Luồng Điều Hướng Màn Hình & Bảo Vệ RBAC

![Sơ đồ luồng màn hình Web SCADA](../images/12_ui_navigation_flow.png)

<details>
<summary>Xem mã nguồn sơ đồ Mermaid (UI Navigation & RBAC Flow)</summary>

```mermaid
flowchart LR
    START((Start)) --> LOGIN["/login (LoginPage)<br/>Username/Email + Password"]
    LOGIN --> AUTH{"Valid JWT<br/>& Active?"}
    AUTH -->|"401 / 403"| LOGIN
    AUTH -->|"Authenticated"| DASH["/ (DashboardPage)<br/>Devices Tab & Alerts Tab"]
    DASH <-->|"Select / Close"| MODAL["DeviceDetailModal<br/>Charts, Camera, Control & ACK"]
    DASH -->|"Click Admin Console"| GUARD{"Role == ADMIN?"}
    GUARD -->|"YES"| ADMIN["/admin (AdminPage)<br/>Users, Devices, Audit Logs"]
    GUARD -->|"NO (OPERATOR/VIEWER)"| F403["/403 (ForbiddenPage)<br/>or /login?reason=admin_required"]
```

</details>

---

## 3. Thiết Kế Chi Tiết Các Màn Hình & Thành Phần Chính

### 3.1. Màn hình Đăng nhập (`/login` — `LoginPage.tsx`)
- Cho phép người dùng đăng nhập bằng **Username** hoặc **Email** kèm **Mật khẩu**.
- Hiển thị thông báo lỗi trực quan khi sai thông tin (`401`) hoặc tài khoản bị vô hiệu hóa (`403`).
- Hỗ trợ hiển thị cảnh báo an ninh khi bị điều hướng từ phiên không đủ quyền (`?reason=admin_required`).

### 3.2. Màn hình Giám sát chính (`/` — `DashboardPage.tsx`)
Được bảo vệ bởi `ProtectedRoute` (yêu cầu đã đăng nhập, áp dụng cho cả `ADMIN`, `OPERATOR`, `VIEWER`):
1. **Thanh điều hướng (`Navbar.tsx`):** Hiển thị thông tin tài khoản, vai trò hiện tại, trạng thái kết nối và nút chuyển sang trang `/admin` (chỉ hiển thị với `ADMIN`).
2. **Biểu ngữ báo động khẩn cấp (`AlarmBanner.tsx` + `audioAlert.ts`):** Tự động bật nổi bật kèm âm thanh cảnh báo trên trình duyệt khi bất kỳ node `ACTIVE` nào phát hiện lửa hoặc vượt ngưỡng khói/nhiệt.
3. **Thẻ tổng quan (`MetricCard.tsx`):** Thống kê nhanh tổng số thiết bị, số node `ONLINE`, `OFFLINE` và số điểm đang có cảnh báo.
4. **Tab `DEVICES`:**
   - Hỗ trợ chuyển đổi giữa chế độ **Lưới thẻ (`DeviceCard.tsx`)** và **Bảng (`TABLE`)**, kèm thanh tìm kiếm theo tên/ID/vị trí và bộ lọc trạng thái (`ALL`, `ONLINE`, `OFFLINE`, `ALARM`).
   - Khi bấm vào một thiết bị, mở cửa sổ **`DeviceDetailModal.tsx`**:
     - **Giám sát cảm biến & Biểu đồ:** Hiển thị thông số `gas_ppm`, `temperature`, `humidity`, trạng thái tia lửa `KY-026`, còi tại chỗ và đồ thị lịch sử Recharts.
     - **Camera hiện trường:** Gắn/gỡ URL Camera (`PUT /devices/{id}/camera` cho `ADMIN` & `OPERATOR` được gán), xem ảnh chụp Snapshot hoặc Live Stream MJPEG thông qua endpoint proxy có `?access_token=<JWT>`.
     - **Bảng điều khiển cơ cấu chấp hành:** Gửi lệnh `MUTE_BUZZER`, `TEST_ALARM`, `UPDATE_THRESHOLD` (chỉ mở cho `ADMIN` và `OPERATOR` được phân công thiết bị đó; ẩn/khóa với `VIEWER` và `OPERATOR` không được gán).
     - **Theo dõi trạng thái ACK (`CommandTrackerContext.tsx`):** Hiển thị danh sách lệnh gần nhất chuyển trạng thái từ `SENT` sang `ACKNOWLEDGED` hoặc `FAILED`.
5. **Tab `ALERTS` (`AlertHistoryTable.tsx`):** Hiển thị lịch sử các sự cố (`FIRE_EMERGENCY`, `SMOKE_WARNING`, `HIGH_TEMP_WARNING`, `DEVICE_OFFLINE`), cho phép `ADMIN` hoặc `OPERATOR` được gán nhấn nút **Xác nhận xử lý (`Acknowledge`)**.

### 3.3. Màn hình Quản trị Hệ thống (`/admin` — `AdminPage.tsx`)
Được bảo vệ bởi `<ProtectedRoute allowedRoles={['ADMIN']}>` (nếu `OPERATOR` hoặc `VIEWER` cố truy cập trực tiếp sẽ bị chặn và chuyển tới `/403` `ForbiddenPage.tsx`):
- **Tab 1 — `USERS` (Quản lý người dùng & Phân công thiết bị):** Tạo tài khoản mới (validate chặt chẽ độ dài `username`, định dạng email, mật khẩu tối thiểu 6 ký tự và xác nhận mật khẩu), đổi vai trò (`ADMIN`/`OPERATOR`/`VIEWER`), khóa/mở khóa, xóa tài khoản và gán/hủy gán danh sách thiết bị cho từng `OPERATOR`.
- **Tab 2 — `DEVICES` (Quản lý vòng đời thiết bị):** Onboarding thiết bị mới (`REGISTERED`, sinh `auth_token`), cấp phát lại ID (`PROVISION_DEVICE`), chuyển đổi trạng thái vòng đời (`ACTIVE`, `MAINTENANCE`, `DECOMMISSIONED`) và xóa liên kết sau khi đã `DECOMMISSIONED`.
- **Tab 3 — `AUDIT` (Nhật ký kiểm toán):** Tra cứu lịch sử thao tác quản trị, lọc theo loại hành động (`action`), `username`, khoảng thời gian (`from`/`to`) và địa chỉ IP thực hiện.
