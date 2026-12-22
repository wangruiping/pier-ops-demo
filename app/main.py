import asyncio
import hashlib
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

import asyncpg
import jwt
from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from starlette.exceptions import HTTPException

from . import adapters, dialogue, domain, policy, storage
from . import contracts as c

R = "/api/v1"
S = R + "/agent/sessions"
security = HTTPBearer(auto_error=False)


class Failure(Exception):
    def __init__(self, code, message, status=400):
        self.code = code
        self.message = message
        self.status = status


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@asynccontextmanager
async def lifetime(app):
    if os.getenv("DEMO_MODE") != "1":
        raise RuntimeError("Synthetic local use only")
    st = app.state
    st.models = adapters.Model()
    for role in ("PRIMARY", "BACKUP"):
        st.models.config(role)
    st.key = secrets.token_bytes(32)
    st.cache = Redis(
        host="cache", decode_responses=True, socket_timeout=2, socket_connect_timeout=2
    )
    await st.cache.ping()
    st.vault = adapters.Vault(st.cache)
    st.pool = await asyncpg.create_pool(
        host="db", user="sample", database="sample", min_size=2, max_size=12
    )
    async with st.pool.acquire() as conn:
        await conn.execute(storage.DDL)
        await policy.seed(conn)
    task = asyncio.create_task(storage.worker(st.pool, secrets.token_bytes(32)))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await st.cache.aclose()
        await st.pool.close()


app = FastAPI(
    title="泊岸 · 对话契约实验室",
    version="1.0.0",
    lifespan=lifetime,
    docs_url=R + "/docs",
    openapi_url=R + "/openapi.json",
    redoc_url=None,
    swagger_ui_oauth2_redirect_url=None,
    responses={k: {"model": c.Error} for k in (400, 401, 403, 404, 409, 422, 429, 500)},
)


@app.exception_handler(Failure)
async def fail(_, e):
    return JSONResponse({"code": e.code, "message": e.message}, status_code=e.status)


@app.exception_handler(RequestValidationError)
async def invalid(*_):
    return JSONResponse(
        {"code": "invalid", "message": "请核对演示字段。"}, status_code=422
    )


@app.exception_handler(HTTPException)
async def unknown(_, e):
    return JSONResponse(
        {"code": "http", "message": "接口不可用。"}, status_code=e.status_code
    )


@app.middleware("http")
async def isolation(request: Request, handler):
    if request.url.hostname not in ("localhost", "127.0.0.1", "agent"):
        return JSONResponse(
            {"code": "host", "message": "仅本机使用。"}, status_code=403
        )
    if request.method == "POST":
        if request.headers.get("origin") and request.headers["origin"] != str(
            request.base_url
        ).rstrip("/"):
            return JSONResponse(
                {"code": "origin", "message": "来自其他页面的请求已被拒绝。"},
                status_code=403,
            )
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse(
                {"code": "format", "message": "请使用 JSON。"}, status_code=400
            )
    try:
        response = await handler(request)
    except Exception:  # noqa: BLE001 - suppress accidental body echoes on this demo boundary
        response = JSONResponse(
            {"code": "internal", "message": "服务暂不可用。"}, status_code=500
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def page():
    return Path("app/index.html").read_text(encoding="utf-8")


@app.get(R + "/health")
async def health():
    if not await app.state.cache.ping() or not await app.state.pool.fetchval(
        "select count(*) from guide"
    ):
        raise Failure("unavailable", "依赖未就绪。", 503)
    return {"status": "ready", "synthetic": True}


@app.post("/local/{slot}/v1/chat/completions", include_in_schema=False)
async def chat(request: Request, slot: Literal["primary", "backup"]):
    if not hmac.compare_digest(
        request.headers.get("x-local-key", ""), app.state.models.secret
    ):
        raise Failure("denied", "仅内部联调。", 403)
    mode = request.headers.get("x-case", "normal")
    if mode == "down":
        raise Failure("down", "模拟服务不可用。", 503)
    return await adapters.mock(app.state.models, await request.json(), mode)


@app.post(S, response_model=c.Credentials, status_code=201)
async def create(options: c.Start | None = None):
    options = options or c.Start()
    if options.version not in policy.CITIES[options.city]:
        raise Failure("no_version", "该城市没有此版本。")
    state = dialogue.new_session(options)
    sid = uuid4()
    token = secrets.token_urlsafe(32)
    q, choices = dialogue.prompt(state)
    async with app.state.pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "insert into session values ($1,$2,$3)",
            sid,
            json.dumps(state),
            datetime.fromisoformat(state["retention_until"]),
        )
        if state["consent_at"]:
            await storage.append_event(conn, sid, "candidate.created")
        await app.state.cache.set(
            "session:" + str(sid), digest(token), ex=adapters.DURATION
        )
    return c.Credentials(
        session_id=sid,
        session_token=token,
        expires_in=adapters.DURATION,
        reply=q,
        quick_replies=choices,
    )


