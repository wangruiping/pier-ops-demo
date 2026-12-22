"""Black-box checks against the local sample, plus independent PostgreSQL validation."""

import asyncio, itertools, json, os, unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import date
from urllib.parse import urlencode
import asyncpg
from app.data import events
from copy import deepcopy

BASE = "http://127.0.0.1:8000/api/v1"


def api(path, user=None, data=None, expected=200, csv=False):
    headers = {"Content-Type": "application/json"}
    if user:
        headers["Authorization"] = "Bearer " + user
    req = Request(
        BASE + path,
        headers=headers,
        data=None if data is None else json.dumps(data).encode(),
    )
    try:
        response = urlopen(req, timeout=20)
    except HTTPError as ex:
        response = ex
    with response:
        status = response.status
        raw = response.read().decode("utf-8-sig")
        assert expected == status, (status, path, raw[:140])
        if csv:
            return raw
        result = json.loads(raw)
        if expected >= 400:
            assert set(result) == {"code", "message"}
        return result


def session(actor):
    return api("/demo/session", data={"actor": actor})["access_token"]


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a, cls.b, cls.lead, cls.read = [
            session(s) for s in ("maker", "checker", "lead", "reader")
        ]

    def test_01_seed(self):
        data = api("/metrics", self.a)
        self.assertEqual(data["events"], sum(1 for _ in events()))
        self.assertGreater(data["events"], 10_000)
        self.assertEqual(data["events"], 35811)
        self.assertEqual(data["funnel"], [7086, 4903, 3069, 2237, 1111])
        print("Events:", data["events"], "KPIs:", data["kpi"])

    def test_02_sql(self):
        queries = [
            {},
            dict(city="云港"),
            dict(channel="社群推荐"),
            dict(station="北堤站"),
            dict(start_date="2026-10-10", end_date="2026-10-13"),
            dict(
                city="枫城",
                station="新浦站",
                channel="线下活动",
                start_date="2026-10-03",
                end_date="2026-10-09",
            ),
            dict(start_date="2026-09-04", end_date="2026-09-05"),
        ]

        async def check():
            conn = await asyncpg.connect(
                host="db",
                user="pier",
                database="pier",
                password=os.environ["PGPASSWORD"],
            )
            try:
                for q in queries:
                    filters = (
                        date.fromisoformat(q.get("start_date", "2026-10-01")),
                        date.fromisoformat(q.get("end_date", "2026-10-28")),
                        q.get("city"),
                        q.get("station"),
                        q.get("channel"),
                    )
                    db = dict(
                        await conn.fetchrow(
                            Path("sql/kpi_check.sql").read_text(), *filters
                        )
                    )
                    web = api("/metrics?" + urlencode(q), self.a)
                    self.assertEqual(db, web["kpi"])
                    self.assertEqual(
                        sum(s["entries"] for s in web["channels"]), db["entries"]
                    )
                    self.assertEqual(
                        sum(s["hired"] for s in web["stations"]), db["hired"]
                    )
                    self.assertEqual(
                        sum(s["entries"] for s in web["trend"]), db["entries"]
                    )
                    self.assertEqual(len(web["concurrency"]["peak"]), 24)
                    if "city" in q:
                        self.assertTrue(
                            all(v["city"] == q["city"] for v in web["stations"])
                        )
                    if "station" in q:
                        self.assertEqual(
                            [v["station"] for v in web["stations"]], [q["station"]]
                        )
                    if "channel" in q:
                        self.assertTrue(
                            all(v["channel"] == q["channel"] for v in web["channels"])
                        )
                    if not db["entries"]:
                        self.assertEqual(web["qa"]["sampled"], 0)
                        self.assertEqual(max(web["concurrency"]["peak"]), 0)
            finally:
                await conn.close()

        asyncio.run(check())
        print("Independent SQL matches 7 scopes × 8 numeric outputs.")

    def test_03_allowlist(self):
        allowed = {
            "events",
            "kpi",
            "entries",
            "ai_rate",
            "completion_rate",
            "mean_ms",
            "p95_ms",
            "attendance_rate",
            "handoff_rate",
            "hired",
            "funnel",
            "channels",
            "stations",
            "trend",
            "concurrency",
            "qa",
            "version",
            "channel",
            "completed",
            "booked",
            "onsite",
            "conversion",
            "station",
            "city",
            "quota",
            "gap",
            "filled_pct",
            "day",
            "ai",
            "capacity",
            "peak",
            "sampled",
            "violations",
            "gaps",
            "topic",
            "count",
        }

        def scan(obj):
            if isinstance(obj, dict):
                self.assertFalse(set(obj) - allowed)
                for v in obj.values():
                    scan(v)
            elif isinstance(obj, list):
                for v in obj:
                    scan(v)
            elif isinstance(obj, str):
                self.assertNotRegex(obj, r"(?<!\d)1[3-9]\d{9}(?!\d)|@")

        opts = api("/options", self.a)
        for c, ch in itertools.product(opts["stations"], opts["channels"]):
            body = api("/metrics?" + urlencode({**c, "channel": ch}), self.read)
            scan(body)
            self.assertEqual(
                set(body),
                {
                    "events",
                    "kpi",
                    "funnel",
                    "channels",
                    "stations",
                    "trend",
                    "concurrency",
                    "qa",
                    "version",
                },
            )
        print(
            "Aggregate-only response allowlist verified for 24 station/channel scopes."
        )

    def test_04_invalid(self):
        for invalid in [
            "?include_detail=1",
            "?city=bad",
            "?city=x&city=y",
            "?start_date=2026-10-29",
            "?channel=",
            "?station=x",
            "?breakdown=x",
        ]:
            api("/metrics" + invalid, self.a, expected=400)
        api("/metrics?end_date=not-a-date", self.read, expected=422)
        api("/metrics", expected=401)
        api("/config", self.read, expected=403)
        api("/metrics/export", self.read, expected=403)

    def test_05_watermark_and_audit(self):
        csv = api("/metrics/export?" + urlencode({"city": "松屿"}), self.a, csv=True)
        row = next(r for r in api("/audit", self.b) if r["action"] == "export")
        self.assertIn(row["detail"]["watermark"], csv)
        self.assertIn("松屿", csv)
        self.assertNotIn("北堤站", csv)

    def test_06_validations(self):
        live = api("/config", self.a)
        body = deepcopy(live["body"])
        for k in ("fields", "nodes"):
            trial = deepcopy(body)
            if k == "fields":
                trial["fields"][0]["model_visible"] = True
            else:
                trial["nodes"][2]["enabled"] = False
            api(
                "/config/draft",
                self.a,
                {"base_id": live["current"], "body": trial},
                422,
            )
        trial = deepcopy(body)
        trial["roles"]["reader"] = "editor"
        api("/config/draft", self.a, {"base_id": live["current"], "body": trial}, 403)

    def test_07_review_rollback(self):
        live = api("/config", self.lead)
        rev = live["current"]
        val = deepcopy(live["body"])
        val["capacity"] += 1
        f = next(x for x in val["fields"] if x["key"] == "job_type")
        f["model_visible"] = False
        payload = {"base_id": rev, "body": val}
        idx = api("/config/draft", self.lead, payload, 201)["id"]

        def path(action, version=idx):
            return "/config/" + str(version) + "/" + action

        self.assertTrue(
            any(d["path"] == "/capacity" for d in api(path("diff"), self.b)["changes"])
        )
        api(path("review"), self.lead, {}, 403)
        api(path("publish"), self.lead, {}, 409)
        api(path("review"), self.b, {})
        self.assertTrue(api(path("publish"), self.lead, {})["mock_received"])
        api(path("publish"), self.lead, {}, 409)
        api("/config/draft", self.lead, payload, 409)
        self.assertEqual(
            api("/metrics", self.a)["concurrency"]["capacity"], val["capacity"]
        )
        cfg = api("/agent/config", self.a)
        self.assertNotIn("roles", cfg)
        for f in cfg["fields"]:
            self.assertEqual(f["forbid_send_to_model"], not f["model_visible"])
        self.assertTrue(
            next(f for f in cfg["fields"] if f["key"] == "job_type")[
                "forbid_send_to_model"
            ]
        )
        back = api(path("rollback", rev), self.a, {}, 201)["id"]
        api(path("publish", back), self.a, {}, 409)
        api(path("review", back), self.b, {})
        self.assertTrue(api(path("publish", back), self.a, {})["mock_received"])
        self.assertEqual(live["body"], api("/config", self.lead)["body"])

    def test_08_openapi(self):
        routes = api("/openapi.json")["paths"]
        self.assertTrue(all(k.startswith("/api/v1/") for k in routes))
        self.assertTrue(
            all(
                "/api/v1/" + k in routes
                for k in [
                    "agent/config",
                    "metrics",
                    "metrics/export",
                    "config/draft",
                    "audit",
                ]
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
