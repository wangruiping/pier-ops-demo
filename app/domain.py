"""Synthetic fixtures, staff actions, and concurrency invariants."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException

TZ = timezone(timedelta(hours=8))
OPENING = datetime(2027, 1, 4, 9, tzinfo=TZ)
STATIONS = [
    ("north", "北堤站", "北堤街道", 31.23, 121.46, 5),
    ("lake", "澄湖站", "澄湖街道", 31.25, 121.415, 14),
    ("west", "西岸运营站", "西岸街道", 31.195, 121.37, 9),
]
NAMES = [s[0] for s in STATIONS]
STAFF = ["工号 A01", "工号 A02", "工号 A03"]
CHANNELS = ["站点海报", "社群推荐", "线上登记"]
ROLES = ["fulltime", "parttime", "undecided"]
CERTS = ["none", "processing", "holding", "unknown"]
FLOW = {
    "new": {"collecting", "handoff"},
    "collecting": {"complete", "handoff"},
    "complete": {"booked", "handoff"},
    "booked": {"complete", "interviewed", "handoff"},
    "interviewed": {"hired", "rejected", "handoff"},
    "handoff": {"collecting", "complete", "rejected"},
    "hired": set(),
    "rejected": set(),
}


def fail(code, message):
    raise HTTPException(status_code=code, detail=message)


def ensure_transition(old, new, reason=""):
    if new not in FLOW.get(old, set()):
        fail(409, "无法执行该状态变更")
    if new == "rejected" and len(reason.strip()) < 2:
        fail(422, "请先填写人工判断的理由")


def distance(y1, x1, y2, x2):
    d1, d2 = math.radians(y2 - y1), math.radians(x2 - x1)
    a = (
        math.sin(d1 / 2) ** 2
        + math.cos(math.radians(y1))
        * math.cos(math.radians(y2))
        * math.sin(d2 / 2) ** 2
    )
    return round(12742 * math.asin(math.sqrt(min(1, a))), 2)


async def init_stations(db, space):
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(hashtext($1))", space)
        if await db.fetchval("SELECT count(*) FROM stations WHERE space=$1", space):
            return
        for sid, name, area, lat, lng, n in STATIONS:
            await db.execute(
                "INSERT INTO stations VALUES ($1,$2,$3,$4,$5,$6,$7,$7)",
                space,
                sid,
                name,
                area,
                lat,
                lng,
                n,
            )
            await db.executemany(
                "INSERT INTO slots(space,station_id,slot_start,capacity) VALUES($1,$2,$3,5)",
                [
                    (space, sid, OPENING + timedelta(days=k, hours=h))
                    for k in range(7)
                    for h in [0, 2, 5, 7]
                ],
            )


def fake(space, n, assignment, site, rank):
    j = (n - 1) % 3
    sid = NAMES[j] if assignment != "station" else site
    assignee = STAFF[(rank % 3 if assignment == "round_robin" else NAMES.index(sid))]
    return [
        space,
        uuid5(NAMESPACE_URL, "sample.invalid/" + space + "/" + str(n)),
        n,
        f"nm_sim_{n:04}",
        f"tel_sim_{n:04}",
        f"{1988 + n % 13}-{1 + n % 12:02}",
        STATIONS[j][2],
        ROLES[n % 3],
        [True, False, None][n % 3],
        ["本周", "下周", "待确认"][n % 3],
        ["无配送经历", "一年以内", "一年以上"][n % 3],
        CERTS[n % 4],
        CHANNELS[(n // 3) % 3],
        sid,
        assignee,
        "complete",
        "synthetic-demo-v1",
    ]


async def log(db, who, op, subject, context):
    await db.execute(
        "INSERT INTO history(space,subject,actor,category,details) VALUES($1,$2,$3,$4,$5)",
        who["space"],
        str(subject),
        who["actor"],
        op,
        json.dumps(context, ensure_ascii=False, default=str),
    )


async def event(db, space, kind, ref, **attrs):
    ident = uuid4()
    body = json.dumps(
        dict(id=str(ident), space=space, event=kind, ref=str(ref), data=attrs),
        separators=(",", ":"),
        sort_keys=True,
    )
    await db.execute(
        "INSERT INTO outbox(id,space,message) VALUES ($1,$2,$3)", ident, space, body
    )
    return ident


async def import_many(db, who, serials, assignment="round_robin", site="north"):
    space = who["space"]
    new = 0
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(hashtext($1))", space)
        rank = await db.fetchval(
            "SELECT count(*) FROM candidates WHERE space=$1", space
        )
        for n in serials:
            if not isinstance(n, int) or not (1 <= n <= 9999):
                fail(422, "仅接受演示编号 1 至 9999")
            args = fake(space, n, assignment, site, rank)
            ident = await db.fetchval(
                """INSERT INTO candidates(space,id,serial,name_token,phone_token,birth_ym,area_text,job_type,has_ebike,start_text,experience_text,health_cert,source_channel,station_id,assignee,status,consent_version)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17)
                ON CONFLICT (space,phone_token) DO NOTHING RETURNING id""",
                *args,
            )
            if ident:
                rank += 1
                new += 1
                await event(db, space, "candidate.created", ident, status="complete")
        summary = {
            "rows": len(serials),
            "added": new,
            "duplicate": len(serials) - new,
            "assignment": assignment,
        }
        await log(db, who, "import", "batch", summary)
        return summary


async def person(db, space, cid, lock=False):
    rec = await db.fetchrow(
        "SELECT * FROM candidates WHERE space=$1 AND id=$2"
        + (" FOR UPDATE" if lock else ""),
        space,
        cid,
    )
    if not rec:
        fail(404, "没有该演示记录")
    return rec


def present(r):
    d = dict(r)
    d.pop("space", None)
    d["name"] = "样例 " + str(d["serial"]).zfill(3)
    d["phone_mask"] = "000****" + str(d["serial"]).zfill(4)
    d["intent"] = {"本周": "本周到岗", "下周": "下周到岗", "待确认": "时间待定"}[
        d["start_text"]
    ]
    d["review_note"] = (
        "到岗时间待人工确认"
        if d["start_text"] == "待确认"
        else "报名资料已填写，面试由专员确认"
    )
    d["summary"] = " / ".join(
        [
            d["area_text"],
            d["start_text"] + "到岗"
            if d["start_text"] != "待确认"
            else "到岗时间待确认",
            d["experience_text"],
        ]
    )
    return d


async def status_to(db, who, row, new, reason="", site=None):
    space = who["space"]
    old = row["status"]
    cid = row["id"]
    ensure_transition(old, new, reason)
    await db.execute(
        "UPDATE candidates SET status=$3,station_id=coalesce($4,station_id),updated_at=now() WHERE space=$1 AND id=$2",
        space,
        cid,
        new,
        site,
    )
    kind = {"complete": "candidate.completed", "handoff": "handoff.requested"}.get(
        new, "candidate.updated"
    )
    await event(db, space, kind, cid, previous=old, status=new)
    await log(db, who, "transition", cid, {"from": old, "to": new, "reason": reason})


async def current_booking(db, space, cid):
    return await db.fetchrow(
        "SELECT * FROM interviews WHERE space=$1 AND candidate_id=$2 AND status='booked' FOR UPDATE",
        space,
        cid,
    )


async def release(db, space, old):
    await db.execute(
        "UPDATE interviews SET status='cancelled' WHERE space=$1 AND id=$2",
        space,
        old["id"],
    )
    await db.execute(
        "UPDATE stations SET open_quota=open_quota+1 WHERE space=$1 AND id=$2",
        space,
        old["station_id"],
    )
    await db.execute(
        "UPDATE slots SET reserved=reserved-1 WHERE space=$1 AND station_id=$2 AND slot_start=$3",
        space,
        old["station_id"],
        old["slot_start"],
    )
    await event(
        db, space, "booking.cancelled", old["id"], candidate_id=str(old["candidate_id"])
    )


async def reserve(db, who, cid, station, at, move=None):
    if at.tzinfo is None:
        fail(422, "预约时间必须指定时区")
    space = who["space"]
    async with db.transaction():
        rec = await person(db, space, cid, True)
        old = await current_booking(db, space, cid)
        if old and move is None:
            fail(409, "请通过改约调整已有预约")
        if move is not None and (not old or old["id"] != move):
            fail(409, "原预约不存在或已更改")
        if not old:
            ensure_transition(rec["status"], "booked")
        if old and station == old["station_id"] and at == old["slot_start"]:
            fail(409, "请选择新站点或新时段")
        # Lock candidate first. Acquire both station locks in a stable order on moves.
        stations = sorted({station, *([old["station_id"]] if old else [])})
        await db.fetch(
            "SELECT id FROM stations WHERE space=$1 AND id=ANY($2) ORDER BY id FOR UPDATE",
            space,
            stations,
        )
        if old:
            await release(db, space, old)
        sid = await db.fetchval(
            "UPDATE stations SET open_quota=open_quota-1 WHERE space=$1 AND id=$2 AND open_quota>0 RETURNING id",
            space,
            station,
        )
        if not sid:
            fail(409, "本站暂无名额")
        slot = await db.fetchval(
            "UPDATE slots SET reserved=reserved+1 WHERE space=$1 AND station_id=$2 AND slot_start=$3 AND reserved<capacity RETURNING slot_start",
            space,
            station,
            at,
        )
        if not slot:
            fail(409, "时段不可用，原预约未更改")
        bid = uuid4()
        await db.execute(
            "INSERT INTO interviews VALUES($1,$2,$3,$4,$5,'booked')",
            space,
            bid,
            cid,
            station,
            at,
        )
        if old:
            await db.execute(
                "UPDATE candidates SET station_id=$3,updated_at=now() WHERE space=$1 AND id=$2",
                space,
                cid,
                station,
            )
            await event(db, space, "candidate.updated", cid, station_id=station)
            await log(db, who, "move", cid, {"old": old["id"], "current": bid})
        else:
            await status_to(db, who, rec, "booked", site=station)
        await event(
            db,
            space,
            "booking.created",
            bid,
            candidate_id=str(cid),
            station_id=station,
            slot_start=at.isoformat(),
        )
        return dict(
            id=bid, candidate_id=cid, station_id=station, slot_start=at, status="booked"
        )


async def transition(db, who, cid, new, reason="", booking_id=None):
    space = who["space"]
    async with db.transaction():
        row = await person(db, space, cid, True)
        if new == "booked":
            fail(409, "请从预约入口选择站点和时段")
        ensure_transition(row["status"], new, reason)
        if row["status"] == "booked":
            old = await current_booking(db, space, cid)
            if not old or old["id"] != booking_id:
                fail(409, "预约已更新，请重新加载后确认")
            if new == "interviewed":
                await db.execute(
                    "UPDATE interviews SET status='done' WHERE space=$1 AND id=$2",
                    space,
                    old["id"],
                )
            else:
                await release(db, space, old)
        await status_to(db, who, row, new, reason)
    return {"id": cid, "status": new}