async def session_auth(
    session_id: UUID, x_session_token: Annotated[str, Header()] = ""
):
    original = await app.state.cache.get("session:" + str(session_id))
    if not original or not hmac.compare_digest(original, digest(x_session_token)):
        raise Failure("session", "会话不存在或已到期。", 401)


@app.post(
    S + "/{session_id}/messages",
    response_model=c.Reply,
    dependencies=[Depends(session_auth)],
)
async def message(session_id: UUID, body: c.Message):
    if not domain.clean(body.text):
        raise Failure("empty", "请输入内容。")
    async with app.state.pool.acquire() as conn, conn.transaction():
        raw = await conn.fetchval(
            "select body from session where id=$1 and until_at>now() for update",
            session_id,
        )
        if not raw:
            raise Failure("expired", "会话已到期。", 401)
        state = json.loads(raw)
        if body.request_id:
            old = await conn.fetchval(
                "select answer from qa where sid=$1 and nonce=$2",
                session_id,
                body.request_id,
            )
            if old:
                return c.Reply.model_validate_json(old)
        if state["turn"] >= 64:
            raise Failure("limit", "请创建新演示。", 429)
        before = state["outcome"]
        consent = bool(state["consent_at"])
        reply, calls = await dialogue.run(
            state, body.text, conn, app.state.vault, app.state.models
        )
        await conn.execute(
            "update session set body=$2 where id=$1", session_id, json.dumps(state)
        )
        await conn.execute(
            "insert into qa(sid,turn,nonce,tag,mode,answer,calls) values($1,$2,$3,$4,$5,$6,$7)",
            session_id,
            state["turn"],
            body.request_id,
            reply.tag,
            reply.mode,
            reply.model_dump_json(),
            json.dumps(calls, ensure_ascii=False),
        )
        await storage.capture(conn, state["turn"], reply.tag, reply.mode, calls)
        if not consent and state["consent_at"]:
            await storage.append_event(conn, session_id, "candidate.created")
        if reply.tag == "saved":
            await storage.append_event(conn, session_id, "candidate.updated")
        if reply.tag == "completed" and not before:
            await storage.append_event(conn, session_id, "candidate.completed")
        if reply.tag == "handoff" and before != "handoff":
            await storage.append_event(conn, session_id, "handoff.requested")
        return reply


@app.post(R + "/demo/reviewer")
async def demo_reviewer():
    now = int(domain.NOW().timestamp())
    claims = {
        "sub": "demo-qc",
        "aud": "intake-lab",
        "exp": now + 1800,
        "iat": now,
        "iss": "local-demo",
    }
    return {
        "access_token": jwt.encode(claims, app.state.key, algorithm="HS256"),
        "token_type": "bearer",
        "expires_in": 1800,
    }


async def reviewer(
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
):
    try:
        if not credential:
            raise jwt.InvalidTokenError()
        p = jwt.decode(
            credential.credentials,
            app.state.key,
            algorithms=["HS256"],
            audience="intake-lab",
            issuer="local-demo",
            options={"require": ["sub", "exp", "iat"]},
        )
        if p.get("sub") != "demo-qc":
            raise jwt.InvalidTokenError()
    except jwt.InvalidTokenError:
        raise Failure("review", "请使用本机演示复核身份。", 401)


@app.get(
    R + "/agent/qc/daily", dependencies=[Depends(reviewer)], response_model=c.Report
)
async def daily(day: date | None = None):
    return await storage.report(app.state.pool, day or domain.NOW().date())


@app.get(S + "/{session_id}/trace", dependencies=[Depends(reviewer)])
async def trace(session_id: UUID):
    q = await app.state.pool.fetch(
        "select turn,tag,mode,calls from qa join session on id=sid where sid=$1 and until_at>now() order by turn",
        session_id,
    )
    events = await app.state.pool.fetch(
        "select kind,receipt is not null as acknowledged from events join session on events.sid=session.id where sid=$1 and until_at>now()",
        session_id,
    )
    return {
        "turns": [{**dict(r), "calls": json.loads(r["calls"])} for r in q],
        "events": [dict(r) for r in events],
    }


@app.post(R + "/vault/tokenize", dependencies=[Depends(reviewer)])
async def tokenize(item: c.BodyToken):
    try:
        return await app.state.vault.tokenize(item.type, item.value)
    except ValueError:
        raise Failure("alias", "仅限内置化名。")


@app.post(R + "/vault/detokenize", dependencies=[Depends(reviewer)])
async def resolve(body: c.Resolve):
    value = await app.state.vault.detokenize(body.token)
    if value is None:
        raise Failure("missing", "该演示代号不存在或已到期。", 404)
    await app.state.pool.execute("insert into audit(reason) values($1)", body.reason)
    return {"value": value, "masked": value[:1] + "**"}
