from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Site = Literal["north", "lake", "west"]
Assign = Literal["station", "area", "round_robin"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Model):
    space: str = Field(default="demo", pattern=r"^(demo|test_[0-9a-f]{12})$")
    actor: Literal["operator", "manager", "viewer"] = "operator"


class Upload(Model):
    serials: list[int] = Field(min_length=1, max_length=500)
    assignment: Assign = "round_robin"
    station_id: Site = "north"


class Change(Model):
    status: Literal[
        "collecting",
        "complete",
        "booked",
        "interviewed",
        "hired",
        "rejected",
        "handoff",
    ]
    reason: str = Field(default="", max_length=100)
    booking_id: UUID | None = None


class Slot(Model):
    candidate_id: UUID
    station_id: Site
    slot_start: datetime
    previous_booking: UUID | None = None


class Redacted(Model):
    token: str = Field(pattern=r"^tel_sim_[0-9]{4}$")
    reason: str = Field(min_length=2, max_length=80)


class Cap(Model):
    capacity: int = Field(ge=0, le=140)


class Fields(Model):
    start_text: Literal["本周", "下周", "待确认"]
    job_type: Literal["fulltime", "parttime", "undecided"]
    has_ebike: bool | None
    health_cert: Literal["unknown", "processing", "holding", "none"]
    area_text: Literal["北堤街道", "西岸街道", "澄湖街道"]
    experience_text: Literal["无配送经历", "一年以内", "一年以上"]
    birth_ym: str = Field(
        pattern=r"^19[89][0-9]-(0[1-9]|1[0-2])$|^2000-(0[1-9]|1[0-2])$"
    )


class Reservation(Model):
    id: UUID
    candidate_id: UUID
    station_id: Site
    slot_start: datetime
    status: Literal["booked", "cancelled", "done", "no_show"]


class ErrorBody(Model):
    code: int
    message: str


class Session(Model):
    access_token: str
    watermark: str


class ImportResult(Model):
    rows: int
    added: int
    duplicate: int
    assignment: Assign


class Candidate(Fields):
    id: UUID
    serial: int
    name_token: str
    phone_token: str
    source_channel: str
    station_id: Site
    assignee: str
    status: Literal[
        "new",
        "collecting",
        "complete",
        "booked",
        "interviewed",
        "hired",
        "rejected",
        "handoff",
    ]
    consent_version: str
    consent_at: datetime
    retention_until: datetime
    created_at: datetime
    updated_at: datetime
    name: str
    phone_mask: str
    intent: str
    review_note: str
    summary: str


class Record(Model):
    category: str
    actor: str
    stamp: datetime
    details: dict


class Profile(Candidate):
    history: list[Record]


class Availability(Model):
    slot_start: datetime
    places: int


class Quota(Model):
    open_quota: int


class Station(Quota):
    id: Site
    name: str
    lat: float
    lng: float
    capacity: int
    distance_km: float
    slots: list[Availability]


class Changed(Model):
    id: UUID
    status: str


class Saved(Model):
    saved: bool


class Reveal(Model):
    value: str
    display_once: bool


class Counters(Model):
    total: int
    sent: int
    attempts: int
    received: int
