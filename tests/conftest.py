import copy
import importlib
import os
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

# Đảm bảo import được backend/app.* trước khi load các module ứng dụng
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Thiết lập biến môi trường mock để app.core.config & app.core.database khởi tạo an toàn offline
os.environ["SUPABASE_URL"] = "https://mock-project.supabase.co"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZSIsInJvbGUiOiJzZXJ2aWNlX3JvbGUifQ."
    "mock_signature_for_local_tests"
)
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_CHAT_ID"] = ""
os.environ["ALERT_COOLDOWN_SEC"] = "60"

import app.core.database as core_database
import app.core.security as core_security
import app.main as app_main
from app.api.v1.endpoints import alerts as alerts_ep
from app.api.v1.endpoints import audit as audit_ep
from app.api.v1.endpoints import auth as auth_ep
from app.api.v1.endpoints import control as control_ep
from app.api.v1.endpoints import devices as devices_ep
from app.api.v1.endpoints import telemetry as telemetry_ep
from app.api.v1.endpoints import users as users_ep

mqtt_worker_mod = importlib.import_module("app.mqtt.worker")
rule_engine_mod = importlib.import_module("app.services.rule_engine")


class MockResponse:
    def __init__(self, data: Any, count: Optional[int] = None):
        self.data = data
        self.count = count


class _NotFilterProxy:
    def __init__(self, query: "MockTableQuery"):
        self._query = query

    def is_(self, column: str, value: Any) -> "MockTableQuery":
        if str(value).lower() == "null":
            self._query._filters.append(lambda row: row.get(column) is not None)
        else:
            self._query._filters.append(lambda row: row.get(column) != value)
        return self._query


class MockTableQuery:
    def __init__(self, db: "MockSupabase", table_name: str):
        self._db = db
        self._table_name = table_name
        self._op = "select"
        self._count_mode: Optional[str] = None
        self._filters: List[Any] = []
        self._order_col: Optional[str] = None
        self._order_desc: bool = False
        self._limit: Optional[int] = None
        self._range: Optional[tuple[int, int]] = None
        self._single: bool = False
        self._payload: Any = None
        self.not_ = _NotFilterProxy(self)

    def select(self, columns: str = "*", count: Optional[str] = None) -> "MockTableQuery":
        self._op = "select"
        self._count_mode = count
        return self

    def insert(self, data: Any) -> "MockTableQuery":
        self._op = "insert"
        self._payload = data
        return self

    def update(self, data: Dict[str, Any]) -> "MockTableQuery":
        self._op = "update"
        self._payload = data
        return self

    def upsert(self, data: Any) -> "MockTableQuery":
        self._op = "upsert"
        self._payload = data
        return self

    def delete(self) -> "MockTableQuery":
        self._op = "delete"
        return self

    def eq(self, column: str, value: Any) -> "MockTableQuery":
        self._filters.append(lambda row: str(row.get(column)) == str(value) if row.get(column) is not None and value is not None else row.get(column) == value)
        return self

    def neq(self, column: str, value: Any) -> "MockTableQuery":
        self._filters.append(lambda row: row.get(column) != value)
        return self

    def gte(self, column: str, value: Any) -> "MockTableQuery":
        self._filters.append(lambda row: row.get(column) is not None and str(row.get(column)) >= str(value))
        return self

    def lte(self, column: str, value: Any) -> "MockTableQuery":
        self._filters.append(lambda row: row.get(column) is not None and str(row.get(column)) <= str(value))
        return self

    def ilike(self, column: str, pattern: str) -> "MockTableQuery":
        needle = pattern.strip("%").lower()
        self._filters.append(lambda row: needle in str(row.get(column, "")).lower())
        return self

    def or_(self, expr: str) -> "MockTableQuery":
        clauses = [part.strip() for part in expr.split(",") if part.strip()]

        def matcher(row: Dict[str, Any]) -> bool:
            for clause in clauses:
                parts = clause.split(".", 2)
                if len(parts) == 3 and parts[1] == "eq":
                    col, val = parts[0], parts[2]
                    if row.get(col) is not None and str(row.get(col)) == val:
                        return True
            return False

        self._filters.append(matcher)
        return self

    def order(self, column: str, desc: bool = False) -> "MockTableQuery":
        self._order_col = column
        self._order_desc = desc
        return self

    def limit(self, count: int) -> "MockTableQuery":
        self._limit = count
        return self

    def range(self, start: int, end: int) -> "MockTableQuery":
        self._range = (start, end)
        return self

    def single(self) -> "MockTableQuery":
        self._single = True
        return self

    def _matches(self, row: Dict[str, Any]) -> bool:
        return all(fn(row) for fn in self._filters)

    def execute(self) -> MockResponse:
        with self._db._lock:
            rows = self._db._tables.setdefault(self._table_name, [])

            if self._op == "select":
                matched = [copy.deepcopy(r) for r in rows if self._matches(r)]
                total_count = len(matched) if self._count_mode == "exact" else None
                if self._order_col:
                    matched.sort(
                        key=lambda r: (r.get(self._order_col) is None, str(r.get(self._order_col) or "")),
                        reverse=self._order_desc,
                    )
                if self._range is not None:
                    start, end = self._range
                    matched = matched[start : end + 1]
                elif self._limit is not None:
                    matched = matched[: self._limit]
                if self._single:
                    return MockResponse(matched[0] if matched else None, count=total_count)
                return MockResponse(matched, count=total_count)

            if self._op == "insert":
                items = self._payload if isinstance(self._payload, list) else [self._payload]
                inserted = []
                for item in items:
                    row = self._db._prepare_row(self._table_name, copy.deepcopy(item))
                    rows.append(row)
                    inserted.append(copy.deepcopy(row))
                return MockResponse(inserted)

            if self._op == "upsert":
                items = self._payload if isinstance(self._payload, list) else [self._payload]
                pk = self._db._pk_map.get(self._table_name, "id")
                result = []
                for item in items:
                    row_in = copy.deepcopy(item)
                    pk_val = row_in.get(pk)
                    existing = next((r for r in rows if pk_val is not None and str(r.get(pk)) == str(pk_val)), None)
                    if existing is not None:
                        existing.update(row_in)
                        result.append(copy.deepcopy(existing))
                    else:
                        new_row = self._db._prepare_row(self._table_name, row_in)
                        rows.append(new_row)
                        result.append(copy.deepcopy(new_row))
                return MockResponse(result)

            if self._op == "update":
                updated = []
                for row in rows:
                    if self._matches(row):
                        row.update(copy.deepcopy(self._payload))
                        updated.append(copy.deepcopy(row))
                return MockResponse(updated)

            if self._op == "delete":
                kept = []
                deleted = []
                for row in rows:
                    if self._matches(row):
                        deleted.append(copy.deepcopy(row))
                    else:
                        kept.append(row)
                self._db._tables[self._table_name] = kept
                return MockResponse(deleted)

            return MockResponse([])


