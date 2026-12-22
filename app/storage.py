"""Synthetic QA samples and transactionally recorded event receipts."""

import asyncio
import hashlib
import hmac
import json
import statistics
from collections import Counter
from datetime import datetime, time, timedelta
from uuid import uuid4

from .adapters import encode
from .domain import CN

DDL = """
create table if not exists session (
 id uuid primary key, body jsonb not null, until_at timestamptz not null
);
create table if not exists qa (
 sid uuid references session(id) on delete cascade,
 turn int, at_time timestamptz default now(), nonce uuid,
 tag text not null, mode text not null, answer jsonb not null, calls jsonb not null,
 primary key(sid, turn), unique(sid,nonce)
);
create table if not exists sample_stats (
 at_time timestamptz default now(), turn int, tag text not null, mode text not null, calls jsonb not null
);
create table if not exists events (
 id uuid primary key, sid uuid references session(id) on delete cascade,
 kind text not null, payload jsonb not null, receipt timestamptz, attempts int default 0
);
create table if not exists audit (
 at_time timestamptz default now(), reason text not null
);
"""


async def capture(conn, turn, tag, mode, calls):
    # Only categorical counts and timings survive session expiry.
    metrics = [
        {
            k: v
            for k, v in c.items()
            if k in ("ms", "status", "input_tokens", "output_tokens")
        }
        for c in calls
    ]
    await conn.execute(
        "insert into sample_stats(turn,tag,mode,calls) values ($1,$2,$3,$4)",
        turn,
        tag,
        mode,
        json.dumps(metrics),
    )


async def append_event(conn, sid, kind):
    eid = uuid4()
    content = {"id": str(eid), "session_id": str(sid), "type": kind}
    await conn.execute(
        "insert into events(id,sid,kind,payload) values ($1,$2,$3,$4)",
        eid,
        sid,
        kind,
        encode(content).decode(),
    )


def sign(key, data):
    return hmac.new(key, data, hashlib.sha256).hexdigest()


async def mock_receiver(conn, key, data, signature):
    if not hmac.compare_digest(sign(key, data), signature):
        return False
    obj = json.loads(data)
    exists = await conn.fetchval(
        "update events set receipt=coalesce(receipt,now()) where id=$1 and payload=$2::jsonb returning id",
        obj["id"],
        data.decode(),
    )
    return bool(exists)


async def post(pool, key):
    """Local in-process consumer used instead of network delivery."""
    async with pool.acquire() as conn, conn.transaction():
        rows = await conn.fetch(
            "select id,payload from events where receipt is null order by attempts,id limit 200 for update skip locked"
        )
        for row in rows:
            data = encode(json.loads(row["payload"]))
            await conn.execute(
                "update events set attempts=attempts+1 where id=$1", row["id"]
            )
            await mock_receiver(conn, key, data, sign(key, data))
        return len(rows)


async def worker(pool, key):
    loop = asyncio.get_running_loop()
    cleanup_at = 0
    while True:
        count = await post(pool, key)
        if loop.time() >= cleanup_at:
            await pool.execute("delete from session where until_at<=now()")
            await pool.execute(
                "delete from audit where at_time < now()-interval '30 minutes'"
            )
            await pool.execute(
                "delete from sample_stats where at_time < now()-interval '7 days'"
            )
            cleanup_at = loop.time() + 10
        await asyncio.sleep(0.01 if count == 200 else 0.25)


async def report(pool, day):
    at = datetime.combine(day, time.min, tzinfo=CN)
    rows = await pool.fetch(
        """select turn,tag,mode,calls from sample_stats
        where at_time >=$1 and at_time<$2 order by at_time desc,turn desc""",
        at,
        at + timedelta(days=1),
    )
    calls = [c for row in rows for c in json.loads(row["calls"])]
    subset = [
        {"turn": row["turn"], "tag": row["tag"], "mode": row["mode"]}
        for row in rows[:10]
    ]
    return {
        "day": day,
        "turns": len(rows),
        "dialogues": sum(r["turn"] == 1 for r in rows),
        "markers": sum(r["tag"] == "private" for r in rows),
        "by_tag": dict(Counter(r["tag"] for r in rows)),
        "calls": len(calls),
        "tokens_reported": sum(
            (r["input_tokens"] or 0) + (r["output_tokens"] or 0) for r in calls
        ),
        "timed_out": sum(r["status"] == "timeout" for r in calls),
        "median_ms": round(statistics.median(r["ms"] for r in calls), 3)
        if calls
        else None,
        "sample": subset,
    }
