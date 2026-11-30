import time
from conftest import make_auth_headers


def test_01_login_and_rbac_user_management(test_env):
    """Quy trình 1 (Mục 7.1): Đăng nhập theo vai trò và quản lý người dùng RBAC."""
    client = test_env["client"]

    # Đăng nhập bằng username & email
    login_admin = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "Admin@123456"},
    )
    assert login_admin.status_code == 200
    assert login_admin.json()["user"]["role"] == "ADMIN"

    login_op_email = client.post(
        "/api/v1/auth/login",
        json={"email": "operator@firealert.iot", "password": "Operator@123456"},
    )
    assert login_op_email.status_code == 200
    assert login_op_email.json()["user"]["role"] == "OPERATOR"

    admin_headers = make_auth_headers(client, "admin", "Admin@123456")
    me_resp = client.get("/api/v1/auth/me", headers=admin_headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["username"] == "admin"

    # Admin tạo user mới, đổi vai trò, gán/hủy gán thiết bị, khóa/mở khóa và xóa
    create_resp = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "operator_k2",
            "email": "operator_k2@firealert.iot",
            "password": "OperatorK2@123",
            "role": "VIEWER",
            "full_name": "Kỹ thuật viên Ca 2",
        },
    )
    assert create_resp.status_code == 201
    new_user_id = create_resp.json()["data"]["id"]

    role_resp = client.patch(
        f"/api/v1/users/{new_user_id}/role",
        headers=admin_headers,
        json={"role": "OPERATOR"},
    )
    assert role_resp.status_code == 200
    assert role_resp.json()["data"]["role"] == "OPERATOR"

    assign_resp = client.post(
        f"/api/v1/users/{new_user_id}/devices",
        headers=admin_headers,
        json={"device_id": "ESP32_FIRE_002"},
    )
    assert assign_resp.status_code == 200

    detail_resp = client.get(f"/api/v1/users/{new_user_id}", headers=admin_headers)
    assert detail_resp.status_code == 200
    assert "ESP32_FIRE_002" in detail_resp.json()["assigned_devices"]

    lock_resp = client.patch(
        f"/api/v1/users/{new_user_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert lock_resp.status_code == 200
    assert lock_resp.json()["data"]["isActive"] is False

    unlock_resp = client.patch(
        f"/api/v1/users/{new_user_id}/status",
        headers=admin_headers,
        json={"is_active": True, "unlock": True},
    )
    assert unlock_resp.status_code == 200
    assert unlock_resp.json()["data"]["isActive"] is True

    remove_dev_resp = client.delete(
        f"/api/v1/users/{new_user_id}/devices/ESP32_FIRE_002",
        headers=admin_headers,
    )
    assert remove_dev_resp.status_code == 200

    del_resp = client.delete(f"/api/v1/users/{new_user_id}", headers=admin_headers)
    assert del_resp.status_code == 200


def test_02_device_onboarding_and_provisioning(test_env):
    """Quy trình 2 (Mục 7.1): Đăng ký mới (Onboarding) và cấp phát ID/Token (Provisioning)."""
    client = test_env["client"]
    published_commands = test_env["published_commands"]
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")

    # 1. Admin đăng ký thiết bị mới kèm lệnh provision từ node nguồn
    resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "device_id": "ESP32_FIRE_003",
            "name": "Node Báo Cháy Kho Hàng",
            "location": "Tầng 2 - Kho Thiết Bị",
            "smoke_threshold": 380.0,
            "temp_threshold": 50.0,
            "provision_from_device_id": "ESP32_FIRE_001",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["device_id"] == "ESP32_FIRE_003"
    assert data["status"] == "REGISTERED"
    assert data["auth_token"].startswith("secret_tok_")
    assert data["provision_command_id"].startswith("cmd_")

    # Xác nhận lệnh PROVISION_DEVICE đã phát xuống MQTT topic của ESP32_FIRE_001
    assert len(published_commands) == 1
    assert published_commands[0]["device_id"] == "ESP32_FIRE_001"
    assert published_commands[0]["payload"]["action"] == "PROVISION_DEVICE"
    assert published_commands[0]["payload"]["params"]["new_device_id"] == "ESP32_FIRE_003"

    # 2. Cấp phát lại qua endpoint /provision
    prov_resp = client.post(
        "/api/v1/devices/ESP32_FIRE_003/provision",
        headers=admin_headers,
        json={"source_device_id": "ESP32_FIRE_002"},
    )
    assert prov_resp.status_code == 200
    assert prov_resp.json()["command_id"].startswith("cmd_")
    assert len(published_commands) == 2


def test_03_device_telemetry_ingestion_and_history(test_env):
    """Quy trình 3 (Mục 7.1): Thiết bị gửi telemetry qua MQTT và truy vấn lịch sử."""
    client = test_env["client"]
    worker = test_env["worker"]
    db = test_env["db"]
    viewer_headers = make_auth_headers(client, "viewer", "Viewer@123456")

    # Đặt ESP32_FIRE_001 về trạng thái REGISTERED để kiểm tra tự kích hoạt ACTIVE khi gửi telemetry
    db.table("devices").update({"status": "REGISTERED"}).eq("device_id", "ESP32_FIRE_001").execute()

    base_ts = int(time.time()) - 10
    for idx, (gas, temp) in enumerate([(210.0, 29.5), (225.5, 30.0), (240.0, 31.2)]):
        worker._handle_telemetry({
            "device_id": "ESP32_FIRE_001",
            "timestamp": base_ts + idx * 3,
            "gas_ppm": gas,
            "temperature": temp,
            "humidity": 62.0,
            "flame_detected": False,
            "local_alarm": False,
            "is_muted": False,
        })

    # Kiểm tra trạng thái thiết bị đã tự chuyển sang ACTIVE & cập nhật last_seen
    dev_row = db.table("devices").select("*").eq("device_id", "ESP32_FIRE_001").single().execute().data
    assert dev_row["status"] == "ACTIVE"
    assert dev_row["last_seen"] is not None

    # Truy vấn lịch sử telemetry theo thứ tự thời gian tăng dần
    hist_resp = client.get("/api/v1/devices/ESP32_FIRE_001/telemetry?limit=10", headers=viewer_headers)
    assert hist_resp.status_code == 200
    points = hist_resp.json()
    assert len(points) == 3
    assert [p["gas_ppm"] for p in points] == [210.0, 225.5, 240.0]


def test_04_dashboard_device_list_aggregation(test_env):
    """Quy trình 4 (Mục 7.1): Dashboard nhận danh sách thiết bị và dữ liệu telemetry mới nhất."""
    client = test_env["client"]
    worker = test_env["worker"]
    operator_headers = make_auth_headers(client, "operator", "Operator@123456")

    worker._handle_telemetry({
        "device_id": "ESP32_FIRE_001",
        "timestamp": int(time.time()),
        "gas_ppm": 295.5,
        "temperature": 33.4,
        "humidity": 58.0,
        "flame_detected": False,
        "local_alarm": False,
        "is_muted": False,
    })

    resp = client.get("/api/v1/devices", headers=operator_headers)
    assert resp.status_code == 200
    devices = resp.json()
    node1 = next(d for d in devices if d["device_id"] == "ESP32_FIRE_001")
    assert node1["latest_gas"] == 295.5
    assert node1["latest_temp"] == 33.4
    assert node1["latest_humidity"] == 58.0
    assert node1["latest_alarm"] is False
    assert node1["latest_telemetry_time"] is not None


def test_05_control_commands_and_ack_flow(test_env):
    """Quy trình 5 (Mục 7.1): Gửi lệnh điều khiển (Mute/Test/Threshold) và nhận phản hồi ACK."""
    client = test_env["client"]
    worker = test_env["worker"]
    db = test_env["db"]
    published_commands = test_env["published_commands"]
    operator_headers = make_auth_headers(client, "operator", "Operator@123456")

    # 1. Operator gửi lệnh MUTE_BUZZER tới thiết bị được gán (ESP32_FIRE_001)
    mute_resp = client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=operator_headers,
        json={"action": "MUTE_BUZZER", "params": {"duration_sec": 60}},
    )
    assert mute_resp.status_code == 202
    cmd_mute_id = mute_resp.json()["command_id"]
    assert mute_resp.json()["status"] == "SENT"

    # 2. Gửi lệnh UPDATE_THRESHOLD và xác nhận ngưỡng mới được lưu vào DB
    thr_resp = client.post(
        "/api/v1/devices/ESP32_FIRE_001/control",
        headers=operator_headers,
        json={"action": "UPDATE_THRESHOLD", "params": {"smoke_threshold": 360.0, "temp_threshold": 52.0}},
    )
    assert thr_resp.status_code == 202
    cmd_thr_id = thr_resp.json()["command_id"]

    dev_row = db.table("devices").select("*").eq("device_id", "ESP32_FIRE_001").single().execute().data
    assert dev_row["smoke_threshold"] == 360.0
    assert dev_row["temp_threshold"] == 52.0
    assert len(published_commands) == 2

    # 3. Thiết bị phản hồi ACK SUCCESS cho cmd_mute_id và FAILED cho cmd_thr_id
    worker._handle_ack({
        "command_id": cmd_mute_id,
        "device_id": "ESP32_FIRE_001",
        "status": "SUCCESS",
        "message": "Executed MUTE_BUZZER",
    })
    worker._handle_ack({
        "command_id": cmd_thr_id,
        "device_id": "ESP32_FIRE_001",
        "status": "FAILED",
        "message": "NVS write error",
    })

    cmds_resp = client.get("/api/v1/devices/ESP32_FIRE_001/commands", headers=operator_headers)
    assert cmds_resp.status_code == 200
    cmd_map = {c["command_id"]: c for c in cmds_resp.json()}
    assert cmd_map[cmd_mute_id]["status"] == "ACKNOWLEDGED"
    assert cmd_map[cmd_mute_id]["ack_message"] == "Executed MUTE_BUZZER"
    assert cmd_map[cmd_thr_id]["status"] == "FAILED"


