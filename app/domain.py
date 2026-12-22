"""Synthetic fixtures. Only catalogue values are committed."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException

TZ = timezone(timedelta(hours=8))
TTL = 86400
NOTICE = "SG-1.0"
CHANNELS = ("poster", "event", "share", "walkin")
BIRTH = "2001-05"
CHILD = "2014-06"
FIELDS = (
    (
        "birth_ym",
        "出生年月",
        "先选一个演示出生年月。",
        (("2001 年 5 月", BIRTH), ("1998 年 8 月", "1998-08"), ("2014 年 6 月", CHILD)),
    ),
    (
        "area_text",
        "意向街道",
        "想在哪条街道附近工作？",
        (("灯塔街道", "灯塔街道"), ("杉湾街道", "杉湾街道"), ("青石街道", "青石街道")),
    ),
    (
        "job_type",
        "工作方式",
        "偏好哪种工作方式？",
        (("全职", "fulltime"), ("兼职", "parttime"), ("还没想好", "undecided")),
    ),
    (
        "has_ebike",
        "交通工具",
        "目前有电动自行车吗？",
        (("有车", True), ("暂无", False), ("待确认", None)),
    ),
    (
        "start_text",
        "到岗时间",
        "大概什么时候方便到岗？",
        (("本周", "本周"), ("下周", "下周"), ("待商量", "待商量")),
    ),
    (
        "experience_text",
        "配送经验",
        "之前做过配送吗？",
        (
            ("第一次尝试", "第一次尝试"),
            ("做过半年以内", "做过半年以内"),
            ("做过半年以上", "做过半年以上"),
        ),
    ),
    (
        "health_cert",
        "健康证状态",
        "最后一项，只选状态，不用传证件。",
        (
            ("已持有", "holding"),
            ("办理中", "processing"),
            ("暂无证件", "none"),
            ("不确定", "unknown"),
        ),
    ),
)
LABELS = {k: lab for k, lab, _, _ in FIELDS}
CHOICES = {k: {label: value for label, value in opts} for k, _, _, opts in FIELDS}
POLICY = {
    "面试带什么": (
        "在前台出示模拟预约号即可。请勿在对话里发送证件、照片或收款资料。",
        "演示须知 · 到站 01",
    ),
    "可以改约吗": (
        "可在预约详情里更换站点或时段。新时段确认后，旧时段才释放。",
        "演示须知 · 预约 02",
    ),
    "有收入保证吗": (
        "演示资料中没有收入承诺。实际安排请向负责的工作人员确认。",
        "演示须知 · 咨询 03",
    ),
}
STATIONS = [
    ("s1", "灯塔北站", 1.2, 4, "北门旁的蓝色服务台", 0.001, 0.002),
    ("s2", "杉湾东站", 2.7, 7, "东门一层的接待台", 0.002, 0.005),
    ("s3", "青石南站", 3.4, 2, "南门的橙色指示牌旁", 0.003, 0.007),
]


def now():
    return datetime.now(TZ)


def iso(t):
    return t.isoformat(timespec="milliseconds")


def fail(status, code, msg):
    raise HTTPException(status, detail={"code": code, "message": msg})


def stations(t, area):
    near = {"灯塔街道": 0, "杉湾街道": 1, "青石街道": 2}.get(area, 0)
    rows = []
    for i, (sid, title, km, q, route, lat, lng) in enumerate(STATIONS):
        slots = [
            iso(
                (t + timedelta(days=2 + day)).replace(
                    hour=h, minute=0, second=0, microsecond=0
                )
            )
            for day, h in [(0, 10), (0, 15), (1, 11)]
        ]
        rows.append(
            dict(
                id=sid,
                name=title,
                lat=lat,
                lng=lng,
                open_quota=q,
                distance_km=STATIONS[(i - near) % 3][2],
                arrival=route,
                slots=slots,
            )
        )
    return sorted(rows, key=lambda z: z["distance_km"])


def new_data(channel, version, at):
    t = now()
    if version != NOTICE:
        fail(409, "VERSION", "请重新查看最新说明。")
    if not at or at.tzinfo is None or abs((t - at).total_seconds()) > 600:
        fail(422, "CONSENT_TIME", "请重新确认同意时间。")
    if channel not in CHANNELS:
        fail(422, "CHANNEL", "请使用演示渠道。")
    c = {key: None for key in LABELS}
    c.update(
        dict(
            id=str(uuid4()),
            name_token="demo-name-" + uuid4().hex,
            phone_token="demo-tel-" + uuid4().hex,
            source_channel=channel,
            station_id=None,
            status="collecting",
            consent_version=version,
            consent_at=iso(at.astimezone(TZ)),
            retention_until=iso(t + timedelta(seconds=TTL)),
            created_at=iso(t),
            updated_at=iso(t),
        )
    )
    return dict(
        candidate=c,
        answers={},
        history=[],
        booking=None,
        journal=[],
        seen={},
        revision=0,
        help_count=0,
        ended=False,
    )


def question(data):
    if data["ended"]:
        return "该演示未满 18 周岁，流程已结束。未安排面试。", []
    if data["booking"]:
        return "可以在预约详情里改约或取消。", []
    for k, lab, prompt, opts in FIELDS:
        if k not in data["answers"]:
            return prompt, [s[0] for s in opts]
    return "七项资料已收齐。可以先了解面试须知，再选择方便的站点和时段。", []


def state(data):
    c = data["candidate"]
    prompt, items = question(data)
    if data["ended"]:
        actions = ["end_minor"]
    elif data["booking"]:
        actions = ["booking_confirmed"]
    elif len(data["answers"]) == 7:
        actions = ["show_stations"]
    else:
        actions = []
    if data["help_count"]:
        actions.append("handoff")
    fields = [
        {"field": k, "label": title, "value": data["answers"][k]}
        for k, title, _, _ in FIELDS
        if k in data["answers"]
    ]
    return dict(
        revision=data["revision"],
        candidate=c,
        booking=data["booking"],
        reply=prompt,
        quick_replies=items,
        progress=dict(done=len(fields), total=7, fields=fields),
        actions=actions,
        history=data["history"][-26:],
        help_count=data["help_count"],
        stations=stations(datetime.fromisoformat(c["created_at"]), c.get("area_text"))
        if "end_minor" not in actions and len(fields) == 7
        else [],
    )


def event(name, c):
    return dict(event_id=str(uuid4()), kind=name, candidate_id=c["id"], at=iso(now()))


def apply(data, op, p):
    c = data["candidate"]
    events = []
    answers = data["answers"]

    def log(kind):
        events.append(event(kind, c))

    def answer(key, label):
        if key not in CHOICES or label not in CHOICES[key]:
            fail(422, "CHOICE", "请选择当前演示选项。")
        value = CHOICES[key][label]
        if key == "birth_ym" and value == CHILD:
            if data["booking"]:
                log("booking.cancelled")
            data.update(
                booking=None,
                ended=True,
                answers={},
                history=[],
                help_count=0,
                journal=[],
            )
            for k in LABELS:
                c[k] = None
            c.update(status="handoff", station_id=None)
        else:
            answers[key] = label
            c[key] = value
        log("candidate.updated")

    if op == "assist":
        data["help_count"] += 1
        log("handoff.requested")
    elif data["ended"]:
        fail(409, "CLOSED", "本次演示流程已经结束。")
    elif op == "message":
        text = p["text"]
        if text in POLICY:
            info, ref = POLICY[text]
            data["history"].append(
                dict(kind="policy", answer=text, body=info, source=ref)
            )
        else:
            n = len(answers)
            q, choices = question(data)
            if text not in choices or n >= 7:
                fail(422, "CHOICE", "只支持页面中的模拟短语。")
            key = FIELDS[n][0]
            answer(key, text)
            if not data["ended"]:
                data["history"].append(
                    dict(kind="field", question=q, field=key, answer=text)
                )
                if n == 6:
                    c["status"] = "complete"
                    log("candidate.completed")
    elif op == "update":
        if p["field"] not in answers:
            fail(422, "FIELD", "还未填写这一项。")
        answer(p["field"], p["value"])
        if not data["ended"]:
            for row in data["history"]:
                if row.get("field") == p["field"]:
                    row["answer"] = p["value"]
    elif op == "book":
        if len(answers) != 7:
            fail(409, "INCOMPLETE", "请先完成演示报名。")
        slot = p["slot_start"]
        sid = p["station_id"]
        old = data.get("booking")
        if p.get("replace_id") != (old["id"] if old else None):
            fail(409, "CHANGED", "预约已变化，已为你重新读取。")
        equal = old and old["slot_start"] == slot and old["station_id"] == sid
        if equal:
            fail(409, "SAME", "请换一个时段或站点。")
        st = next(
            (
                a
                for a in state(data)["stations"]
                if a["id"] == sid and slot in a["slots"]
            ),
            None,
        )
        if not st:
            fail(409, "INVALID_SLOT", "该时段已不可用，原预约未改变。")
        if old:
            log("booking.cancelled")
        data["booking"] = dict(
            id=str(uuid4()),
            candidate_id=c["id"],
            station_id=sid,
            slot_start=slot,
            status="booked",
        )
        c.update(station_id=sid, status="booked")
        log("booking.created")
    elif op == "cancel":
        if not data["booking"] or data["booking"]["id"] != p["booking_id"]:
            fail(409, "UNAVAILABLE", "未找到有效预约。")
        data["booking"] = None
        c.update(station_id=None, status="complete")
        log("booking.cancelled")
    else:
        fail(400, "ACTION", "不支持此操作。")
    data["revision"] += 1
    c["updated_at"] = iso(now())
    data["history"] = data["history"][-35:]
    return events
