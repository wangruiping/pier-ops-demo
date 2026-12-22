"""Local-only portfolio demo. No real candidate data or external services."""

import csv, hmac, io, json, os, secrets, time, uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone, timedelta
import asyncpg, jwt
from redis.asyncio import Redis
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteError
from .data import DAY, CHANNELS, CITIES, STATIONS, setup
from .metrics import load_metrics
from .config import SignIn, Draft, wire, diff

SESSION = secrets.token_bytes(48)
HOOK = secrets.token_bytes(32)
API = "/api/v1"
bearer = HTTPBearer(auto_error=False)


def reject(code, msg):
    raise HTTPException(status_code=code, detail=msg)


def signature(msg):
    return "sha256=" + hmac.digest(HOOK, msg.encode(), "sha256").hex()


async def mock_receive(conn, body, sig):
    if not hmac.compare_digest(signature(body), sig):
        reject(401, "签名无效")
    event = json.loads(body)
    await conn.execute(
        "INSERT INTO mock_target(event_id,version) VALUES($1,$2) ON CONFLICT DO NOTHING",
        uuid.UUID(event["id"]),
        event["version"],
    )


async def drain(conn):
    async with conn.transaction():
        pending = await conn.fetch(
            "SELECT * FROM notices WHERE sent_at IS NULL FOR UPDATE SKIP LOCKED"
        )
        for msg in pending:
            # Local stand-in for the other service. No outbound connection.
            sig = signature(msg["body"])
            await mock_receive(conn, msg["body"], sig)
            await conn.execute(
                "UPDATE notices SET sent_at=now(),signature=$1 WHERE event_id=$2",
                sig,
                msg["event_id"],
            )


@asynccontextmanager
async def lifespan(app):
    if os.getenv("DEMO_MODE") != "1":
        raise RuntimeError("This demo is for synthetic data only.")
    app.state.pool = await asyncpg.create_pool(
        host="db",
        database="pier",
        user="pier",
        password=os.environ["PGPASSWORD"],
        min_size=1,
        max_size=6,
    )
    app.state.cache = Redis(host="cache", decode_responses=True)
    async with app.state.pool.acquire() as db:
        await setup(db)
        await drain(db)
    yield
    await app.state.cache.aclose()
    await app.state.pool.close()


app = FastAPI(
    title="Pier · synthetic operations demo",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=API + "/docs",
    redoc_url=None,
    openapi_url=API + "/openapi.json",
)


@app.exception_handler(StarletteError)
async def failure(req, exc):
    return JSONResponse(
        {"code": exc.status_code, "message": str(exc.detail)},
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse(
        {"code": 422, "message": "请检查筛选值、配置结构及保护字段。"}, status_code=422
    )


@app.exception_handler(Exception)
async def problem(req, exc):
    return JSONResponse({"code": 500, "message": "演示服务暂不可用。"}, status_code=500)


@app.middleware("http")
async def headers(request, call_next):
    reply = await call_next(request)
    reply.headers["X-Content-Type-Options"] = "nosniff"
    reply.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith(API):
        reply.headers["Cache-Control"] = "no-store"
    return reply


async def db_conn():
    async with app.state.pool.acquire() as c:
        yield c


async def active(c):
    return await c.fetchrow("SELECT * FROM revisions WHERE state='published'")


def no_unknown(req, fields):
    if set(req.query_params) - set(fields) or len(
        req.query_params.multi_items()
    ) != len(req.query_params):
        reject(400, "查询仅支持单值日期、城市、站点或渠道维度。")


async def scope(
    request: Request,
    start_date: date = DAY,
    end_date: date = DAY + timedelta(days=27),
    city: str | None = None,
    station: str | None = None,
    channel: str | None = None,
):
    no_unknown(request, ["start_date", "end_date", "city", "station", "channel"])
    if (end_date - start_date).days not in range(93):
        reject(400, "日期范围无效，最长 93 天。")
    if city and city not in CITIES or channel and channel not in CHANNELS:
        reject(400, "无效的城市或渠道。")
    if station and not any(
        s["name"] == station and city in (None, s["city"]) for s in STATIONS
    ):
        reject(400, "站点与城市不匹配。")
    if "" in (city, station, channel):
        reject(400, "维度不能为空。")
    return start_date, end_date, city, station, channel


async def identity(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), c=Depends(db_conn)
):
    if not creds:
        reject(401, "请先选择演示角色。")
    try:
        data = jwt.decode(
            creds.credentials,
            SESSION,
            algorithms=["HS256"],
            issuer="pier",
            audience="demo",
            options={"require": ["sub", "exp", "iat"]},
        )
        actor = data["sub"]
    except jwt.PyJWTError:
        reject(401, "会话已过期。")
    role = json.loads((await active(c))["body"])["roles"].get(actor)
    if not role:
        reject(403, "此角色不可用。")
    return actor, role


def check(person, *roles):
    if person[1] not in roles:
        reject(403, "当前角色没有该操作权限。")


