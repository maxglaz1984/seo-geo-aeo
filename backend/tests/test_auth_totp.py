"""Тесты второго фактора TOTP (раздел 1.3.4 ВКР) и экспорта отчётов (ФТ-12)."""
import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Project, Role, User
from app.security import hash_password, generate_totp_secret, verify_totp


@pytest.fixture()
def client():
    # StaticPool обязателен: SQLite в памяти живёт внутри соединения, и без общего
    # пула каждая сессия открывала бы собственную пустую базу
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)

    session = TestingSession()
    user = User(username="admin", email="a@example.com",
                hashed_password=hash_password("admin123"), role=Role.admin)
    session.add(user)
    session.flush()
    session.add(Project(name="Демо", domain="example.ru", owner_id=user.id,
                        vvi_weights={"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2},
                        kpi_ranges={}))
    session.commit()
    session.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, **extra):
    return client.post("/api/v1/auth/login",
                       json={"username": "admin", "password": "admin123", **extra})


class TestTotpVerification:
    def test_valid_code_accepted(self):
        secret = generate_totp_secret()
        code = pyotp.TOTP(secret).now()
        assert verify_totp(secret, code)

    def test_code_with_spaces_normalized(self):
        secret = generate_totp_secret()
        code = pyotp.TOTP(secret).now()
        assert verify_totp(secret, f" {code[:3]} {code[3:]} ")

    def test_wrong_code_rejected(self):
        assert not verify_totp(generate_totp_secret(), "000000")

    def test_empty_inputs_rejected(self):
        assert not verify_totp("", "123456")
        assert not verify_totp(generate_totp_secret(), "")


class TestLoginFlow:
    def test_single_factor_login_without_totp(self, client):
        assert login(client).status_code == 200

    def test_totp_setup_confirm_then_two_step_login(self, client):
        token = login(client).json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        setup = client.post("/api/v1/auth/2fa/setup", headers=auth).json()
        secret = setup["secret"]
        assert setup["otpauth_uri"].startswith("otpauth://totp/")

        # до подтверждения вход остаётся одношаговым
        assert login(client).status_code == 200

        confirm = client.post("/api/v1/auth/2fa/confirm",
                              json={"code": pyotp.TOTP(secret).now()}, headers=auth)
        assert confirm.status_code == 200 and confirm.json()["totp_enabled"] is True

        # теперь пароля без кода недостаточно — сервер просит второй фактор
        r = login(client)
        assert r.status_code == 401 and r.json()["detail"] == "totp_required"

        # верный код завершает вход
        assert login(client, totp_code=pyotp.TOTP(secret).now()).status_code == 200
        # неверный код отклоняется
        assert login(client, totp_code="000000").status_code == 401

    def test_disable_returns_to_single_factor(self, client):
        token = login(client).json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        secret = client.post("/api/v1/auth/2fa/setup", headers=auth).json()["secret"]
        client.post("/api/v1/auth/2fa/confirm",
                    json={"code": pyotp.TOTP(secret).now()}, headers=auth)

        assert client.post("/api/v1/auth/2fa/disable",
                           json={"password": "wrong"}, headers=auth).status_code == 401
        ok = client.post("/api/v1/auth/2fa/disable",
                         json={"password": "admin123"}, headers=auth)
        assert ok.status_code == 200 and ok.json()["totp_enabled"] is False
        assert login(client).status_code == 200


class TestReportsExport:
    def test_xlsx_export(self, client):
        token = login(client).json()["access_token"]
        r = client.get("/api/v1/projects/1/reports?fmt=xlsx",
                       headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        assert r.content[:2] == b"PK"      # xlsx — это zip-контейнер
        assert "attachment" in r.headers["content-disposition"]

    def test_pdf_export(self, client):
        token = login(client).json()["access_token"]
        r = client.get("/api/v1/projects/1/reports?fmt=pdf",
                       headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"
        assert r.content[:5] == b"%PDF-"

    def test_unknown_format_rejected(self, client):
        token = login(client).json()["access_token"]
        r = client.get("/api/v1/projects/1/reports?fmt=csv",
                       headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 422
