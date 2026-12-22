"""Only synthetic demo records and a local webhook. No real applicants or outbound requests."""

from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import json
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import asyncpg
import jwt
from fastapi import Body, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from starlette.exceptions import HTTPException as StarletteError

from .domain import (
    OPENING,
    STATIONS,
    TZ,
    distance,
    event,
    fail,
    import_many,
    init_stations,
    log,
    person,
    present,
    reserve,
    transition,
)
from .models import (
    Assign,
    Candidate,
    Cap,
    Change,
    Changed,
    Counters,
    ErrorBody,
    Fields,
    ImportResult,
    Login,
    Profile,
    Quota,
    Redacted,
    Reservation,
    Reveal,
    Saved,
    Session,
    Site,
    Slot,
    Station,
    Upload,
)
from .notify import PATH, drain, pump, receive, transmit
from .sheet import MIME, read_sheet

API = "/api/v1"
JWT_KEY = secrets.token_bytes(48)
guard = HTTPBearer(auto_error=False)


@contextlib.asynccontextmanager
async def lifespan(app):
    if os.environ.get("DEMO_MODE") != "1":
        raise RuntimeError("Synthetic demo only")
    args = dict(
        host="db",
        database="pier",
        user="pier",
        password=os.environ["PGPASSWORD"],
        min_size=2,
    )
    pool = app.state.pool = await asyncpg.create_pool(max_size=14, **args)
    hooks = app.state.hooks = await asyncpg.create_pool(max_size=3, **args)
    cache = app.state.cache = Redis(host="cache", decode_responses=True)
    async with pool.acquire() as db:
        await db.execute(Path("sql/init.sql").read_text())
        await init_stations(db, "demo")
        async with db.transaction():
            if not await db.fetchval(
                "SELECT count(*) FROM candidates WHERE space='demo'"
            ):
                seed = {"space": "demo", "actor": "system"}
                await import_many(db, seed, list(range(1, 91)) + list(range(1, 11)))
                for i in range(1, 9):
                    row = await db.fetchrow(
                        "SELECT * FROM candidates WHERE space='demo' AND serial=$1", i
                    )
                    if i < 7:
                        await reserve(
                            db,
                            seed,
                            row["id"],
                            STATIONS[i % 3][0],
                            OPENING + timedelta(hours=[0, 2, 5, 7][i % 4], days=i // 3),
                        )
                    else:
                        await transition(
                            db, seed, row["id"], "handoff", "人工核对到岗安排"
                        )
    job = asyncio.create_task(pump(app))
    try:
        yield
    finally:
        job.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await job
        await cache.aclose()
        await pool.close()
        await hooks.close()


app = FastAPI(
    title="Pier | Interview desk • synthetic prototype",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=API + "/docs",
    redoc_url=None,
    openapi_url=API + "/openapi.json",
    responses={i: {"model": ErrorBody} for i in [400, 401, 403, 404, 409, 422, 503]},
)


@app.exception_handler(StarletteError)
async def known(req, ex):
    return JSONResponse(
        {"code": ex.status_code, "message": str(ex.detail)}, status_code=ex.status_code
    )


@app.exception_handler(RequestValidationError)
async def malformed(req, ex):
    return JSONResponse(
        {"code": 422, "message": "检查输入格式，请勿传入真实个人信息"}, status_code=422
    )


@app.exception_handler(Exception)
async def generic(req, ex):
    return JSONResponse({"code": 500, "message": "模拟服务暂不可用"}, status_code=500)


@app.middleware("http")
async def headers(req, call_next):
    res = await call_next(req)
    res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["X-Content-Type-Options"] = "nosniff"
    if req.url.path.startswith(API):
        res.headers["Cache-Control"] = "no-store"
    return res


async def connection():
    async with app.state.pool.acquire() as db:
        yield db


async def identity(access: HTTPAuthorizationCredentials | None = Depends(guard)):
    if not access:
        fail(401, "请先选择演示身份")
    try:
        who = jwt.decode(
            access.credentials,
            JWT_KEY,
            algorithms=["HS256"],
            audience="pier-staff",
            options={"require": ["space", "actor", "exp", "jti"]},
        )
    except jwt.InvalidTokenError:
        fail(401, "会话无效")
    if not await app.state.cache.exists("session:" + who["jti"]):
        fail(401, "请重新登录")
    return who


def writer(who):
    if who["actor"] == "viewer":
        fail(403, "当前为只读模式")


async def staff(who=Depends(identity)):
    writer(who)
    return who


@app.get(API + "/health")
async def health():
    return {"ok": True, "mode": "generated-demo"}


@app.post(API + "/demo/session", response_model=Session)
async def session(data: Login, db=Depends(connection)):
    await init_stations(db, data.space)
    nonce = secrets.token_hex(18)
    now = datetime.now(TZ)
    token = jwt.encode(
        {
            "jti": nonce,
            "actor": data.actor,
            "space": data.space,
            "exp": now + timedelta(hours=2),
            "aud": "pier-staff",
        },
        JWT_KEY,
        algorithm="HS256",
    )
    await app.state.cache.setex("session:" + nonce, 7200, "1")
    actor = {
        "operator": "示例专员 · A01",
        "manager": "示例主管 · M01",
        "viewer": "只读演示 · R01",
    }[data.actor]
    return {"access_token": token, "watermark": actor + " · " + now.date().isoformat()}


@app.post(API + "/leads/import", response_model=ImportResult)
async def push(data: Upload, who=Depends(staff), db=Depends(connection)):
    return await import_many(db, who, data.serials, data.assignment, data.station_id)


@app.post(API + "/leads/csv", response_model=ImportResult)
async def upload(
    assignment: Assign = "round_robin",
    station_id: Site = "north",
    rows: bytes = Body(media_type="text/csv"),
    who=Depends(staff),
    db=Depends(connection),
):
    if len(rows) > 10000:
        fail(422, "演示 CSV 过大")
    try:
        data = list(csv.reader(io.StringIO(rows.decode("utf-8-sig")), strict=True))
        if not data or data[0] != ["demo_serial"] or not 2 <= len(data) <= 501:
            raise ValueError()
        if any(len(v) != 1 or not v[0].isdigit() or len(v[0]) > 4 for v in data[1:]):
            raise ValueError()
        return await import_many(
            db, who, [int(v[0]) for v in data[1:]], assignment, station_id
        )
    except (csv.Error, ValueError, UnicodeError):
        fail(422, "仅接受 demo_serial 一列合成编号")


@app.post(API + "/leads/xlsx", response_model=ImportResult)
async def excel(
    assignment: Assign = "round_robin",
    station_id: Site = "north",
    rows: bytes = Body(media_type=MIME),
    who=Depends(staff),
    db=Depends(connection),
):
    return await import_many(db, who, read_sheet(rows), assignment, station_id)


@app.get(API + "/candidates", response_model=list[Candidate])
async def candidates(who=Depends(identity), db=Depends(connection)):
    items = await db.fetch(
        "SELECT * FROM candidates WHERE space=$1 ORDER BY serial", who["space"]
    )
    return [present(r) for r in items]


@app.get(API + "/candidates/{cid}", response_model=Profile)
async def detail(cid: UUID, who=Depends(identity), db=Depends(connection)):
    d = present(await person(db, who["space"], cid))
    d["history"] = [
        {
            "category": r["category"],
            "actor": r["actor"],
            "stamp": r["stamp"],
            "details": json.loads(r["details"]),
        }
        for r in await db.fetch(
            "SELECT * FROM history WHERE space=$1 AND subject=$2 ORDER BY position DESC LIMIT 15",
            who["space"],
            str(cid),
        )
    ]
    return d


@app.put(API + "/candidates/{cid}", response_model=Saved)
async def edit(cid: UUID, change: Fields, who=Depends(staff), db=Depends(connection)):
    async with db.transaction():
        space = who["space"]
        prev = await person(db, space, cid, True)
        fields = change.model_dump()
        diff = {
            key: [prev[key], val] for key, val in fields.items() if prev[key] != val
        }
        if not diff:
            fail(422, "还没有修改")
        if prev["status"] in ("hired", "rejected"):
            fail(409, "记录已归档")
        await db.execute(
            """UPDATE candidates SET start_text=$3,job_type=$4,has_ebike=$5,health_cert=$6,area_text=$7,experience_text=$8,birth_ym=$9,updated_at=now() WHERE space=$1 AND id=$2""",
            space,
            cid,
            change.start_text,
            change.job_type,
            change.has_ebike,
            change.health_cert,
            change.area_text,
            change.experience_text,
            change.birth_ym,
        )
        await log(db, who, "edit", cid, diff)
        await event(db, space, "candidate.updated", cid, changed=sorted(diff))
    return {"saved": True}


@app.post(API + "/candidates/{cid}/transition", response_model=Changed)
async def change_state(
    cid: UUID, action: Change, who=Depends(staff), db=Depends(connection)
):
    if action.status in ["hired", "rejected"] and who["actor"] != "manager":
        fail(403, "请由主管人工确认")
    return await transition(
        db, who, cid, action.status, action.reason.strip(), action.booking_id
    )


@app.post(API + "/vault/detokenize", response_model=Reveal)
async def show_number(data: Redacted, who=Depends(staff), db=Depends(connection)):
    if len(data.reason.strip()) < 2 or any(ch.isdigit() for ch in data.reason):
        fail(422, "请填写演示用途，勿填写真实信息")
    rec = await db.fetchrow(
        "SELECT * FROM candidates WHERE space=$1 AND phone_token=$2",
        who["space"],
        data.token,
    )
    if not rec:
        fail(404, "未找到演示号码")
    await log(db, who, "vault", rec["id"], {"purpose": data.reason.strip()})
    return {"value": f"000-0000-{rec['serial']:04d}", "display_once": True}


@app.get(API + "/stations", response_model=list[Station])
async def sites(origin: Site = "north", who=Depends(identity), db=Depends(connection)):
    source = next(s for s in STATIONS if s[0] == origin)
    space = who["space"]
    rows = await db.fetch("SELECT * FROM stations WHERE space=$1", space)
    result = []
    for st in rows:
        avail = await db.fetch(
            "SELECT slot_start,capacity-reserved AS places FROM slots WHERE space=$1 AND station_id=$2 AND capacity>reserved ORDER BY slot_start",
            space,
            st["id"],
        )
        result.append(
            dict(
                id=st["id"],
                name=st["name"],
                lat=st["lat"],
                lng=st["lng"],
                capacity=st["capacity"],
                open_quota=st["open_quota"],
                distance_km=distance(source[3], source[4], st["lat"], st["lng"]),
                slots=[dict(a) for a in avail],
            )
        )
    return sorted(
        result, key=lambda v: (v["open_quota"] == 0, v["distance_km"], -v["open_quota"])
    )


@app.put(API + "/stations/{sid}", response_model=Quota)
async def quota(sid: Site, update: Cap, who=Depends(staff), db=Depends(connection)):
    if who["actor"] != "manager":
        fail(403, "仅限主管调整")
    async with db.transaction():
        space = who["space"]
        old = await db.fetchrow(
            "SELECT * FROM stations WHERE space=$1 AND id=$2 FOR UPDATE", space, sid
        )
        used = old["capacity"] - old["open_quota"]
        if update.capacity < used:
            fail(409, "容量小于已占用名额")
        await db.execute(
            "UPDATE stations SET capacity=$3,open_quota=$4 WHERE space=$1 AND id=$2",
            space,
            sid,
            update.capacity,
            update.capacity - used,
        )
        await log(
            db, who, "quota", sid, {"old": old["capacity"], "new": update.capacity}
        )
        return {"open_quota": update.capacity - used}


@app.post(API + "/bookings", response_model=Reservation)
async def book(slot: Slot, who=Depends(staff), db=Depends(connection)):
    return await reserve(
        db,
        who,
        slot.candidate_id,
        slot.station_id,
        slot.slot_start,
        slot.previous_booking,
    )


@app.get(API + "/bookings", response_model=list[Reservation])
async def schedule(who=Depends(identity), db=Depends(connection)):
    rows = await db.fetch(
        "SELECT id,candidate_id,station_id,slot_start,status FROM interviews WHERE space=$1 ORDER BY slot_start,id",
        who["space"],
    )
    return [dict(r) for r in rows]


@app.post(API + "/bookings/{bid}/cancel", response_model=Changed)
async def cancel(bid: UUID, who=Depends(staff), db=Depends(connection)):
    cid = await db.fetchval(
        "SELECT candidate_id FROM interviews WHERE space=$1 AND id=$2",
        who["space"],
        bid,
    )
    if not cid:
        fail(404, "无此预约")
    return await transition(db, who, cid, "complete", "取消面试", bid)


@app.post(PATH, include_in_schema=False)
async def hook(req: Request):
    return await receive(req)


@app.get(API + "/events", response_model=Counters)
async def status(who=Depends(identity), db=Depends(connection)):
    a = await db.fetchrow(
        """SELECT count(*) AS total,count(sent_at) AS sent,coalesce(sum(attempts),0) AS attempts,(SELECT count(*) FROM inbox WHERE space=$1) AS received FROM outbox WHERE space=$1""",
        who["space"],
    )
    return dict(a)


@app.post(API + "/demo/test-delivery")
async def demo_delivery(
    fail_once: bool = False,
    replay: bool = False,
    force: bool = False,
    who=Depends(staff),
):
    space = who["space"]
    if not space.startswith("test_"):
        fail(403, "仅独立合成测试分区")
    if replay:
        payload = await app.state.pool.fetchval(
            "SELECT message FROM outbox WHERE space=$1 AND sent_at IS NOT NULL ORDER BY seq LIMIT 1",
            space,
        )
        if not payload:
            fail(409, "须先投递")
        return {"status": await asyncio.to_thread(transmit, payload.encode(), False)}
    return {
        "processed": await drain(
            app, space, fail_once=fail_once, force=force, limit=500
        )
    }


app.mount("/", StaticFiles(directory="public", html=True), name="demo")
