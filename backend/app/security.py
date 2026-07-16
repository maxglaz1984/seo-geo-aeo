"""Безопасность: bcrypt-хеширование, JWT (OAuth 2.0), ролевая модель RBAC.

Access-токен короткоживущий, содержит идентификатор пользователя и роль —
права проверяются без обращения к БД; refresh-токен служит для продления сессии.
Роли: администратор, SEO-специалист, маркетолог, наблюдатель (только чтение).
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pyotp
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Role, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")

TOTP_ISSUER = "Система анализа SEO/GEO/AEO"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def generate_totp_secret() -> str:
    """Секрет второго фактора в кодировке base32 (раздел 1.3.4)."""
    return pyotp.random_base32()


def totp_uri(user: User, secret: str) -> str:
    """Ссылка otpauth:// для приложения-аутентификатора."""
    label = quote(f"{TOTP_ISSUER}:{user.username}", safe=":@")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(TOTP_ISSUER)}"


def verify_totp(secret: str, code: str) -> bool:
    """Проверка одноразового кода.

    Допуск в один шаг (valid_window=1) компенсирует расхождение часов клиента и
    сервера: без него код, введённый на границе 30-секундного окна, отвергался бы
    при верном устройстве.
    """
    if not secret or not code:
        return False
    return pyotp.TOTP(secret).verify(code.strip().replace(" ", ""), valid_window=1)


def create_token(user: User, token_type: str = "access") -> str:
    if token_type == "access":
        expires = timedelta(minutes=settings.access_token_expire_minutes)
    else:
        expires = timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "type": token_type,
        "exp": datetime.now(timezone.utc) + expires,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str = "access") -> dict:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный токен") from exc
    if payload.get("type") != expected_type:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный тип токена")
    return payload


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    payload = decode_token(token)
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден или отключён")
    return user


# Права по ролям: наблюдатель — только чтение; управление фразами и настройками —
# специалист и администратор; управление пользователями — администратор.
WRITE_ROLES = {Role.admin, Role.specialist}
READ_ROLES = {Role.admin, Role.specialist, Role.marketer, Role.observer}


def require_writer(user: User = Depends(get_current_user)) -> User:
    if user.role not in WRITE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав (требуется роль специалиста)")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Требуется роль администратора")
    return user
