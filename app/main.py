"""Isolated H5 integration mock. Synthetic catalogue values only."""

import asyncio
import hashlib
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import asyncpg
from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from starlette.exceptions import HTTPException as StarHTTPError

from .domain import (
    CHANNELS,
    CHOICES,
    NOTICE,
    POLICY,
    TTL,
    apply,
    event,
    fail,
    new_data,
    state,
)

R = "/api/v1"
B = R + "/agent/sessions"
SECURITY = HTTPBearer(auto_error=False)


def byt(x):
    return json.dumps(
        x, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


async def purge(pool):
    while True:
        await pool.execute("delete from sample where until_at<=now()")
        await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app):
    if os.getenv("DEMO_MODE") != "1":
        raise RuntimeError("Requires isolated DEMO_MODE")
    app.state.pool = await asyncpg.create_pool(
        host="db", user="sample", database="sample", min_size=2, max_size=8
    )
    app.state.cache = Redis(
        host="cache", decode_responses=True, socket_connect_timeout=2, socket_timeout=2
    )
    await app.state.cache.ping()
    app.state.sign = secrets.token_bytes(32)
    await app.state.pool.execute(
        "create table if not exists sample (sid uuid primary key, until_at timestamptz not null, payload jsonb not null)"
    )
    worker = asyncio.create_task(purge(app.state.pool))
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        await app.state.cache.aclose()
        await app.state.pool.close()


app = FastAPI(
    title="Seaglass H5 · synthetic service",
    version="1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=R + "/openapi.json",
)
app.add_middleware(GZipMiddleware, minimum_size=699)


@app.middleware("http")
async def headers(req: Request, next_call):
    r = await next_call(req)
    r.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; media-src 'none'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        }
    )
    return r


@app.exception_handler(StarHTTPError)
async def known(_, exc):
    msg = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {"code": "REQUEST", "message": "请求不可用。"}
    )
    return JSONResponse(msg, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def invalid(_, exc):
    return JSONResponse(
        {"code": "INPUT", "message": "请使用演示选项再试。"}, status_code=422
    )


@app.exception_handler(Exception)
async def internal(_, exc):
    return JSONResponse(
        {"code": "SERVICE", "message": "演示服务暂时不可用。"}, status_code=503
    )


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Start(Base):
    accepted: bool = Field(strict=True)
    consent_at: datetime
    consent_version: str = Field(max_length=24)
    source_channel: str = Field(max_length=16)


class Say(Base):
    text: str = Field(min_length=1, max_length=48)


class Edit(Base):
    field: str = Field(max_length=30)
    value: str = Field(max_length=32)


class Reserve(Base):
    station_id: str = Field(max_length=10)
    slot_start: str = Field(max_length=48)
    replace_id: str | None = Field(default=None, max_length=40)


class Cancel(Base):
    booking_id: str = Field(max_length=40)


class Drop(Base):
    confirm: bool = Field(strict=True)


class Empty(Base):
    pass


class Answer(Base):
    field: str
    label: str
    value: str


class Progress(Base):
    done: int
    total: int
    fields: list[Answer]


class Station(Base):
    id: str
    name: str
    lat: float
    lng: float
    open_quota: int
    distance_km: float
    arrival: str
    slots: list[str]


class Booking(Base):
    id: UUID
    candidate_id: UUID
    station_id: str
    slot_start: str
    status: str


class Candidate(Base):
    id: UUID
    name_token: str
    phone_token: str
    birth_ym: str | None
    area_text: str | None
    job_type: Literal["fulltime", "parttime", "undecided"] | None
    has_ebike: bool | None
    start_text: str | None
    experience_text: str | None
    health_cert: Literal["none", "holding", "processing", "unknown"] | None
    source_channel: str
    station_id: str | None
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


class Snapshot(Base):
    revision: int
    candidate: Candidate
    booking: Booking | None
    reply: str
    quick_replies: list[str]
    progress: Progress
    actions: list[str]
    history: list[dict]
    help_count: int
    stations: list[Station]


class Begun(Snapshot):
    session_id: UUID
    session_token: str


@app.get(R + "/health")
async def health():
    await app.state.pool.fetchval("select 1")
    await app.state.cache.ping()
    return {"status": "ok"}


@app.get(R + "/options")
async def options():
    return dict(
        version=NOTICE,
        channels=CHANNELS,
        choices={k: list(opts) for k, opts in CHOICES.items()},
        policy=list(POLICY),
    )


def save_events(data, events):
    # Synthetic event envelope kept in the same transaction as the sample state.
    # This demo does not claim a webhook acknowledgement.
    for row in events:
        sig = hmac.digest(app.state.sign, byt(row), "sha256")
        data["journal"].append(dict(event=row, delivered=False, mac=sig.hex()))
    data["journal"] = data["journal"][-64:]


@app.post(B, response_model=Begun, status_code=201)
async def begin(p: Start):
    if not p.accepted:
        fail(403, "NO_CONSENT", "请先阅读并同意说明。")
    data = new_data(p.source_channel, p.consent_version, p.consent_at)
    save_events(data, [event("candidate.created", data["candidate"])])
    sid = secrets.token_hex(16)
    token = secrets.token_urlsafe(32)
    until = datetime.fromisoformat(data["candidate"]["retention_until"])
    uid = UUID(sid)
    await app.state.pool.execute(
        "insert into sample values($1,$2,$3)", uid, until, byt(data).decode()
    )
    try:
        await app.state.cache.set("s:" + str(uid), digest(token), ex=TTL)
    except Exception:
        await app.state.pool.execute("delete from sample where sid=$1", uid)
        raise
    return dict(session_id=str(uid), session_token=token, **state(data))


async def auth(
    sid: UUID, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(SECURITY)]
):
    saved = await app.state.cache.get("s:" + str(sid))
    if (
        not saved
        or not cred
        or not hmac.compare_digest(saved, digest(cred.credentials))
    ):
        fail(401, "SESSION", "演示已结束，点返回重新开始。")
    return sid


