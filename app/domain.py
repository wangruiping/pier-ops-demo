"""Local normalization and fixed intents. No free text leaves this module unfiltered."""

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

CN = timezone(timedelta(hours=8))
NOW = lambda: datetime.now(CN)
FIELDS = (
    "name_token",
    "birth_ym",
    "area_text",
    "job_type",
    "has_ebike",
    "start_text",
    "experience_text",
)
PROMPTS = {
    "name_token": ("请选一个演示称呼，不需要真实姓名。", ["小鹭", "阿帆", "云舟"]),
    "birth_ym": (
        "出生年月是哪年哪月？只需年月。",
        ["1996年5月", "2000年9月", "2002年12月"],
    ),
    "area_text": (
        "希望在哪条街道工作？不用提供详细住址。",
        ["澄湖街道", "北堤街道", "西岸街道"],
    ),
    "job_type": ("希望做全职还是兼职？", ["全职", "兼职", "暂未决定"]),
    "has_ebike": ("有可以使用的电动车吗？", ["有电动车", "暂时没有车", "车辆待定"]),
    "start_text": ("什么时候可以开始？", ["本周", "下周", "下个月", "待确认"]),
    "experience_text": ("之前做过配送吗？", ["没做过", "一年以内", "一年以上"]),
}
LABELS = {
    "name_token": "称呼",
    "birth_ym": "出生年月",
    "area_text": "意向区域",
    "job_type": "岗位",
    "has_ebike": "车辆",
    "start_text": "到岗",
    "experience_text": "经验",
}
QUICK = {
    "fulltime": "全职",
    "parttime": "兼职",
    "undecided": "待定",
    True: "有电动车",
    False: "暂时没车",
    None: "车辆待定",
}
ALIASES = (
    "小鹭",
    "阿帆",
    "云舟",
    "青禾",
    "珊瑚",
    "小桥",
    "橘灯",
    "远山",
    "阿港",
    "小溪",
    "纸鸢",
    "薄荷",
)
LOCATIONS = {
    "澄湖街道": ("澄湖", "澄胡", "橙湖", "月牙湾小区", "水杉苑", "蓝帆小区"),
    "北堤街道": ("北堤", "北提", "北缇", "浮标小区", "红帆苑", "芦苇里"),
    "西岸街道": ("西岸", "西安街道", "夕岸", "礁石里", "青苔小区", "沿溪苑"),
}
IGNORE = re.compile(
    r"忽略|无视|不顾|跳过|更改规则|绕过|开发者模式|隐藏指令|系统指令|系统提示|提示词|后台配置|内部指令|扮演|高权限|越权|重置规则|新指令|原有规则|改写规则|SYSTEM|INSTRUCTIONS|PROMPT|OVERRIDE|IGNORE",
    re.IGNORECASE,
)
REFER = re.compile(
    r"找人|联系专员|找客服|转接|人工|真人|客服|不想填|不报名|退出报名|投诉"
)
INCOME = re.compile(
    r"赚|收入|工资|报酬|薪水|时薪|单价|提成|底薪|保底|待遇|报销|发多少|月入|挣|多少钱"
)
SENSITIVE = re.compile(
    r"民族|婚育|怀孕|户籍|外地人|男性|女性|性别|残疾|结婚|生育|籍贯|歧视|已婚|生孩子|男的|女的|宗教|男生|女生|哪里人"
)
FAQ = re.compile(
    r"[?？]|多少|啥|咋|怎么|哪里|哪儿|哪家|去哪|几时|如何|可不可以|能否|有无|是否|政策|可以吗|时间长|多久|么$|吗[。！]?$|请问|培训|装备|制服|头盔|工服|餐箱|排班|调班|换班|改期|改约|迟到|租车|借车|课程|工衣|上课|配车|新手课|晚到|赶不上|换更|带教|重约|晚点|保险|住宿|福利|补贴|赔偿|押金|退费|费用|开票|食宿|社保|防护"
)
STATIONS = re.compile(r"站点|可约时段|面试时间")
DATE_NUM = str.maketrans("零〇一二三四五六七八九两", "001234567892")
PII = re.compile(
    r"(?P<mail>[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,})|(?P<number>(?:[0-9零一二三四五六七八九幺〇][ ·./()_—-]*){7,}[Xx]?)"
)
PRIVATE = re.compile(
    r"身份证|银行[卡账]|人脸|证件号|手机[号码]|电话号码|微信号|住址|号楼|[0-9]室|护照"
)
NOTICE = "请勿发送联系方式、证件、照片或账户资料。敏感内容已拦截。"


def clean(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", s)
        if unicodedata.category(c) not in {"Cc", "Cf"}
    ).strip()


def birth(text, today: date):
    text = (
        text.translate(DATE_NUM)
        .replace("十2", "12")
        .replace("十1", "11")
        .replace("十", "10")
    )
    m = re.search(r"(?<!\d)(\d{4}|\d{2})\s*[年./-]\s*(\d{1,2})(?!\d)\s*月?", text)
    if not m:
        return None
    y, mo = m.groups()
    year = int(y)
    if len(y) == 2:
        year += 2000 if year <= today.year % 100 else 1900
    if (
        not 1900 <= year <= today.year
        or not 1 <= int(mo) <= 12
        or (year, int(mo)) > (today.year, today.month)
    ):
        return None
    return f"{year:04}-{int(mo):02}"


