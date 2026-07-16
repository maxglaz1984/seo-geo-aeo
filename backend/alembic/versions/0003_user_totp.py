"""Двухфакторная аутентификация TOTP (раздел 1.3.4 ВКР).

Секрет второго фактора хранится у учётной записи; признак totp_enabled
включается только после подтверждения кода из приложения-аутентификатора.

Как и ревизия 0002, миграция идемпотентна: начальная ревизия создаёт схему
через Base.metadata.create_all, поэтому на чистой базе колонки уже существуют.

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-16
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLE = "users"
COLUMNS = {
    "totp_secret": sa.Column("totp_secret", sa.String(64), nullable=True),
    "totp_enabled": sa.Column("totp_enabled", sa.Boolean(), nullable=False,
                              server_default=sa.false()),
}


def _existing() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}


def upgrade() -> None:
    existing = _existing()
    for name, column in COLUMNS.items():
        if name not in existing:
            op.add_column(TABLE, column)


def downgrade() -> None:
    existing = _existing()
    for name in COLUMNS:
        if name in existing:
            op.drop_column(TABLE, name)
