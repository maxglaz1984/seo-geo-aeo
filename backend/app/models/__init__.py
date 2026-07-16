"""ORM-модели логической модели данных (раздел 2.5 ВКР).

Семь основных сущностей: Project, User, Keyword, Ranking, Metric,
AIAnswer, Recommendation; плюс служебные Notification и ProjectSource.
"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    admin = "admin"              # администратор
    specialist = "specialist"    # SEO-специалист
    marketer = "marketer"        # маркетолог
    observer = "observer"        # наблюдатель (только чтение)


class Engine(str, enum.Enum):
    yandex = "yandex"
    google = "google"


class AIEngine(str, enum.Enum):
    google_aio = "google_aio"    # Google AI Overviews
    yandex_neuro = "yandex_neuro"
    alice = "alice"              # поиск с Алисой


class CiteType(str, enum.Enum):
    direct_link = "direct_link"      # прямая ссылка
    brand_mention = "brand_mention"  # упоминание бренда
    text_quote = "text_quote"        # цитата текста


class KpiGroup(str, enum.Enum):
    seo = "seo"    # классическая поисковая оптимизация
    tech = "tech"  # техническое здоровье
    geo = "geo"    # локальное присутствие
    aeo = "aeo"    # присутствие в ответах поисковых систем


class RecStatus(str, enum.Enum):
    new = "new"
    in_progress = "in_progress"
    done = "done"
    dismissed = "dismissed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.specialist)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Двухфакторная аутентификация TOTP (раздел 1.3.4). Секрет хранится только
    # для учётных записей, у которых второй фактор подключён и подтверждён;
    # до подтверждения totp_enabled остаётся False, и вход идёт по одному фактору
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="owner")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str] = mapped_column(String(255), index=True)
    region: Mapped[str] = mapped_column(String(128), default="Москва")
    region_id: Mapped[int] = mapped_column(Integer, default=213)  # код региона (Яндекс: 213 — Москва)
    engines: Mapped[list] = mapped_column(JSON, default=lambda: ["yandex", "google"])
    # Веса групп показателей Wg для верхнего уровня свёртки VVI (Σ Wg = 1),
    # задаются экспертно по типу проекта (раздел 2.2)
    vvi_weights: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
    )
    # Границы нормирования kᵢ,min/kᵢ,max по статистике проекта за предшествующий
    # период: {код KPI: [min, max]}. Перекрывают нормативные умолчания каталога
    # для масштабозависимых показателей (трафик, страницы, ссылочная масса)
    kpi_ranges: Mapped[dict] = mapped_column(JSON, default=dict)
    vvi_threshold: Mapped[float] = mapped_column(Float, default=60.0)  # V*
    vvi_max_drop: Mapped[float] = mapped_column(Float, default=2.0)    # δ
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(back_populates="projects")
    keywords: Mapped[list["Keyword"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    sources: Mapped[list["ProjectSource"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Keyword(Base):
    __tablename__ = "keywords"
    __table_args__ = (UniqueConstraint("project_id", "phrase", name="uq_keyword_phrase"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    phrase: Mapped[str] = mapped_column(String(512))
    intent: Mapped[str] = mapped_column(String(32), default="informational")  # тип интента
    priority: Mapped[int] = mapped_column(Integer, default=3)                 # 1 (высший) … 5
    frequency: Mapped[int] = mapped_column(Integer, default=0)                # частотность
    target_url: Mapped[str] = mapped_column(String(1024), default="")
    ai_monitor: Mapped[bool] = mapped_column(Boolean, default=True)           # помечена для ИИ-мониторинга
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="keywords")


class Ranking(Base):
    """Замер позиции по фразе на дату (самая массовая таблица)."""

    __tablename__ = "rankings"

    id: Mapped[int] = mapped_column(primary_key=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.id"), index=True)
    engine: Mapped[Engine] = mapped_column(Enum(Engine), index=True)
    position: Mapped[int] = mapped_column(Integer)  # 101 = не найдено в ТОП-100
    url: Mapped[str] = mapped_column(String(1024), default="")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Metric(Base):
    """Каноническая строка «один факт — одна строка» (таблица 5 ВКР)."""

    __tablename__ = "metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    source: Mapped[str] = mapped_column(String(32))       # gsc, ya_wm, metrika, gbp, ya_business, serp, crux, ga4
    metric_code: Mapped[str] = mapped_column(String(64), index=True)  # код из каталога KPI
    keyword_id: Mapped[int | None] = mapped_column(ForeignKey("keywords.id"), nullable=True)
    url: Mapped[str] = mapped_column(String(1024), default="")
    region_id: Mapped[int] = mapped_column(Integer, default=0)
    engine: Mapped[str] = mapped_column(String(16), default="")  # yandex / google / ""
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    value: Mapped[float] = mapped_column(Float)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class AIAnswer(Base):
    """Факт присутствия домена в генеративном ответе."""

    __tablename__ = "ai_answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.id"), index=True)
    ai_engine: Mapped[AIEngine] = mapped_column(Enum(AIEngine))
    ai_present: Mapped[bool] = mapped_column(Boolean)                  # есть ли ИИ-блок в выдаче
    domain_cited: Mapped[bool] = mapped_column(Boolean, default=False)
    cite_position: Mapped[int | None] = mapped_column(Integer, nullable=True)  # порядок цитирования
    cite_type: Mapped[CiteType | None] = mapped_column(Enum(CiteType), nullable=True)
    cited_urls: Mapped[list] = mapped_column(JSON, default=list)
    snapshot_path: Mapped[str] = mapped_column(String(1024), default="")  # HTML-снимок выдачи
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Recommendation(Base):
    """Сформированное системой действие с объяснением (раздел 2.6 ВКР)."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    group: Mapped[KpiGroup] = mapped_column(Enum(KpiGroup))
    rec_type: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(512))
    description: Mapped[str] = mapped_column(Text, default="")  # объяснение: показатель, факт, цель, вклад в VVI
    metric_code: Mapped[str] = mapped_column(String(64), default="")
    fact_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    expected_effect: Mapped[float] = mapped_column(Float, default=0.0)  # ожидаемый эффект (вклад в VVI)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)       # уверенность 0…1
    effort: Mapped[float] = mapped_column(Float, default=1.0)           # трудоёмкость, чел.-часы
    priority: Mapped[float] = mapped_column(Float, default=0.0)         # эффект × уверенность / трудоёмкость
    status: Mapped[RecStatus] = mapped_column(Enum(RecStatus), default=RecStatus.new)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    """Уведомление о существенном отклонении показателей."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    level: Mapped[str] = mapped_column(String(16), default="info")  # info / warning / critical
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProjectSource(Base):
    """Конфигурация коннектора источника данных для проекта."""

    __tablename__ = "project_sources"
    __table_args__ = (UniqueConstraint("project_id", "code", name="uq_project_source"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))  # gsc, ya_wm, metrika, gbp, ya_business, serp, crux, ga4
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    credentials: Mapped[dict] = mapped_column(JSON, default=dict)  # OAuth-токены (шифруются на уровне БД/диска)

    project: Mapped[Project] = relationship(back_populates="sources")