async def audit(c, person, action, version, details=None):
    await c.execute(
        "INSERT INTO change_log(who,action,version,detail) VALUES($1,$2,$3,$4)",
        person[0],
        action,
        version,
        json.dumps(details or {}, ensure_ascii=False),
    )


@app.get(API + "/health")
async def health(c=Depends(db_conn)):
    return {
        "status": "ok",
        "db": bool(await c.fetchval("SELECT 1")),
        "cache": await app.state.cache.ping(),
    }


@app.post(API + "/demo/session")
async def login(account: SignIn, c=Depends(db_conn)):
    """Synthetic identity provider for the four local roles. Not a production login."""
    actor = account.actor
    role = json.loads((await active(c))["body"])["roles"][actor]
    ts = int(time.time())
    return dict(
        access_token=jwt.encode(
            dict(iss="pier", aud="demo", sub=actor, exp=ts + 7200, iat=ts),
            SESSION,
            algorithm="HS256",
        ),
        token_type="bearer",
        role=role,
        actor=actor,
    )


@app.get(API + "/options")
async def options(user=Depends(identity)):
    return dict(
        channels=CHANNELS,
        cities=CITIES,
        stations=[{"city": s["city"], "station": s["name"]} for s in STATIONS],
        start_date=DAY,
        end_date=DAY + timedelta(days=27),
        role=user[1],
    )


async def report(c, filters):
    v = await active(c)
    key = "report:" + str(v["id"]) + ":" + json.dumps(filters, default=str)
    saved = await app.state.cache.get(key)
    if saved:
        return json.loads(saved)
    obj = await load_metrics(c, filters, json.loads(v["body"]))
    obj["version"] = v["id"]
    await app.state.cache.setex(key, 180, json.dumps(obj, ensure_ascii=False))
    return obj


@app.get(API + "/metrics")
async def dashboard(filters=Depends(scope), user=Depends(identity), c=Depends(db_conn)):
    """Only fixed aggregate shapes. Dates represent entry cohorts, including later outcomes."""
    return await report(c, filters)


@app.get(API + "/metrics/export")
async def export_report(
    filters=Depends(scope), user=Depends(identity), c=Depends(db_conn)
):
    check(user, "admin", "editor", "reviewer")
    obj = await report(c, filters)
    code = "DEMO-" + uuid.uuid4().hex[:10].upper()
    stamp = (
        code
        + " / "
        + user[0]
        + " / "
        + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["水印", "合成数据演示", stamp])
    w.writerow(["筛选"] + [str(x) if x is not None else "全部" for x in filters])
    w.writerow(
        [
            "进线",
            "AI 接待率 (%)",
            "完整率 (%)",
            "平均首响 (ms)",
            "P95 (ms)",
            "到面率 (%)",
            "转人工率 (%)",
            "入职",
        ]
    )
    w.writerow(
        [
            obj["kpi"][k]
            for k in [
                "entries",
                "ai_rate",
                "completion_rate",
                "mean_ms",
                "p95_ms",
                "attendance_rate",
                "handoff_rate",
                "hired",
            ]
        ]
    )
    for k in ["channels", "stations", "trend"]:
        if obj[k]:
            w.writerow([])
            w.writerow(list(obj[k][0]) + ["水印"])
            for row in obj[k]:
                w.writerow([*row.values(), code])
    w.writerow([])
    w.writerow(["抽检", "违规", "知识缺口", "水印"])
    w.writerow(
        [
            obj["qa"]["sampled"],
            obj["qa"]["violations"],
            json.dumps(obj["qa"]["gaps"], ensure_ascii=False),
            code,
        ]
    )
    w.writerow(["并发峰值", *obj["concurrency"]["peak"], code])
    await audit(
        c,
        user,
        "export",
        obj["version"],
        {"watermark": code, "filters": [str(f or "*") for f in filters]},
    )
    return Response(
        buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pier-" + code + ".csv"},
    )


def revinfo(row):
    return {
        k: row[k]
        for k in ["id", "base_id", "state", "author", "reviewer", "created_at"]
    }


@app.get(API + "/config")
async def config(user=Depends(identity), c=Depends(db_conn)):
    check(user, "editor", "reviewer", "admin")
    v = await active(c)
    history = await c.fetch("SELECT * FROM revisions ORDER BY id DESC LIMIT 60")
    return {
        "current": v["id"],
        "body": json.loads(v["body"]),
        "history": [revinfo(q) for q in history],
    }


@app.get(API + "/agent/config")
async def download_config(user=Depends(identity), c=Depends(db_conn)):
    check(user, "editor", "reviewer", "admin")
    v = await active(c)
    return wire(v["body"], v["id"])