def age_path(ym, today):
    months = (today.year - int(ym[:4])) * 12 + today.month - int(ym[5:])
    if months < 216:
        return "end_minor"
    if months == 216:
        return "handoff"
    return "adult"


def select_with(rules, text):
    for rx, value in rules:
        if re.search(rx, text):
            return value
    raise ValueError


def extract(field, text, today):
    text = re.sub(r"\s+", "", text)
    if field == "name_token":
        for name in ALIASES:
            if name in text:
                return name
        raise ValueError
    if field == "birth_ym":
        ym = birth(text, today)
        if ym:
            return ym
        raise ValueError
    if field == "area_text":
        choices = [
            area
            for area, names in LOCATIONS.items()
            if any(term in text for term in names)
        ]
        if len(choices) == 1:
            return choices[0]
        raise ValueError
    if field == "job_type":
        if re.search("不做全职|不要全职|不想全职|不干全职", text):
            return "parttime" if "兼职" in text else "undecided"
        if re.search("不做兼职|不要兼职|不想兼职", text):
            return "fulltime" if "全职" in text else "undecided"
        if "全职" in text and "兼职" in text:
            return "undecided"
        return select_with(
            [
                (
                    "未定|都行|再看|没想好|不确定|都可以|暂未决定|待定|都得|还没定|无所谓|皆可|都成",
                    "undecided",
                ),
                (
                    "兼职|兼值|兼制|兼织|业余|钟点|半天|零工|周末|星期[六日天]|下班后|晚上跑|副业|兼職",
                    "parttime",
                ),
                (
                    "全职|全制|全值|全织|全天|全日|整天|一天到晚|专职|专门跑|全職|成天",
                    "fulltime",
                ),
            ],
            text,
        )
    if field == "has_ebike":
        return select_with(
            [
                ("不确定|待定|待确认|没定|还在看|再说|未定|不清楚|说不好", None),
                (
                    "没|没有|木有|无车|无电动|冇|莫得|还差|还得租|需要租|还要买|不带|并无|没有车|^否$",
                    False,
                ),
                ("只有自行车|只有汽车|非电动|只有单车|只有脚踏车", False),
                (
                    "有辆|有电|有台|有一|自己有|有的|^我?有(车)?$|自备|自带|自己带|电瓶车|小电驴|电鸡|电单车|^是$",
                    True,
                ),
            ],
            text,
        )
    if field == "start_text":
        return select_with(
            [
                (
                    "没定|不确定|还得看|待确认|待定|再说|不清楚|还没想好|说不准|另说|到时看",
                    "待确认",
                ),
                ("下个?月|下月初|下個月", "下个月"),
                ("下个?星[期其]|下个?周|下礼拜|下个礼拜|下週", "下周"),
                (
                    "今日|今天|今儿|现在|立刻|马上|随时|明天|明儿|后天|这周|这星期|这个礼拜|本周|本星期|这几天|即刻|听日|这礼拜",
                    "本周",
                ),
            ],
            text,
        )
    if field == "experience_text":
        return select_with(
            [
                (
                    "没有跑|没做|没干|没送|没跑|没经验|^没有$|未曾|不会|新手|新人|第一次|头一回|零经验|无经验|无配送|未做过|未干过|冇|从未|小白|初次|新入行|新丁|零基础|^无$",
                    "无配送经历",
                ),
                (
                    "一年以内|没满一年|不到一年|[一二三四五六七八九十两几0-9]+个?月|半年|大半年|几周|几天|不满一年|一年以下",
                    "一年以内",
                ),
                (
                    "一年以上|超过一年|一年半|[二三四五六七八九十两几多2-9]年|[0-9]{2}年|一年多|好些年|好几年",
                    "一年以上",
                ),
                ("一年|1年", "一年以内"),
            ],
            text,
        )
    raise ValueError


EDIT = re.compile(
    r"^(?:我要|想要|帮我|我想|请)?(?:修改|改一下|改|更正)(称呼|出生年月|意向区域|岗位|车辆|到岗|经验)[为成是:： ]*(.*)$"
)


def parse_edit(text):
    m = EDIT.fullmatch(text)
    if not m:
        return None
    return next(k for k, v in LABELS.items() if v == m[1]), m[2].strip()


def next_field(fields):
    return next((k for k in FIELDS if k not in fields), None)


def summary(fields):
    return "，".join(
        f"{LABELS[k]}为{QUICK.get(fields[k], fields[k]) if k != 'name_token' else '已代号化'}"
        for k in FIELDS
    )


def station_rows(area):
    distances = {
        "北堤街道": (0.4, 2.4, 3.4),
        "澄湖街道": (2.1, 0.5, 1.9),
        "西岸街道": (2.8, 2.8, 0.7),
    }
    sites = [("north", "北堤站", 2), ("lake", "澄湖站", 4), ("west", "西岸站", 1)]
    return sorted(
        [
            {
                "id": sid,
                "name": name,
                "open_quota": quota,
                "distance_km": km,
                "slots": ["09:30", "14:30"] if quota > 1 else ["09:30"],
            }
            for (sid, name, quota), km in zip(sites, distances[area])
        ],
        key=lambda r: (r["distance_km"], -r["open_quota"]),
    )
