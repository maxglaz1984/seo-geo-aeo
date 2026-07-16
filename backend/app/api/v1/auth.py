"""Аутентификация: OAuth 2.0 password flow с JWT-токенами.

Дополнительно поддержан второй фактор TOTP (раздел 1.3.4). Если у учётной записи
второй фактор подключён, вход двухшаговый: сначала логин и пароль, затем код из
приложения-аутентификатора. Управление вторым фактором вынесено в /auth/2fa/*.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import RefreshRequest, TokenPair, UserOut
from app.security import (
    create_token,
    decode_token,
    generate_totp_secret,
    get_current_user,
    totp_uri,
    verify_password,
    verify_totp,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    totp_code: str | None = None


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class TotpConfirmRequest(BaseModel):
    code: str


class TotpDisableRequest(BaseModel):
    password: str


@router.post("/login", response_model=TokenPair)
def login(form: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == form.username))
    if user is None or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Учётная запись отключена")
    if user.totp_enabled:
        if not form.totp_code:
            # Пароль верен, но нужен второй фактор — клиент показывает поле кода.
            # Код 401 с этим маркером отличает «нужен код» от «неверный пароль».
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "totp_required")
        if not verify_totp(user.totp_secret, form.totp_code):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный код подтверждения")
    return TokenPair(access_token=create_token(user, "access"),
                     refresh_token=create_token(user, "refresh"))


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token, expected_type="refresh")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return TokenPair(access_token=create_token(user, "access"),
                     refresh_token=create_token(user, "refresh"))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/2fa/setup", response_model=TotpSetupOut)
def totp_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Начать подключение второго фактора: сгенерировать секрет и ссылку otpauth.

    Секрет сохраняется, но второй фактор ещё не активируется — вход остаётся
    одношаговым, пока пользователь не подтвердит код в /2fa/confirm.
    """
    if user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Второй фактор уже подключён")
    secret = generate_totp_secret()
    user.totp_secret = secret
    db.commit()
    return TotpSetupOut(secret=secret, otpauth_uri=totp_uri(user, secret))


@router.post("/2fa/confirm", response_model=UserOut)
def totp_confirm(body: TotpConfirmRequest, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Подтвердить подключение второго фактора кодом из приложения."""
    if user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Второй фактор уже подключён")
    if not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Сначала выполните /2fa/setup")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный код подтверждения")
    user.totp_enabled = True
    db.commit()
    db.refresh(user)
    return user


@router.post("/2fa/disable", response_model=UserOut)
def totp_disable(body: TotpDisableRequest, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Отключить второй фактор. Требует подтверждения паролем."""
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный пароль")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    db.refresh(user)
    return user