@app.get(API + "/config/{version}/diff")
async def compare(version: int, user=Depends(identity), c=Depends(db_conn)):
    check(user, "editor", "reviewer", "admin")
    v = await c.fetchrow("SELECT * FROM revisions WHERE id=$1", version)
    if not v:
        reject(404, "版本不存在。")
    base = await c.fetchval("SELECT body FROM revisions WHERE id=$1", v["base_id"])
    return {
        **revinfo(v),
        "changes": diff(json.loads(base or "{}"), json.loads(v["body"])),
    }


async def insert(c, user, base, payload, kind):
    current = await active(c)
    if current["id"] != base:
        reject(409, "当前版本已变化，请刷新。")
    if payload == json.loads(current["body"]):
        reject(409, "没有可提交的差异。")
    orig = json.loads(current["body"])
    if payload["roles"] != orig["roles"] and user[1] != "admin":
        reject(403, "仅管理员可以提出角色变更。")
    for new in payload["policies"]:
        prior = next(v for v in orig["policies"] if v["city"] == new["city"])
        if new["body"] != prior["body"] and new["version"] == prior["version"]:
            reject(409, "政策内容有变化，请更新版本号。")
    k = await c.fetchval(
        "INSERT INTO revisions (author,state,base_id,body) VALUES ($1,'draft',$2,$3) RETURNING id",
        user[0],
        base,
        json.dumps(payload),
    )
    await audit(c, user, kind, k, {"based_on": base})
    return {"id": k, "state": "draft"}


@app.post(API + "/config/draft", status_code=201)
async def create(draft: Draft, user=Depends(identity), c=Depends(db_conn)):
    check(user, "admin", "editor")
    async with c.transaction():
        return await insert(c, user, draft.base_id, draft.body.model_dump(), "draft")


@app.post(API + "/config/{version}/rollback", status_code=201)
async def rollback(version: int, user=Depends(identity), c=Depends(db_conn)):
    """Create a reversal draft. Rollbacks must pass the same second-person review."""
    check(user, "admin", "editor")
    async with c.transaction():
        body = await c.fetchval(
            "SELECT body FROM revisions WHERE id=$1 AND state='superseded'", version
        )
        if not body:
            reject(404, "只能回退到曾经发布过的版本。")
        return await insert(
            c, user, (await active(c))["id"], json.loads(body), "rollback"
        )


@app.post(API + "/config/{version}/review")
async def approve(version: int, user=Depends(identity), c=Depends(db_conn)):
    check(user, "admin", "reviewer")
    async with c.transaction():
        row = await c.fetchrow(
            "SELECT * FROM revisions WHERE id=$1 FOR UPDATE", version
        )
        if not row:
            reject(404, "版本不存在。")
        if row["author"] == user[0]:
            reject(403, "提交人不能复核自己的版本。")
        if row["state"] != "draft" or row["base_id"] != (await active(c))["id"]:
            reject(409, "草稿已变化。")
        await c.execute(
            "UPDATE revisions SET reviewer=$1,state='approved' WHERE id=$2",
            user[0],
            version,
        )
        await audit(c, user, "review", version)
    return {"id": version, "state": "approved"}


@app.post(API + "/config/{version}/publish")
async def publish(version: int, user=Depends(identity), c=Depends(db_conn)):
    check(user, "admin", "editor")
    async with c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock(10238)")
        old = await active(c)
        row = await c.fetchrow(
            "SELECT * FROM revisions WHERE id=$1 FOR UPDATE", version
        )
        if not row:
            reject(404, "版本不存在。")
        if (
            row["state"] != "approved"
            or row["reviewer"] in (None, row["author"])
            or old["id"] != row["base_id"]
        ):
            reject(409, "需第二人复核，且基础版本仍有效。")
        if row["author"] != user[0] and user[1] != "admin":
            reject(403, "仅作者或管理员可发布。")
        await c.execute(
            "UPDATE revisions SET state='superseded' WHERE id=$1", old["id"]
        )
        await c.execute("UPDATE revisions SET state='published' WHERE id=$1", version)
        uid = uuid.uuid4()
        msg = json.dumps(
            {
                "id": str(uid),
                "type": "config.published",
                "version": version,
                "payload": wire(row["body"], version),
            },
            separators=(",", ":"),
        )
        await c.execute(
            "INSERT INTO notices(event_id,version,body,signature) VALUES($1,$2,$3,$4)",
            uid,
            version,
            msg,
            signature(msg),
        )
        await audit(c, user, "publish", version)
    await drain(c)
    return {
        "id": version,
        "state": "published",
        "mock_received": bool(
            await c.fetchval("SELECT 1 FROM mock_target WHERE event_id=$1", uid)
        ),
    }


@app.get(API + "/audit")
async def history(user=Depends(identity), c=Depends(db_conn)):
    check(user, "editor", "reviewer", "admin")
    rows = await c.fetch("SELECT * FROM change_log ORDER BY seq DESC LIMIT 100")
    return [{**r, "detail": json.loads(r["detail"])} for r in rows]


app.mount("/", StaticFiles(directory="public", html=True), name="public")