def test_06_offline_detection_via_lwt(test_env):
    """Quy trình 6 (Mục 7.1): Phát hiện thiết bị offline qua bản tin MQTT LWT."""
    worker = test_env["worker"]
    db = test_env["db"]
    notifications = test_env["sent_notifications"]

    # Thiết bị online kèm firmware version
    worker._handle_status({
        "device_id": "ESP32_FIRE_001",
        "status": "ONLINE",
        "firmware_version": "v1.0.1",
    })
    dev_online = db.table("devices").select("*").eq("device_id", "ESP32_FIRE_001").single().execute().data
    assert dev_online["status"] == "ACTIVE"
    assert dev_online["firmware_version"] == "v1.0.1"

    # Broker phát LWT khi thiết bị mất kết nối đột ngột
    worker._handle_status({
        "device_id": "ESP32_FIRE_001",
        "status": "OFFLINE",
        "reason": "CONNECTION_LOST",
    })
    dev_offline = db.table("devices").select("*").eq("device_id", "ESP32_FIRE_001").single().execute().data
    assert dev_offline["status"] == "OFFLINE"

    alerts = db.table("alerts").select("*").eq("device_id", "ESP32_FIRE_001").execute().data
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "DEVICE_OFFLINE"
    assert alerts[0]["status"] == "TRIGGERED"
    assert len(notifications) == 1
    assert "MẤT KẾT NỐI THIẾT BỊ" in notifications[0]["message"]


