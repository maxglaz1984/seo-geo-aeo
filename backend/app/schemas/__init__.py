"""Pydantic-схемы REST API (переиспользуются слоем сбора и интерфейсом)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    full_name: str
    role: str
    totp_enabled: bool = False


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    domain: str = Field(min_length=3, max_length=255)
    region: str = "Москва"
    region_id: int = 213
    engines: list[str] = ["yandex", "google"]


class ProjectUpdate(BaseModel):
    name: str | None = None
    region: str | None = None
    region_id: int | None = None
    engines: list[str] | None = None
    vvi_weights: dict[str, float] | None = None      # веса групп Wg
    kpi_ranges: dict[str, list[float]] | None = None  # границы kᵢ,min/kᵢ,max по проекту
    vvi_threshold: float | None = None
    vvi_max_drop: float | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    domain: str
    region: str
    region_id: int
    engines: list
    vvi_weights: dict
    kpi_ranges: dict
    vvi_threshold: float
    vvi_max_drop: float
    created_at: datetime


class KeywordIn(BaseModel):
    phrase: str = Field(min_length=1, max_length=512)
    intent: str = "informational"
    priority: int = Field(default=3, ge=1, le=5)
    frequency: int = 0
    target_url: str = ""
    ai_monitor: bool = True


class KeywordBulkIn(BaseModel):
    items: list[KeywordIn]


class KeywordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    phrase: str
    intent: str
    priority: int
    frequency: int
    target_url: str
    ai_monitor: bool


class KeywordList(BaseModel):
    items: list[KeywordOut]
    total: int


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    group: str
    rec_type: str
    title: str
    description: str
    metric_code: str
    fact_value: float | None
    target_value: float | None
    expected_effect: float
    confidence: float
    effort: float
    priority: float
    status: str
    created_at: datetime


class RecommendationPatch(BaseModel):
    status: str = Field(pattern="^(new|in_progress|done|dismissed)$")


class SourceOut(BaseModel):
    code: str
    name: str
    enabled: bool
    optional: bool
    warning: str


class SourcePatch(BaseModel):
    enabled: bool


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    level: str
    message: str
    created_at: datetime