Session = Annotated[UUID, Depends(auth)]


async def change_key(
    if_match: Annotated[int, Header(ge=0)], idempotency_key: Annotated[UUID, Header()]
):
    return if_match, str(idempotency_key)


Change = Annotated[tuple, Depends(change_key)]


async def find(c, sid, lock):
    q = "select payload from sample where sid=$1 and until_at>now()"
    value = await c.fetchval(q + (" for update" if lock else ""), sid)
    if not value:
        fail(401, "SESSION", "演示记录不存在或已过期。")
    return json.loads(value)


async def mutate(sid, key, op, request):
    version, tag = key
    payload = request.model_dump()
    h = hashlib.sha256(byt([version, op, payload])).hexdigest()
    async with app.state.pool.acquire() as c, c.transaction():
        data = await find(c, sid, True)
        if tag in data["seen"]:
            if h != data["seen"][tag]:
                fail(409, "REUSED", "该次请求与原操作不一致。")
            return state(data)
        if version != data["revision"]:
            fail(409, "STALE", "内容已变化，请核对新进度。")
        save_events(data, apply(data, op, payload))
        data["seen"][tag] = h
        if len(data["seen"]) > 256:
            fail(429, "LIMIT", "本次演示操作次数已达上限。")
        await c.execute(
            "update sample set payload=$2 where sid=$1", sid, byt(data).decode()
        )
        return state(data)


@app.get(B + "/{sid}", response_model=Snapshot)
async def resume(sid: Session):
    return state(await find(app.state.pool, sid, False))


@app.post(B + "/{sid}/messages", response_model=Snapshot)
async def message(sid: Session, p: Say, key: Change):
    return await mutate(sid, key, "message", p)


@app.patch(B + "/{sid}/profile", response_model=Snapshot)
async def update(sid: Session, p: Edit, key: Change):
    return await mutate(sid, key, "update", p)


@app.post(B + "/{sid}/handoff", response_model=Snapshot)
async def helpdesk(sid: Session, p: Empty, key: Change):
    return await mutate(sid, key, "assist", p)


@app.post(B + "/{sid}/bookings", response_model=Snapshot)
async def reserve(sid: Session, p: Reserve, key: Change):
    return await mutate(sid, key, "book", p)


@app.post(B + "/{sid}/cancel", response_model=Snapshot)
async def cancel(sid: Session, p: Cancel, key: Change):
    return await mutate(sid, key, "cancel", p)


@app.get(B + "/{sid}/copy")
async def copy(sid: Session):
    data = await find(app.state.pool, sid, False)
    c = data["candidate"]
    record = {
        k: v for k, v in c.items() if k not in ["name_token", "phone_token", "id"]
    }
    rec = data["booking"]
    booking = (
        None
        if not rec
        else {k: v for k, v in rec.items() if k not in ["id", "candidate_id"]}
    )
    return dict(
        notice="仅合成演示，无真实身份信息",
        profile=record,
        answers=data["answers"],
        booking=booking,
    )


@app.delete(B + "/{sid}")
async def withdraw(sid: Session, p: Drop):
    if not p.confirm:
        fail(422, "WITHDRAW", "请先确认删除。")
    await app.state.pool.execute("delete from sample where sid=$1", sid)
    await app.state.cache.delete("s:" + str(sid))
    return {"deleted": True}


app.mount("/", StaticFiles(directory="public", html=True), name="h5")