def test_07_rule_engine_alerts_cooldown_and_acknowledge(test_env):
    """Quy trình 7 (Mục 7.1): Rule Engine sinh cảnh báo cháy 3 mức, cooldown và xác nhận xử lý."""
    client = test_env["client"]
    worker = test_env["worker"]
    notifications = test_env["sent_notifications"]
    operator_headers = make_auth_headers(client, "operator", "Operator@123456")

    # 1. Phát hiện lửa tại ESP32_FIRE_001 -> FIRE_EMERGENCY
    worker._handle_telemetry({
        "device_id": "ESP32_FIRE_001",
        "timestamp": int(time.time()),
        "gas_ppm": 780.0,
        "temperature": 66.5,
        "humidity": 42.0,
        "flame_detected": True,
        "local_alarm": True,
        "is_muted": False,
    })

    # 2. Gửi gói vượt ngưỡng lần 2 trong thời gian cooldown -> không tạo thêm alert spam
    worker._handle_telemetry({
        "device_id": "ESP32_FIRE_001",
        "timestamp": int(time.time()) + 1,
        "gas_ppm": 800.0,
        "temperature": 68.0,
        "humidity": 40.0,
        "flame_detected": True,
        "local_alarm": True,
        "is_muted": False,
    })

    # 3. Node ESP32_FIRE_002 vượt ngưỡng khói (450 PPM) -> SMOKE_WARNING
    worker._handle_telemetry({
        "device_id": "ESP32_FIRE_002",
        "timestamp": int(time.time()),
        "gas_ppm": 500.0,
        "temperature": 35.0,
        "humidity": 55.0,
        "flame_detected": False,
        "local_alarm": True,
        "is_muted": False,
    })

    alerts_resp = client.get("/api/v1/alerts", headers=operator_headers)
    assert alerts_resp.status_code == 200
    alerts = alerts_resp.json()
    assert len(alerts) == 2
    assert len(notifications) == 2

    fire_alert = next(a for a in alerts if a["device_id"] == "ESP32_FIRE_001")
    smoke_alert = next(a for a in alerts if a["device_id"] == "ESP32_FIRE_002")
    assert fire_alert["alert_type"] == "FIRE_EMERGENCY"
    assert smoke_alert["alert_type"] == "SMOKE_WARNING"

    # 4. Operator xác nhận xử lý cảnh báo trên thiết bị được phân quyền (ESP32_FIRE_001)
    ack_resp = client.put(
        f"/api/v1/alerts/{fire_alert['id']}/acknowledge",
        headers=operator_headers,
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "ACKNOWLEDGED"
    assert ack_resp.json()["resolved_at"] is not None


def test_08_device_lifecycle_maintenance_decommission_and_delete(test_env):
    """Quy trình 8 (Mục 7.1): Chuyển MAINTENANCE / DECOMMISSIONED và ràng buộc xóa thiết bị."""
    client = test_env["client"]
    published_commands = test_env["published_commands"]
    admin_headers = make_auth_headers(client, "admin", "Admin@123456")

    # 1. Không cho phép xóa khi thiết bị đang ACTIVE (409 Conflict)
    del_early = client.delete("/api/v1/devices/ESP32_FIRE_002", headers=admin_headers)
    assert del_early.status_code == 409

    # 2. Chuyển sang MAINTENANCE
    maint_resp = client.put(
        "/api/v1/devices/ESP32_FIRE_002/status",
        headers=admin_headers,
        json={"status": "MAINTENANCE"},
    )
    assert maint_resp.status_code == 200
    assert maint_resp.json()["device"]["status"] == "MAINTENANCE"
    assert published_commands[-1]["payload"]["action"] == "SET_LIFECYCLE"
    assert published_commands[-1]["payload"]["params"]["state"] == "MAINTENANCE"

    # 3. Thu hồi thiết bị (DECOMMISSIONED)
    decomm_resp = client.put(
        "/api/v1/devices/ESP32_FIRE_002/status",
        headers=admin_headers,
        json={"status": "DECOMMISSIONED"},
    )
    assert decomm_resp.status_code == 200
    assert decomm_resp.json()["device"]["status"] == "DECOMMISSIONED"
    assert published_commands[-1]["payload"]["params"]["state"] == "DECOMMISSIONED"

    # 4. Xóa liên kết thành công sau khi đã DECOMMISSIONED
    del_ok = client.delete("/api/v1/devices/ESP32_FIRE_002", headers=admin_headers)
    assert del_ok.status_code == 200
    assert del_ok.json()["device_id"] == "ESP32_FIRE_002"
