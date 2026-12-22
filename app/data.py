"""Deterministic synthetic events. No names, contact details or real identifiers."""

from datetime import date, timedelta
from random import Random
import json
from pathlib import Path
from uuid import uuid5, NAMESPACE_DNS

DAY = date(2026, 10, 1)
CHANNELS = ["站点直招", "社群推荐", "招聘平台", "线下活动"]
BASES = [
    ("云港", "北堤站", 195),
    ("云港", "海桥站", 260),
    ("松屿", "白沙站", 170),
    ("松屿", "林湾站", 120),
    ("枫城", "新浦站", 175),
    ("枫城", "西林站", 145),
]
STATIONS = [
    {
        "id": str(uuid5(NAMESPACE_DNS, "pier.example/" + str(i))),
        "city": c,
        "name": s,
        "open_quota": q,
        "lat": round(30.5 + i * 0.15, 3),
        "lng": round(118.3 + i * 0.3, 3),
    }
    for i, (c, s, q) in enumerate(BASES)
]
FIELDS = [
    "birth_ym",
    "area_text",
    "job_type",
    "has_ebike",
    "start_text",
    "experience_text",
    "health_cert",
]
NODES = ["consent", "age_check", "end_minor", "collect", "answer", "book", "handoff"]
CITIES = list(dict.fromkeys(x[0] for x in BASES))
ACTORS = {"maker": "editor", "checker": "reviewer", "lead": "admin", "reader": "viewer"}
DEFAULT = dict(
    fields=[
        dict(
            key=key,
            required=i != 5,
            level=level,
            model_visible=level == "L1",
            retention_days=30,
        )
        for i, (key, level) in enumerate(
            zip(FIELDS, ["L3", "L2", "L1", "L1", "L2", "L2", "L3"])
        )
    ],
    nodes=[dict(key=n, enabled=True) for n in NODES],
    policies=[
        dict(city=c, version="D1", body="示例政策，仅用于验证发布流程。")
        for c in CITIES
    ],
    stations=STATIONS,
    roles=ACTORS,
    capacity=24,
)


def events(days=28, seed=713):
    rng = Random(seed)
    key = 0
    for d in range(days):
        day = DAY + timedelta(days=d)
        count = int(
            (242 + 2.7 * d + rng.randrange(-45, 58))
            * (0.65 if day.weekday() > 4 else 1)
        )
        for _ in range(count):
            key += 1
            j = rng.choices(range(6), [19, 18, 17, 16, 15, 15])[0]
            city, station, _ = BASES[j]
            src = rng.choices(range(4), [34, 25, 29, 12])[0]
            channel = CHANNELS[src]
            hour = rng.choices(
                [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
                [4, 6, 8, 4, 4, 7, 11, 8, 9, 13, 18, 8],
            )[0]
            t = (hour * 3600 + rng.randrange(3600)) * 1000
            duration = rng.randrange(47_000, 490_000)

            def ev(typ, offset=0, val=None, gap=None):
                return day, key, city, station, channel, typ, t + offset, val, gap

            yield ev("candidate.created")
            yield ev("session.closed", duration)
            ai = rng.random() < (0.95 - 0.022 * src)
            if ai:
                delay = int(rng.lognormvariate(6.9 + src * 0.10, 0.55))
                yield ev("agent.first_reply", delay, delay)
                if rng.random() < 0.26:
                    gap = rng.choices(
                        [
                            "",
                            "站点补贴",
                            "面试材料",
                            "电动车租用",
                            "排班时间",
                            "服务范围",
                        ],
                        [65, 13, 8, 6, 5, 3],
                    )[0]
                    yield ev(
                        "qa.review",
                        duration + 2000,
                        int(rng.random() < 0.053),
                        gap or None,
                    )
            if not ai or rng.random() < 0.153:
                yield ev("handoff.requested", 20_000)
            if rng.random() > 0.79 - 0.05 * src - 0.016 * j:
                continue
            yield ev("candidate.completed", 31_000)
            if rng.random() > 0.71 - 0.025 * src:
                continue
            yield ev("booking.created", 39_000)
            if rng.random() < 0.087:
                yield ev("booking.cancelled", 450_000)
                continue
            if rng.random() > 0.75 - 0.025 * src:
                continue
            yield ev("booking.done", 86_400_000)
            if rng.random() < 0.57 - 0.035 * j:
                yield ev("candidate.hired", 172_800_000)


async def setup(conn):
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(10237)")
        await conn.execute(Path("sql/init.sql").read_text())
        if not await conn.fetchval("SELECT EXISTS(SELECT 1 FROM flow_event)"):
            await conn.copy_records_to_table(
                "flow_event",
                records=events(),
                columns=[
                    "cohort",
                    "ref",
                    "city",
                    "station",
                    "channel",
                    "kind",
                    "at_ms",
                    "amount",
                    "gap",
                ],
            )
        if not await conn.fetchval("SELECT EXISTS(SELECT 1 FROM revisions)"):
            await conn.execute(
                "INSERT INTO revisions (base_id,author,reviewer,state,body) VALUES (0,'maker','checker','published',$1)",
                json.dumps(DEFAULT),
            )
