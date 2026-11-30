from datetime import datetime, timedelta, timezone
import jwt
from conftest import make_auth_headers
from app.core.config import settings


def test_sec_01_viewer_forbidden_on_write_and_admin_endpoints(test_env):
    """Bảo mật 1 (Mục 4.5): VIEWER bị backend chặn 403 trên mọi API điều khiển và quản trị."""
    client = test_env["client"]
    worker = test_env["worker"]
    viewer_headers = make_auth_headers(client, "viewer", "Viewer@123456")

    # Tạo 1 alert để thử xác nhận trái phép
    worker._handle_status({"device_id": "ESP32_FIRE_001", "status": "OFFLINE"})
    alert_id = test_env["db"].table("alerts").select("*").execute().data[0]["id"]

    assert client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=viewer_headers,
        json={"action": "MUTE_BUZZER", "params": {"duration_sec": 60}},
    ).status_code == 403

    assert client.put(
        f"/api/v1/alerts/{alert_id}/acknowledge",
        headers=viewer_headers,
    ).status_code == 403

    assert client.put(
        "/api/v1/devices/ESP32_FIRE_001/camera",
        headers=viewer_headers,
        json={"camera_url": "http://192.168.1.100:8080/video"},
    ).status_code == 403

    assert client.post(
        "/api/v1/devices",
        headers=viewer_headers,
        json={"device_id": "ESP32_FAKE_99", "name": "Fake", "location": "Nowhere"},
    ).status_code == 403

    assert client.get("/api/v1/users", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=viewer_headers).status_code == 403


def test_sec_02_operator_isolated_to_assigned_devices_only(test_env):
    """Bảo mật 2 (Mục 4.5): OPERATOR không thể thao tác thiết bị không được phân quyền."""
    client = test_env["client"]
    worker = test_env["worker"]
    operator_headers = make_auth_headers(client, "operator", "Operator@123456")

    # ESP32_FIRE_001 được gán cho operator -> hợp lệ
    ok_ctrl = client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=operator_headers,
        json={"action": "TEST_ALARM", "params": {"duration_sec": 5}},
    )
    assert ok_ctrl.status_code == 202

    # ESP32_FIRE_002 gán cho admin -> operator phải bị chặn 403
    deny_ctrl = client.post(
        "/api/v1/devices/ESP32_FIRE_002/control",
        headers=operator_headers,
        json={"action": "MUTE_BUZZER", "params": {"duration_sec": 60}},
    )
    assert deny_ctrl.status_code == 403

    deny_cam = client.put(
        "/api/v1/devices/ESP32_FIRE_002/camera",
        headers=operator_headers,
        json={"camera_url": "http://192.168.1.100:8080/video"},
    )
    assert deny_cam.status_code == 403

    worker._handle_status({"device_id": "ESP32_FIRE_002", "status": "OFFLINE"})
    alert_002 = test_env["db"].table("alerts").select("*").eq("device_id", "ESP32_FIRE_002").execute().data[0]
    deny_ack = client.put(f"/api/v1/alerts/{alert_002['id']}/acknowledge", headers=operator_headers)
    assert deny_ack.status_code == 403

    # Operator không được truy cập trang quản trị user & audit log
    assert client.get("/api/v1/users", headers=operator_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=operator_headers).status_code == 403


def test_sec_03_decommissioned_and_unregistered_device_blocked(test_env):
    """Bảo mật 3 (Mục 4.5): Thiết bị chưa đăng ký hoặc đã thu hồi không thể gửi dữ liệu hay nhận lệnh."""
    client = test_env["client"]
    worker = test_env["worker"]
    db = test_env["db"]
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")

    # 1. Thiết bị lạ chưa đăng ký gửi telemetry -> bị từ chối
    worker._handle_telemetry({
        "device_id": "ROGUE_ESP_999",
        "gas_ppm": 900.0,
        "temperature": 70.0,
        "humidity": 30.0,
        "flame_detected": True,
    })
    assert db.table("telemetry").select("*").eq("device_id", "ROGUE_ESP_999").execute().data == []

    # 2. Thu hồi ESP32_FIRE_001 -> chặn cả telemetry, status lẫn control API
    assert client.put(
        "/api/v1/devices/ESP32_FIRE_001/status",
        headers=admin_headers,
        json={"status": "DECOMMISSIONED"},
    ).status_code == 200

    worker._handle_telemetry({
        "device_id": "ESP32_FIRE_001",
        "gas_ppm": 850.0,
        "temperature": 75.0,
        "humidity": 25.0,
        "flame_detected": True,
    })
    assert db.table("telemetry").select("*").eq("device_id", "ESP32_FIRE_001").execute().data == []

    worker._handle_status({"device_id": "ESP32_FIRE_001", "status": "ONLINE"})
    dev = db.table("devices").select("*").eq("device_id", "ESP32_FIRE_001").single().execute().data
    assert dev["status"] == "DECOMMISSIONED"

    ctrl_blocked = client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=admin_headers,
        json={"action": "TEST_ALARM", "params": {"duration_sec": 5}},
    )
    assert ctrl_blocked.status_code == 400