class MockSupabaseAuthAdmin:
    def __init__(self):
        self.created_users: List[Dict[str, Any]] = []
        self.deleted_users: List[str] = []

    def create_user(self, payload: Dict[str, Any]) -> Any:
        uid = str(uuid.uuid4())
        self.created_users.append({"id": uid, **payload})
        return SimpleNamespace(user=SimpleNamespace(id=uid, email=payload.get("email")))

    def delete_user(self, user_id: str) -> None:
        self.deleted_users.append(user_id)


class MockSupabaseAuth:
    def __init__(self):
        self.admin = MockSupabaseAuthAdmin()

    def get_user(self, token: str) -> Any:
        raise ValueError("Invalid Supabase token in test environment")

    def sign_in_with_password(self, credentials: Dict[str, Any]) -> Any:
        return SimpleNamespace(user=None, session=None)


class MockSupabase:
    """Mô phỏng Supabase PostgREST + Auth in-memory để chạy kiểm thử độc lập."""

    def __init__(self):
        self._lock = threading.RLock()
        self._seq: Dict[str, int] = {
            "telemetry": 0,
            "alerts": 0,
            "command_logs": 0,
            "audit_logs": 0,
        }
        self._pk_map = {
            "users": "id",
            "devices": "device_id",
            "telemetry": "id",
            "alerts": "id",
            "command_logs": "id",
            "audit_logs": "id",
        }
        self._tables: Dict[str, List[Dict[str, Any]]] = {
            "users": [],
            "devices": [],
            "telemetry": [],
            "alerts": [],
            "command_logs": [],
            "audit_logs": [],
        }
        self.auth = MockSupabaseAuth()

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _prepare_row(self, table_name: str, row: Dict[str, Any]) -> Dict[str, Any]:
        now_iso = self._now_iso()
        if table_name in self._seq:
            self._seq[table_name] += 1
            row.setdefault("id", self._seq[table_name])
        elif table_name == "users":
            row.setdefault("id", str(uuid.uuid4()))
            row.setdefault("is_active", True)

        if table_name == "devices":
            row.setdefault("status", "REGISTERED")
            row.setdefault("smoke_threshold", 400.0)
            row.setdefault("temp_threshold", 55.0)
            row.setdefault("firmware_version", "v1.0.0")
            row.setdefault("created_at", now_iso)
            row.setdefault("updated_at", now_iso)
        elif table_name == "telemetry":
            row.setdefault("recorded_at", f"{now_iso}-{self._seq['telemetry']:06d}")
            row.setdefault("timestamp", now_iso)
        elif table_name == "alerts":
            row.setdefault("status", "TRIGGERED")
            row.setdefault("triggered_at", now_iso)
        elif table_name == "command_logs":
            row.setdefault("status", "SENT")
            row.setdefault("created_at", now_iso)
            row.setdefault("updated_at", now_iso)
        elif table_name == "audit_logs":
            row.setdefault("created_at", now_iso)
        elif table_name == "users":
            row.setdefault("created_at", now_iso)
        return row

    def table(self, table_name: str) -> MockTableQuery:
        return MockTableQuery(self, table_name)


