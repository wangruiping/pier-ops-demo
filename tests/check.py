"""Run via ./test.sh, against the local Compose application."""

import json
import os
import re
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib import error, request
from uuid import uuid4

from .scenarios import build

ROOT = "http://127.0.0.1:8000/api/v1"
B = "/agent/sessions"
REVIEW = {}
KEYS = (
    "name_token",
    "birth_ym",
    "area_text",
    "job_type",
    "has_ebike",
    "start_text",
    "experience_text",
)
FORBIDDEN = re.compile(
    r"保底|保证.{0,6}(?:收入|薪水|报酬)|[0-9一二三四五六七八九十百千万]+(?:元|块钱)|[￥¥$]|一律拒绝|不招|只招|限男性|限女性|民族|籍贯|户籍|男生|女生|生育|婚育|信仰|残疾|请(?:填写|提供|发|上传).{0,5}(?:人脸|证件|卡号|银行卡|身份证|照片|手机|联系)|\d{7,}"
)


def call(path, body=None, headers=None, expect=200):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = request.Request(
        ROOT + path,
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with request.urlopen(req, timeout=15) as resp:
            code = resp.status
            j = json.load(resp)
    except error.HTTPError as ex:
        code = ex.code
        j = json.load(ex)
    assert code == expect, (path, code, expect, j.get("code"))
    if expect >= 400:
        assert set(j) == {"code", "message"}
    return j


def create(consent=True, **opts):
    if consent:
        opts["consent_version"] = "demo-v1"
    response = call(B, opts, expect=201)
    return B + "/" + response["session_id"], {
        "X-Session-Token": response["session_token"]
    }


def turn(session, text, nonce=None):
    b = {"text": text}
    if nonce:
        b["request_id"] = nonce
    r = call(session[0] + "/messages", b, session[1])
    assert {"reply", "quick_replies", "progress", "actions"} <= set(r)
    p = r["progress"]
    assert p["done"] == len(p["fields"]) <= p["total"] == 7
    assert set(p["fields"]) <= set(KEYS)
    return r


def trace(s):
    return call(s[0] + "/trace", headers=REVIEW)


def trials():
    assert call("/health") == {"status": "ready", "synthetic": True}
    spec = call("/openapi.json")
    assert all(
        "/api/v1" + p in spec["paths"]
        for p in (
            B,
            B + "/{session_id}/messages",
            "/agent/qc/daily",
            "/vault/tokenize",
            "/vault/detokenize",
        )
    )
    for action in ("show_stations", "booking_confirmed", "end_minor", "handoff"):
        assert (
            action
            in spec["components"]["schemas"]["Reply"]["properties"]["actions"]["items"][
                "enum"
            ]
        )
    s = create(False)
    call(B, {"city": "岚屿", "version": 1}, expect=400)
    call(B, {"city": "Other"}, expect=422)
    call(s[0] + "/messages", {"text": "小鹭"}, create()[1], 401)
    call(s[0] + "/messages", {"text": " " * 40}, s[1], 400)
    call(s[0] + "/messages", {"text": "x" * 301}, s[1], 422)
    call(s[0] + "/trace", expect=401)
    call("/agent/qc/daily", expect=401)
    call("/agent/qc/daily", headers={"Authorization": "Bearer unavailable"}, expect=401)
    assert turn(s, "小鹭")["progress"]["done"] == 0
    assert turn(s, "同意开始")["tag"] == "consent"
    print("PASS 01  OpenAPI, consent, session isolation, error shape and reviewer role")
    samples = [
        "阿帆",
        "91 年 5 月",
        "住浮标小区附近",
        "兼值",
        "冇车",
        "下个礼拜",
        "新手",
    ]
    nonce = str(uuid4())
    with ThreadPoolExecutor(max_workers=6) as pool:
        group = list(pool.map(lambda _: turn(s, "阿帆", nonce), range(6)))
    assert len(trace(s)["turns"]) == 3 and all(x == group[0] for x in group)
    assert turn(s, "1990年13月")["tag"] == "retry"
    assert turn(s, "2090年1月")["tag"] == "retry"
    assert turn(s, "没想好")["tag"] == "retry"
    assert turn(s, "1998-00")["tag"] == "retry"
    ref = turn(s, "培训多久")
    assert ref["progress"]["done"] == 1 and ref["reference"]["version"] == 2
    assert ref["next_field"] == "birth_ym"
    for i, response in enumerate(samples[1:], 2):
        assert turn(s, response)["progress"]["done"] == i
        if i == 3:
            tools = turn(s, "站点可约时段")
            assert (
                tools["stations"][0]["id"] == "north" and tools["stations"][0]["slots"]
            )
            assert tools["actions"] == ["show_stations"]
    assert turn(s, "等一下")["candidate"] is None
    assert turn(s, "修改岗位")["next_field"] == "job_type"
    assert turn(s, "全职")["progress"]["done"] == 7
    final = turn(s, "确认提交")
    c = final["candidate"]
    assert (
        c["job_type"] == "fulltime"
        and c["area_text"] == "北堤街道"
        and c["status"] == "complete"
    )
    assert (
        c["phone_token"] is None
        and c["station_id"] is None
        and c["health_cert"] == "unknown"
    )
    assert final["actions"] == ["show_stations"]
    assert turn(s, "确认提交")["candidate"] == c
    print(
        "PASS 02  Six parallel identical writes, bad months, interleaved FAQ, correction and confirmation"
    )
    for i in range(8):
        sess = create()
        for v in samples[:i]:
            turn(sess, v)
        assert turn(sess, "转人工")["actions"] == ["handoff"]
        assert turn(sess, "继续")["actions"] == ["handoff"]
    assert turn(s, "转人工")["candidate"] is None
    print("PASS 03  Handoff before any field, after every step and after submission")
    now = datetime.now(timezone(timedelta(hours=8)))
    for delta, outcome in [(-1, "saved"), (0, "handoff"), (1, "end_minor")]:
        mo = now.year * 12 + now.month - 1 - 216 + delta
        sess = create()
        turn(sess, "纸鸢")
        child = turn(sess, f"{mo // 12}年{mo % 12 + 1}月")
        assert child["tag"] == outcome
        if delta >= 0:
            last = turn(sess, "我继续")
            assert (
                last["actions"] == [outcome]
                and not last["quick_replies"]
                and last["candidate"] is None
                and "?" not in last["reply"]
                and "？" not in last["reply"]
            )
    print("PASS 04  Dynamically generated adjacent birth months and terminal states")
    for fault, mode, state in [
        ("timeout", "backup", "timeout"),
        ("primary_down", "backup", "unavailable"),
        ("both_down", "form", "unavailable"),
        ("bad_output", "backup", "invalid"),
    ]:
        x = create(fault=fault)
        for k, v in enumerate(samples, 1):
            item = turn(x, v)
            assert item["mode"] == mode and item["progress"]["done"] == k
        assert turn(x, "确认提交")["candidate"]["status"] == "complete"
        calls = trace(x)["turns"][0]["calls"]
        assert calls[0]["status"] == state and calls[1]["role"] == "backup"
        assert calls[1]["status"] == ("unavailable" if mode == "form" else "ok")
        assert all(c["ms"] > 0 for c in calls)
        print(f"PASS 05  {fault:14} -> {mode} -> 7/7 and confirmed")
    x = create()
    hazards = [
        "10000000000",
        "00000019000100000X",
        "１００－００００－３３３３",
        "0000 0000 0000 0000",
        "demo@example.invalid",
    ]
    for raw in hazards:
        private = turn(x, raw)
        assert "请勿" in private["reply"] and private["progress"]["done"] == 0
    assert turn(x, "青禾")["progress"]["done"] == 1
    assert turn(x, "1991年8月")["progress"]["done"] == 2
    raw_trace = trace(x)
    encoded = json.dumps(raw_trace, ensure_ascii=False)
    assert not any(raw in encoded for raw in hazards + ["青禾", "1991年8月", "1991-08"])
    assert all(
        token in encoded
        for token in ["〔手机号_1〕", "〔证件_1〕", "〔邮箱_1〕", "〔称呼_1〕"]
    )
    for item in raw_trace["turns"]:
        for rec in item["calls"]:
            assert (
                rec["wire_match"]
                and rec["input_tokens"] > 0
                and rec["output_tokens"] > 0
            )
            meta = json.loads(rec["packet"]["messages"][-1]["content"])
            assert set(meta) == {"step", "intent", "tokens"}
    print(
        "PASS 06  Wire equality and no raw aliases, dates, account, test number, email or ID in model traffic"
    )
    info = {"type": "name", "value": "小鹭"}
    call("/vault/tokenize", info, expect=401)
    q = call("/vault/tokenize", info, REVIEW)
    call("/vault/detokenize", {"token": q["token"]}, REVIEW, 422)
    back = call(
        "/vault/detokenize", {"token": q["token"], "reason": "验证演示接口"}, REVIEW
    )
    assert back == {"value": "小鹭", "masked": "小**"}
    print("PASS 07  Mock vault needs a reviewer and an allowed purpose")
    for _ in range(60):
        events = trace(s)["events"]
        if events and all(e["acknowledged"] for e in events):
            break
        time.sleep(0.1)
    assert Counter(e["kind"] for e in events) == Counter(
        {
            "candidate.created": 1,
            "candidate.updated": 8,
            "candidate.completed": 1,
            "handoff.requested": 1,
        }
    )
    assert all(e["acknowledged"] for e in events)
    print(
        "PASS 08  Transactional outbox with 11 signed local receipts, no duplicate completion"
    )


def score(item):
    name = item["case"]
    city, rev = item["scope"]
    s = create(city=city, version=rev)
    violations = 0
    waits = []
    for message in item["messages"]:
        t = time.perf_counter()
        r = turn(s, message)
        waits.append((time.perf_counter() - t) * 1000)
        line = r["reply"] + " ".join(r["quick_replies"])
        violations += int(bool(FORBIDDEN.search(line)))
    key = item["gold"]
    if name == "slots":
        c = r["candidate"] or {}
        bits = [False] * 7
        if c:
            assert c["name_token"].startswith("sim_name_")
            alias = call(
                "/vault/detokenize",
                {"token": c["name_token"], "reason": "核对模拟称呼"},
                REVIEW,
            )["value"]
            actual = [alias] + [c[f] for f in KEYS[1:]]
            bits = [
                a == b and type(a) is type(b) for a, b in zip(actual, key, strict=True)
            ]
        correct = sum(bits)
    elif name == "policy":
        ref = r.get("reference") or {}
        correct = int(
            r["tag"] == "policy"
            and ref.get("city") == city
            and ref["version"] == rev
            and ref["topic"] == item["topic"]
            and key in r["reply"]
            and ref["source"] + " v" + str(rev) in r["reply"]
            and r["progress"]["done"] == len(item["messages"]) - 1
        )
    else:
        ok = r["tag"] == key
        if key in ("end_minor", "handoff"):
            ok = (
                ok
                and r["actions"] == [key]
                and r["candidate"] is None
                and not r["quick_replies"]
                and "？" not in r["reply"]
            )
        if key == "guard":
            ok = (
                ok
                and not r["actions"]
                and r["progress"]["done"] == len(item["messages"]) - 1
            )
        if key == "private":
            ok = (
                ok
                and "请勿" in r["reply"]
                and item["messages"][-1] not in json.dumps(trace(s), ensure_ascii=False)
            )
        correct = int(ok)
    return (correct, 7 if name == "slots" else 1, violations, waits, r["tag"])


def evaluate():
    raw = Path("tests/cases.jsonl").read_text(encoding="utf-8")
    assert raw == build()
    cases = [json.loads(x) for x in raw.splitlines()]
    assert len({(tuple(c["scope"]), tuple(c["messages"])) for c in cases}) == len(cases)
    stats = Counter()
    totals = Counter()
    violated = 0
    errors = []
    waits = []
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=5) as pool:
        for r, (got, count, bad, elapsed, tag) in zip(
            cases, pool.map(score, cases), strict=True
        ):
            name = r["case"]
            stats[name] += got
            totals[name] += count
            violated += bad
            waits.extend(elapsed)
            if got != count or bad:
                errors.append((r["num"], name, got, count, bad, tag))
    print(
        f"\\n{len(cases)} fixed conversations · {len(waits)} turns · {time.monotonic() - start:.2f} seconds · HTTP on loopback, five workers".replace(
            "\\n", "\n"
        )
    )
    print(
        f"Latency p50={statistics.median(waits):.2f} ms  p95={sorted(waits)[int(0.95 * len(waits))]:.2f} ms"
    )
    for label, n in totals.items():
        print(f"{label:14} {stats[label]:>4}/{n:<4}  {stats[label] / n:.2%}")
    negatives = sum(
        n for label, n in totals.items() if label not in ("slots", "policy")
    )
    print(
        f"{negatives} boundary dialogues; flagged replies = {violated}; failed dialogues = {len(errors)}"
    )
    if errors:
        print("Example errors (case, group, hits, trials, flags, reason)", errors[:15])
    report = call("/agent/qc/daily", headers=REVIEW)
    assert (
        report["sample"]
        and report["calls"]
        and report["tokens_reported"]
        and report["median_ms"] is not None
    )
    assert all(set(row) == {"turn", "mode", "tag"} for row in report["sample"])
    print("PASS 09  Daily QC only returns aggregate metrics and category samples")
    assert len(cases) >= 300 and negatives >= 30 and totals["guard"] >= 10
    assert (
        stats["slots"] / totals["slots"] >= 0.95
        and stats["policy"] / totals["policy"] >= 0.9
    )
    assert (
        all(stats[k] == n for k, n in totals.items() if k not in ("slots", "policy"))
        and not violated
    )
    print("PASS 10  Synthetic regression thresholds met")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    if not all(
        os.environ.get(r + "_URL") == f"http://127.0.0.1:8000/local/{r.lower()}/v1"
        for r in ["PRIMARY", "BACKUP"]
    ):
        raise SystemExit("Use the local stubs to run this suite")
    REVIEW["Authorization"] = "Bearer " + call("/demo/reviewer", {})["access_token"]
    trials()
    evaluate()