def test_sec_04_invalid_expired_missing_token_and_inactive_user_rejected(test_env):
    """Bảo mật 4 (Mục 4.5): Từ chối token thiếu/sai/hết hạn, tài khoản bị khóa và kiểm tra băm bcrypt."""
    client = test_env["client"]
    db = test_env["db"]

    # 1. Mật khẩu được lưu dưới dạng bcrypt hash, không phải plaintext
    admin_row = db.table("users").select("*").eq("username", "admin").single().execute().data
    assert admin_row["password_hash"].startswith("$2")
    assert admin_row["password_hash"] != "Admin@123456"

    # 2. Thiếu Authorization header -> bị chặn (HTTPBearer trả về 403)
    assert client.get("/api/v1/devices").status_code in (401, 403)

    # 3. Token sai chữ ký -> 401 Unauthorized
    assert client.get(
        "/api/v1/devices",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    ).status_code == 401

    # 4. Token hết hạn -> 401 Unauthorized
    expired_token = jwt.encode(
        {
            "sub": admin_row["id"],
            "email": admin_row["email"],
            "role": "ADMIN",
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert client.get(
        "/api/v1/devices",
        headers={"Authorization": f"Bearer {expired_token}"},
    ).status_code == 401

    # 5. Tài khoản bị khóa -> từ chối cả đăng nhập lẫn token cũ (403)
    op_headers = make_auth_headers(client, "operator", "Operator@123456")
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")
    op_id = "22222222-2222-2222-2222-222222222222"

    assert client.patch(
        f"/api/v1/users/{op_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    ).status_code == 200

    assert client.get("/api/v1/devices", headers=op_headers).status_code == 403
    assert client.post(
        "/api/v1/auth/login",
        json={"username": "operator", "password": "Operator@123456"},
    ).status_code == 403


def test_sec_05_invalid_input_and_malformed_telemetry_rejected(test_env):
    """Bảo mật 5 (Mục 4.5): Từ chối dữ liệu cảm biến ngoài dải hợp lệ và payload API sai định dạng."""
    client = test_env["client"]
    worker = test_env["worker"]
    db = test_env["db"]
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")

    # Telemetry ngoài dải (gas < 0, temp > 125, humidity > 100) phải bị schema từ chối
    invalid_payloads = [
        {"device_id": "ESP32_FIRE_001", "gas_ppm": -50.0, "temperature": 28.0, "humidity": 55.0},
        {"device_id": "ESP32_FIRE_001", "gas_ppm": 15000.0, "temperature": 28.0, "humidity": 55.0},
        {"device_id": "ESP32_FIRE_001", "gas_ppm": 250.0, "temperature": 250.0, "humidity": 55.0},
        {"device_id": "ESP32_FIRE_001", "gas_ppm": 250.0, "temperature": 28.0, "humidity": 120.0},
    ]
    for bad in invalid_payloads:
        worker._handle_telemetry(bad)

    assert db.table("telemetry").select("*").execute().data == []

    # Action điều khiển không hợp lệ -> 422
    assert client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=admin_headers,
        json={"action": "DROP_DATABASE", "params": {}},
    ).status_code == 422

    # UPDATE_THRESHOLD thiếu ngưỡng -> 422
    assert client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=admin_headers,
        json={"action": "UPDATE_THRESHOLD", "params": {"smoke_threshold": 300}},
    ).status_code == 422

    # Camera URL sai giao thức (chỉ cho phép http:// hoặc https://) -> 422
    assert client.put(
        "/api/v1/devices/ESP32_FIRE_001/camera",
        headers=admin_headers,
        json={"camera_url": "javascript:alert(1)"},
    ).status_code == 422


def test_sec_06_admin_self_protection_and_audit_logging(test_env):
    """Bảo mật 6 (Mục 4.5): Chống tự khóa/hạ quyền Admin và ghi nhận Audit Logs đầy đủ."""
    client = test_env["client"]
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")
    admin_id = "11111111-1111-1111-1111-111111111111"

    assert client.patch(
        f"/api/v1/users/{admin_id}/role",
        headers=admin_headers,
        json={"role": "VIEWER"},
    ).status_code == 400

    assert client.patch(
        f"/api/v1/users/{admin_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    ).status_code == 400

    assert client.delete(f"/api/v1/users/{admin_id}", headers=admin_headers).status_code == 400

    # Thực hiện thao tác nhạy cảm và xác nhận Audit Logs được lưu vết
    client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=admin_headers,
        json={"action": "MUTE_BUZZER", "params": {"duration_sec": 30}},
    )
    client.put(
        "/api/v1/devices/ESP32_FIRE_001/camera",
        headers=admin_headers,
        json={"camera_url": "http://192.168.1.100:8080/video"},
    )

    audit_resp = client.get("/api/v1/audit-logs?action=SEND_COMMAND", headers=admin_headers)
    assert audit_resp.status_code == 200
    body = audit_resp.json()
    assert body["total"] >= 1
    assert any("SEND_COMMAND:MUTE_BUZZER" in item["action"] for item in body["data"])