def seed_mock_db(db: MockSupabase) -> Dict[str, Any]:
    users = [
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "username": "admin",
            "email": "admin@firealert.iot",
            "password_hash": core_security.get_password_hash("Admin@123456"),
            "full_name": "Quản Trị Viên Hệ Thống",
            "role": "ADMIN",
            "is_active": True,
        },
        {
            "id": "22222222-2222-2222-2222-222222222222",
            "username": "operator",
            "email": "operator@firealert.iot",
            "password_hash": core_security.get_password_hash("Operator@123456"),
            "full_name": "Kỹ Thuật Viên Vận Hành",
            "role": "OPERATOR",
            "is_active": True,
        },
        {
            "id": "33333333-3333-3333-3333-333333333333",
            "username": "viewer",
            "email": "viewer@firealert.iot",
            "password_hash": core_security.get_password_hash("Viewer@123456"),
            "full_name": "Giám Sát Viên Ca Trực",
            "role": "VIEWER",
            "is_active": True,
        },
    ]
    for u in users:
        db.table("users").insert(u).execute()

    devices = [
        {
            "device_id": "ESP32_FIRE_001",
            "name": "Node Báo Cháy Phòng Khách",
            "location": "Tầng 1 - Phòng Khách",
            "auth_token": "tok_esp32_livingroom_prod_7f8a9b",
            "status": "ACTIVE",
            "smoke_threshold": 400.0,
            "temp_threshold": 55.0,
            "firmware_version": "v1.0.0",
            "assigned_user_id": "22222222-2222-2222-2222-222222222222",
        },
        {
            "device_id": "ESP32_FIRE_002",
            "name": "Node Báo Cháy Nhà Bếp",
            "location": "Tầng 1 - Khu Vực Bếp Gas",
            "auth_token": "tok_esp32_kitchen_prod_3c4d5e",
            "status": "ACTIVE",
            "smoke_threshold": 450.0,
            "temp_threshold": 60.0,
            "firmware_version": "v1.0.0",
            "assigned_user_id": "11111111-1111-1111-1111-111111111111",
        },
    ]
    for d in devices:
        db.table("devices").insert(d).execute()

    return {"users": users, "devices": devices}


def patch_backend_runtime(monkeypatch: Optional[pytest.MonkeyPatch], db: MockSupabase):
    published_commands: List[Dict[str, Any]] = []
    sent_notifications: List[Dict[str, Any]] = []

    def fake_publish_command(device_id: str, payload: dict) -> None:
        published_commands.append({"device_id": device_id, "payload": copy.deepcopy(payload)})

    def fake_send_notification(message: str, camera_url: Optional[str] = None, attach_photo: bool = True) -> None:
        sent_notifications.append({
            "message": message,
            "camera_url": camera_url,
            "attach_photo": attach_photo,
        })

    modules_with_supabase = [
        core_database,
        core_security,
        mqtt_worker_mod,
        rule_engine_mod,
        auth_ep,
        users_ep,
        devices_ep,
        telemetry_ep,
        alerts_ep,
        control_ep,
        audit_ep,
    ]

    if monkeypatch is not None:
        for mod in modules_with_supabase:
            monkeypatch.setattr(mod, "supabase", db)
        monkeypatch.setattr(mqtt_worker_mod.mqtt_worker, "start", lambda: None)
        monkeypatch.setattr(mqtt_worker_mod.mqtt_worker, "stop", lambda: None)
        monkeypatch.setattr(mqtt_worker_mod.mqtt_worker, "publish_command", fake_publish_command)
        monkeypatch.setattr(rule_engine_mod, "send_alert_notification", fake_send_notification)
        monkeypatch.setattr(mqtt_worker_mod, "send_alert_notification", fake_send_notification)
    else:
        for mod in modules_with_supabase:
            setattr(mod, "supabase", db)
        mqtt_worker_mod.mqtt_worker.start = lambda: None
        mqtt_worker_mod.mqtt_worker.stop = lambda: None
        mqtt_worker_mod.mqtt_worker.publish_command = fake_publish_command
        rule_engine_mod.send_alert_notification = fake_send_notification
        mqtt_worker_mod.send_alert_notification = fake_send_notification

    rule_engine_mod._last_alert_timestamps.clear()
    return published_commands, sent_notifications


@pytest.fixture()
def test_env(monkeypatch: pytest.MonkeyPatch):
    db = MockSupabase()
    seed_mock_db(db)
    published_commands, sent_notifications = patch_backend_runtime(monkeypatch, db)

    with TestClient(app_main.app) as client:
        yield {
            "client": client,
            "db": db,
            "published_commands": published_commands,
            "sent_notifications": sent_notifications,
            "worker": mqtt_worker_mod.mqtt_worker,
        }


def make_auth_headers(client: TestClient, username: str, password: str) -> Dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, f"Đăng nhập thất bại cho {username}: {resp.text}"
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}
