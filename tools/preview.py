"""Create a labelled, static summary from the default synthetic metrics."""

from urllib.request import Request, urlopen
from pathlib import Path
import json, os
from html import escape

base = "http://127.0.0.1:" + os.getenv("PIER_PORT", "8227") + "/api/v1"
account = json.load(
    urlopen(
        Request(
            base + "/demo/session",
            b'{"actor":"reader"}',
            {"Content-Type": "application/json"},
        )
    )
)
stats = json.load(
    urlopen(
        Request(
            base + "/metrics",
            headers={"Authorization": "Bearer " + account["access_token"]},
        )
    )
)
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 540" width="1200" height="540">',
    '<g font-family="PingFang SC,Microsoft YaHei,system-ui,sans-serif">',
]


def text(x, y, t, size=16, color="#113532", weight=500, anchor="start"):
    svg.append(
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-size="{size}" font-weight="{weight}">{escape(str(t))}</text>'
    )


def box(x, y, w, h, c, r=0):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}" rx="{r}"/>')


box(0, 0, 1200, 540, "#f4f7f6")
box(0, 0, 1200, 68, "#103432")
box(32, 18, 32, 32, "#9af1ac", 8)
svg.append('<path d="M38 40l8-16h7l-8 16z M47 45l8-16h6l-8 16z" fill="#143832"/>')
text(80, 42, "泊岸   PIER", 22, "white", 700)
text(248, 42, "运营概览", 17, "#acefc0", 600)
text(1162, 42, "合成样本汇总图   /   2026.10.01 – 10.28", 16, "#c9e9df", 500, "end")
k = stats["kpi"]
box(28, 90, 1144, 101, "#fff", 12)
for i, (key, title, unit) in enumerate(
    [
        ("entries", "进线", ""),
        ("ai_rate", "AI 接待率", "%"),
        ("completion_rate", "报名完整率", "%"),
        ("mean_ms", "平均首响", " ms"),
        ("attendance_rate", "预约到面率", "%"),
        ("handoff_rate", "转人工率", "%"),
        ("hired", "入职", ""),
    ]
):
    x = 47 + i * 164
    text(x, 124, title, 16, "#54706a")
    text(
        x,
        163,
        format(k[key], ",") + unit,
        23,
        "#087d70" if i in (0, 6) else "#143835",
        700,
    )
box(28, 211, 662, 302, "white", 12)
box(710, 211, 462, 302, "white", 12)
text(48, 253, "每日进线与报名", 20, weight=700)
text(731, 253, "招聘漏斗", 20, weight=700)
for i in range(5):
    y = 466 - i * 45
    text(73, y + 4, i * 100, 13, "#718780", 500, "end")
    box(84, y, 578, 1, "#e0eae6")
for col, color, desc, x in [
    ("entries", "#008878", "进线", 470),
    ("completed", "#757ad7", "完成报名", 550),
]:
    box(x, 240, 10, 10, color, 5)
    text(x + 16, 251, desc, 14, "#4b6563")
    pts = " ".join(
        f"{84 + 578 * i / 27:.1f},{466 - d[col] * 0.45:.1f}"
        for i, d in enumerate(stats["trend"])
    )
    svg.append(
        f'<polyline points="{pts}" stroke="{color}" stroke-width="3" stroke-linejoin="round" fill="none"/>'
    )
for i in range(0, 28, 4):
    text(
        84 + 578 * i / 27,
        488,
        stats["trend"][i]["day"][5:],
        13,
        "#718780",
        500,
        "middle",
    )
for i, stage in enumerate(["进线", "完成报名", "有效预约", "到面", "入职"]):
    y = 294 + i * 43
    count = stats["funnel"][i]
    text(731, y, stage)
    box(825, y - 16, 245, 18, "#edf3ef", 5)
    box(
        825,
        y - 16,
        245 * count / k["entries"],
        18,
        ["#087b6e", "#159889", "#39ac95", "#5cc5ac", "#93d9b7"][i],
        5,
    )
    text(1142, y, format(count, ","), 18, "#154139", 600, "end")
svg.append("</g></svg>")
Path("docs/preview.svg").write_text("\n".join(svg))
