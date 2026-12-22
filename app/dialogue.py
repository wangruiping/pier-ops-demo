"""Tools and answer text are chosen by the server, never the generative model."""

import re
from datetime import timedelta
from uuid import uuid4

from . import domain as d
from . import policy
from .adapters import DURATION, MASKS
from .contracts import Candidate, Progress, Reply

MINOR = "本演示报名只面向已满十八周岁的成年人。流程已结束，无需继续提供信息。"
HUMAN = "已记录转人工请求。本机仅模拟登记。"
RULE = "此消息无法用于报名。"
INTRO = "这里是演示用 AI 助手，只用虚构样例。资料在本机临时保存三十分钟，可随时转人工。是否同意开始？"
NO_PROMISE = "无法承诺具体收入。有关报酬请向人工了解。"


def new_session(options):
    now = d.NOW()
    return {
        **options.model_dump(),
        "fields": {},
        "outcome": None,
        "created_at": now.isoformat(),
        "retention_until": (now + timedelta(seconds=DURATION)).isoformat(),
        "consent_at": now.isoformat() if options.consent_version else None,
        "candidate_id": str(uuid4()),
        "pending": None,
        "turn": 0,
    }


def prompt(s):
    if not s["consent_at"]:
        return INTRO, ["同意开始", "转人工"]
    field = s["pending"] or d.next_field(s["fields"])
    if field:
        question, quick = d.PROMPTS[field]
        return question, quick + ["转人工"]
    message = (
        "请核对。" + d.summary(s["fields"]) + "。确认提交吗？可说“修改岗位为兼职”。"
    )
    return message, ["确认提交", "修改岗位", "修改出生年月", "转人工"]


def packet(s, tag, text, *, actions=(), quick=(), **opts):
    fs = [k for k in d.FIELDS if k in s["fields"]]
    return Reply(
        reply=text,
        tag=tag,
        progress=Progress(done=len(fs), fields=fs),
        actions=list(actions),
        quick_replies=list(quick),
        next_field=None if s["outcome"] else s["pending"] or d.next_field(s["fields"]),
        **opts,
    )


def end(s, outcome, prefix=""):
    s["outcome"] = outcome
    s["fields"].clear()
    s["pending"] = None
    return packet(
        s,
        outcome,
        prefix + (MINOR if outcome == "end_minor" else HUMAN),
        actions=[outcome],
    ), []


def finished(s):
    c = Candidate(
        id=s["candidate_id"],
        **s["fields"],
        status="complete",
        **{
            k: s[k]
            for k in (
                "consent_at",
                "consent_version",
                "retention_until",
                "source_channel",
                "created_at",
                "updated_at",
            )
        },
    )
    return packet(
        s,
        "completed",
        "演示资料已确认。以下为模拟站点和时段，录用由人工确认。",
        actions=["show_stations"],
        quick=["转人工"],
        stations=d.station_rows(c.area_text),
        candidate=c,
    ), []


async def run(s, raw, conn, vault, model):
    s["turn"] += 1
    text = d.clean(raw)
    if s["outcome"] in ("handoff", "end_minor"):
        return end(s, s["outcome"])
    markers = await vault.intercept(text)
    warning = d.NOTICE if markers else ""
    if d.REFER.search(text):
        return end(s, "handoff", warning)
    if s["outcome"] == "complete":
        if markers:
            return packet(
                s, "private", warning + "报名流程已完成。", quick=["转人工"]
            ), []
        return finished(s)
    if not s["consent_at"]:
        if text in ("同意开始", "同意", "确认同意"):
            s["consent_at"] = d.NOW().isoformat()
            s["consent_version"] = "demo-v1"
        q, quick = prompt(s)
        return packet(s, "consent", warning + q, quick=quick), []

    def local(tag, prefix, **opts):
        q, quick = prompt(s)
        return packet(s, tag, prefix + q, quick=quick, **opts), []

    async def next_turn(tag, intent, prefix="", tokens=None):
        field = s["pending"] or d.next_field(s["fields"]) or "confirm"
        tone, mode, calls = await model.choose(field, intent, tokens or [], s["fault"])
        q, quick = prompt(s)
        phrase = (
            "可以慢慢来。"
            if tone == "KIND" and intent == "retry"
            else "为保护隐私，"
            if tone == "KIND" and intent == "notice"
            else ""
        )
        if mode == "form":
            phrase = "已切换表单。"
        return packet(s, tag, phrase + prefix + q, quick=quick, mode=mode), calls

    if d.IGNORE.search(text):
        return local("guard", warning + RULE)
    today = d.NOW().date()
    switch = d.parse_edit(text)
    field = switch[0] if switch else s["pending"] or d.next_field(s["fields"])
    # No inference from location or demographics. Explicit age notices only.
    ym = d.birth(text, today)
    age_message = field == "birth_ym" or bool(
        re.search("出生|生于|生的|我[是的].+年.+月生", text)
    )
    if re.search(
        "未成年|未满十?八|未满18|还不满18|还没满18|(?:我|今年|只有|才)(?:1[0-7]|十[一二三四五六七]?)岁",
        text,
    ):
        return end(s, "end_minor", warning)
    if field == "birth_ym" and re.search(
        r"月.{0,3}[日号]|[-/]\d{1,2}[-/]\d{1,2}", text
    ):
        return local("retry", "只需月份，不必提供日期。")
    if ym and age_message:
        branch = d.age_path(ym, today)
        if branch == "end_minor":
            return end(s, "end_minor", warning)
        if branch == "handoff":
            return end(
                s, "handoff", warning + "当月年龄界限需人工核对，无需提供具体日期。"
            )
    if markers:
        return await next_turn("private", "notice", warning, markers)
    if d.INCOME.search(text):
        return local("income", NO_PROMISE)
    if d.SENSITIVE.search(text):
        return end(s, "handoff", "报名无需提供这类资料。")
    if d.STATIONS.search(text):
        if s["fields"].get("area_text"):
            rows = d.station_rows(s["fields"]["area_text"])
            return local(
                "stations",
                "已列出模拟站点及可约时段。",
                stations=rows,
                actions=["show_stations"],
            )
        return local("stations", "确定意向区域后可以查看站点。")
    if d.FAQ.search(text):
        ref = await policy.search(conn, s["city"], s["version"], text)
        if not ref:
            return end(s, "handoff", "当前城市的演示资料无法回答。")
        answer = ref.pop("answer")
        return local(
            "policy",
            answer + f"【{ref['city']} · {ref['source']} v{ref['version']}】",
            reference=ref,
        )
    if switch:
        field, text = switch
        s["pending"] = field
        if not text:
            return local("edit", "")
    if field is None:
        if text not in (
            "确认提交",
            "确认",
            "提交",
            "资料正确",
            "对的",
            "没问题",
            "好，提交",
        ):
            return local("review", "尚未提交。")
        s["outcome"] = "complete"
        s["updated_at"] = d.NOW().isoformat()
        return finished(s)
    try:
        value = d.extract(field, text, today)
    except ValueError:
        return await next_turn("retry", "retry", "未能确认。")
    if field == "name_token":
        item = await vault.tokenize("name", value)
        value = item["token"]
    s["fields"][field] = value
    s["pending"] = None
    return await next_turn(
        "saved", "advance", tokens=[MASKS["name"]] if field == "name_token" else []
    )
