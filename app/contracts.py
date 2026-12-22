from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Strict):
    city: Literal["澄湾", "岚屿"] = "澄湾"
    version: Literal[1, 2] = 2
    source_channel: Literal["demo", "poster", "invite"] = "demo"
    consent_version: Literal["demo-v1"] | None = None
    fault: Literal["none", "timeout", "primary_down", "both_down", "bad_output"] = (
        "none"
    )


class Credentials(Strict):
    session_id: UUID
    session_token: str
    expires_in: int
    reply: str
    quick_replies: list[str]


class Message(Strict):
    text: str = Field(min_length=1, max_length=300)
    request_id: UUID | None = None


class Progress(Strict):
    done: int
    total: int = 7
    fields: list[str]


class Station(Strict):
    id: str
    name: str
    distance_km: float
    open_quota: int
    slots: list[str]


class Reference(Strict):
    city: str
    version: int
    source: str
    topic: str
    similarity: float
    score: float


class Candidate(Strict):
    id: UUID
    name_token: str
    phone_token: str | None = None
    birth_ym: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    area_text: str
    job_type: Literal["parttime", "fulltime", "undecided"]
    has_ebike: bool | None
    start_text: str
    experience_text: str
    health_cert: Literal["none", "holding", "processing", "unknown"] = "unknown"
    source_channel: str
    station_id: str | None = None
    status: Literal["complete"] = "complete"
    consent_version: str
    consent_at: datetime
    retention_until: datetime
    created_at: datetime
    updated_at: datetime


class Reply(Strict):
    reply: str
    quick_replies: list[str]
    progress: Progress
    actions: list[Literal["show_stations", "booking_confirmed", "handoff", "end_minor"]]
    mode: Literal["primary", "backup", "form", "local"] = "local"
    reference: Reference | None = None
    stations: list[Station] = []
    candidate: Candidate | None = None
    next_field: str | None = None
    tag: str


class Error(Strict):
    code: str
    message: str


class BodyToken(Strict):
    type: Literal["phone", "name", "id", "card", "mail", "other"]
    value: str = Field(min_length=1, max_length=100)


class Resolve(Strict):
    token: str = Field(pattern=r"^sim_name_[a-f0-9]{32}$")
    reason: Literal["核对模拟称呼", "验证演示接口"]


class Report(Strict):
    day: date
    turns: int
    dialogues: int
    markers: int
    by_tag: dict[str, int]
    calls: int
    tokens_reported: int
    timed_out: int
    median_ms: float | None
    sample: list[dict]
