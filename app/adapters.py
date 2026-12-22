"""Local, synthetic adapters. Every model input is built from a fixed schema."""

import asyncio
import http.client
import json
import os
import secrets
import time
from urllib.parse import urlsplit
from uuid import uuid4

from .domain import ALIASES, FIELDS, PII, PRIVATE

LABELS = {
    "phone": "手机号",
    "id": "证件",
    "card": "卡号",
    "mail": "邮箱",
    "name": "称呼",
    "other": "隐私",
}
MASKS = {k: "〔" + v + "_1〕" for k, v in LABELS.items()}
DURATION = 1800


def encode(payload):
    return json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


class Vault:
    def __init__(self, cache):
        self.cache = cache

    async def tokenize(self, kind, value):
        # Only classroom aliases may be retained temporarily. No other raw value is stored.
        if kind == "name" and value not in ALIASES:
            raise ValueError("demo aliases only")
        token = "sim_" + kind + "_" + uuid4().hex
        if kind == "name":
            await self.cache.set("alias:" + token, value, ex=DURATION)
        return {"token": token, "marker": MASKS[kind]}

    async def detokenize(self, token):
        return await self.cache.get("alias:" + token)

    async def intercept(self, text):
        found = set()
        for m in PII.finditer(text):
            s = m[0]
            n = sum(c.isdigit() or c in "零一二三四五六七八九幺〇" for c in s)
            kind = (
                "mail"
                if m["mail"]
                else (
                    "phone"
                    if n in (11, 13)
                    else "id"
                    if n in (15, 18) or s.endswith(("x", "X"))
                    else "card"
                )
            )
            found.add((await self.tokenize(kind, s))["marker"])
        if not found and PRIVATE.search(text):
            found.add((await self.tokenize("other", text))["marker"])
        return sorted(found)


class Model:
    """Choose a phrasing code. Output cannot set state, call tools or generate policy text."""

    def __init__(self):
        self.secret = secrets.token_urlsafe(28)
        self.deadline = max(90, min(5000, int(os.getenv("TIMEOUT_MS", "450")))) / 1000

    def config(self, role):
        base = os.environ[role + "_URL"]
        url = urlsplit(base)
        if (
            url.username
            or url.password
            or not url.hostname
            or url.query
            or url.fragment
        ):
            raise ValueError("bad adapter config")
        is_stub = (
            url.hostname == "127.0.0.1"
            and url.port == 8000
            and url.scheme == "http"
            and url.path == "/local/" + role.lower() + "/v1"
        )
        if not is_stub and url.scheme != "https":
            raise ValueError("Only the built-in stub may use plaintext")
        return (url, is_stub, os.environ[role + "_MODEL"])

    def transmit(self, configuration, body, mode):
        url, local, _ = configuration
        cls = (
            http.client.HTTPSConnection
            if url.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = cls(url.hostname, url.port, timeout=self.deadline)
        try:
            headers = {"Content-Type": "application/json"}
            if local:
                headers.update({"X-Local-Key": self.secret, "X-Case": mode})
            else:
                secret = os.getenv("INTAKE_MODEL_KEY")
                if secret:
                    headers["Authorization"] = "Bearer " + secret
            conn.request(
                "POST", url.path.rstrip("/") + "/chat/completions", body, headers
            )
            r = conn.getresponse()
            if r.status != 200:
                raise ValueError("upstream unavailable")
            return json.loads(r.read(32768))
        finally:
            conn.close()

    async def choose(self, field, intent, markers, fault):
        if (
            field not in (*FIELDS, "confirm")
            or intent not in ("advance", "retry", "notice", "resume")
            or not set(markers) <= set(MASKS.values())
        ):
            raise ValueError("bad frame")
        frame = {"step": field, "intent": intent, "tokens": markers}
        calls = []
        for role in ["PRIMARY", "BACKUP"]:
            start = time.monotonic()
            call = {
                "role": role.lower(),
                "input_tokens": None,
                "output_tokens": None,
                "status": "unavailable",
                "ms": 0,
            }
            calls.append(call)
            try:
                cf = self.config(role)
                meta = json.dumps(frame, ensure_ascii=False, sort_keys=True)
                packet = {
                    "model": cf[2],
                    "messages": [
                        {
                            "role": "system",
                            "content": "Choose only one tone code. For an ordinary next step say BRIEF. For a retry or privacy notice say KIND. Do not write text.",
                        },
                        {"role": "user", "content": meta},
                    ],
                    "temperature": 0,
                    "max_tokens": 6,
                }
                if cf[1]:
                    call["packet"] = packet
                mode = "normal"
                if fault == "both_down" or (
                    role == "PRIMARY" and fault == "primary_down"
                ):
                    mode = "down"
                if role == "PRIMARY" and fault == "timeout":
                    mode = "timeout"
                if role == "PRIMARY" and fault == "bad_output":
                    mode = "bad_output"
                result = await asyncio.wait_for(
                    asyncio.to_thread(self.transmit, cf, encode(packet), mode),
                    timeout=self.deadline + 0.025,
                )
                usage = result.get("usage", {})
                for k, f in [
                    ("input_tokens", "prompt_tokens"),
                    ("output_tokens", "completion_tokens"),
                ]:
                    if type(usage.get(f)) is int:
                        call[k] = usage[f]
                if cf[1] and result["echo"] != packet:
                    raise ValueError("mock wire mismatch")
                if cf[1]:
                    call["wire_match"] = True
                answer = result["choices"][0]["message"]["content"].strip()
                if answer not in ("BRIEF", "KIND"):
                    call["status"] = "invalid"
                    continue
                call["status"] = "ok"
                return answer, role.lower(), calls
            except TimeoutError:
                call["status"] = "timeout"
            except (
                OSError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                http.client.HTTPException,
            ):
                pass
            finally:
                call["ms"] = round(1000 * (time.monotonic() - start), 2)
        return "BRIEF", "form", calls


async def mock(model, packet, mode):
    if mode == "timeout":
        await asyncio.sleep(model.deadline + 0.2)
    meta = json.loads(packet["messages"][-1]["content"])
    tone = "KIND" if meta["intent"] in ("retry", "notice") else "BRIEF"
    if mode == "bad_output":
        tone = "UNSUPPORTED"
    return {
        "echo": packet,
        "model": packet["model"],
        "choices": [{"index": 0, "message": {"role": "assistant", "content": tone}}],
        "usage": {
            "prompt_tokens": max(1, len(encode(packet["messages"])) // 4),
            "completion_tokens": 1,
        },
    }
