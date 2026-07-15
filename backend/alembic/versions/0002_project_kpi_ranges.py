"""Проектные границы нормирования показателей (раздел 2.2 ВКР).

Границы kᵢ,min и kᵢ,max задаются либо нормативным порогом, либо статистикой
проекта за предшествующий период. Второй случай хранится в projects.kpi_ranges:
{код KPI: [min, max]}. Пустой словарь — используются умолчания каталога.

Миграция идемпотентна: начальная ревизия 0001 создаёт схему через
Base.metadata.create_all, то есть на чистой базе таблица projects возникает уже
с текущим набором колонок, включая kpi_ranges. Поэтому колонка добавляется
только там, где её ещё нет, — при обновлении ранее развёрнутой базы.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-15
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLE = "projects"
COLUMN = "kpi_ranges"


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns(TABLE)
    return any(c["name"] == COLUMN for c in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column(
            TABLE, sa.Column(COLUMN, sa.JSON(), nullable=False, server_default="{}")
        )


def downgrade() -> None:
    if _has_column():
        op.drop_column(TABLE, COLUMN)
