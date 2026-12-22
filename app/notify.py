"""Loopback-only signed HTTP outbox with acknowledgements from the receiver."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import secrets
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID

from .domain import fail

SECRET = secrets.token_bytes(32)
PATH = "/api/v1/demo/receive"
LOCAL = "http://127.0.0.1:8000" + PATH


def sign(data):
    return "sha256=" + hmac.digest(SECRET, data, "sha256").hex()


def transmit(data, simulate_fail):
    headers = {
        "Content-Type": "application/json",
        "X-Pier-Signature": sign(data),
        "X-Demo-Fail": "yes" if simulate_fail else "no",
    }
    try:
        with build_opener(ProxyHandler({})).open(
            Request(LOCAL, data, headers), timeout=3
        ) as r:
            return r.status
    except HTTPError as err:
        return err.code
    except (URLError, TimeoutError, OSError):
        return 503


async def receive(req):
    data = await req.body()
    if not hmac.compare_digest(sign(data), req.headers.get("X-Pier-Signature", "")):
        fail(401, "签名无效")
    if req.headers.get("X-Demo-Fail") == "yes":
        fail(503, "模拟接收端暂不可用")
    item = json.loads(data)
    async with req.app.state.hooks.acquire() as db:
        taken = await db.fetchval(
            "INSERT INTO inbox(id,space,kind) VALUES ($1,$2,$3) ON CONFLICT(id) DO NOTHING RETURNING id",
            UUID(item["id"]),
            item["space"],
            item["event"],
        )
    return {"acknowledged": True, "duplicate": taken is None}


async def drain(app, space=None, fail_once=False, force=False, limit=12):
    # Separate receiver pool prevents client requests from exhausting delivery capacity.
    count = 0
    async with app.state.pool.acquire() as db:
        for _ in range(limit):
            async with db.transaction():
                r = await db.fetchrow(
                    """SELECT * FROM outbox WHERE sent_at IS NULL
                   AND (($1::text IS NULL AND space='demo') OR space=$1)
                   AND (next_attempt<=now() OR $2)
                   ORDER BY seq LIMIT 1 FOR UPDATE SKIP LOCKED""",
                    space,
                    force,
                )
                if not r:
                    break
                status = await asyncio.to_thread(
                    transmit, r["message"].encode(), fail_once and count == 0
                )
                await db.execute(
                    """UPDATE outbox SET attempts=attempts+1,last_status=$2::int,
                    sent_at=CASE WHEN $2=200 THEN now() ELSE NULL END,
                    next_attempt=now()+least(60,power(2,least(6,attempts))) * interval '1 second' WHERE id=$1""",
                    r["id"],
                    status,
                )
                count += 1
                if status != 200:
                    break
    return count


async def pump(app):
    while True:
        try:
            count = await drain(app)
        except Exception as problem:
            logging.warning("Delivery delayed (%s)", type(problem).__name__)
            count = 0
        await asyncio.sleep(0.2 if count else 1.5)
