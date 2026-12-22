"""Black-box contract checks, using real HTTP and synthetic examples only."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import json, unittest, urllib.request, urllib.error
from uuid import UUID, uuid4
import threading, asyncpg

HOST = "http://127.0.0.1:8000"
ROOT = "/api/v1/agent/sessions"
STEPS = ["2001 年 5 月", "杉湾街道", "兼职", "待确认", "下周", "做过半年以上", "办理中"]


def request(path, method="GET", body=None, auth=None, version=None, key=None):
    h = {"Content-Type": "application/json"}
    if auth:
        h["Authorization"] = "Bearer " + auth
    if version is not None:
        h["If-Match"] = str(version)
        h["Idempotency-Key"] = str(key or uuid4())
    data = json.dumps(body).encode() if body is not None else None
    query = urllib.request.Request(HOST + path, method=method, headers=h, data=data)
    try:
        with urllib.request.urlopen(query, timeout=12) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as ex:
        with ex:
            obj = json.load(ex)
        assert set(obj) == {"code", "message"}
        return ex.code, obj


async def backend(sid):
    db = await asyncpg.connect(host="db", user="sample", database="sample")
    try:
        payload = await db.fetchval(
            "select payload from sample where sid=$1", UUID(sid)
        )
        return json.loads(payload) if payload else None
    finally:
        await db.close()


def consent():
    return dict(
        accepted=True,
        source_channel="event",
        consent_version="SG-1.0",
        consent_at=datetime.now(timezone.utc).isoformat(),
    )


class Session:
    def __init__(self):
        status, self.first = request(ROOT, "POST", consent())
        assert status == 201
        self.sid = self.first["session_id"]
        self.token = self.first["session_token"]
        self.path = ROOT + "/" + self.sid

    def get(self, sub=""):
        return request(self.path + sub, auth=self.token)

    def msg(self, index, answer=None, key=None):
        return request(
            self.path + "/messages",
            "POST",
            {"text": answer if answer else STEPS[index]},
            self.token,
            index,
            key,
        )

    def fill(self):
        for i in range(7):
            code, data = self.msg(i)
            assert code == 200 and data["progress"]["done"] == i + 1
        return data

    def change(self, v, sub, body, key=None):
        return request(
            self.path + sub,
            "PATCH" if sub == "/profile" else "POST",
            body,
            self.token,
            v,
            key,
        )

    def drop(self, ok=True):
        return request(self.path, "DELETE", {"confirm": ok}, self.token)


class Tests(unittest.TestCase):
    def make(self):
        s = Session()
        self.addCleanup(s.drop)
        return s

    def test_01_notice(self):
        for k, v, code in [
            ("accepted", False, 403),
            ("accepted", "true", 422),
            ("consent_version", "early", 409),
            ("source_channel", "arbitrary", 422),
            (
                "consent_at",
                (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
                422,
            ),
        ]:
            self.assertEqual(request(ROOT, "POST", {**consent(), k: v})[0], code)
        s = self.make()
        f = s.first["candidate"]
        self.assertEqual(f["source_channel"], "event")
        self.assertEqual(f["consent_version"], "SG-1.0")
        self.assertEqual(
            datetime.fromisoformat(f["retention_until"])
            - datetime.fromisoformat(f["created_at"]),
            timedelta(hours=24),
        )
        self.assertTrue(f["phone_token"].startswith("demo-"))

    def test_02_session(self):
        s = self.make()
        b = self.make()
        self.assertEqual(request(s.path, auth=b.token)[0], 401)
        self.assertEqual(request(s.path)[0], 401)
        for text in ["outside catalogue", "X" * 56, "not permitted"]:
            c, obj = s.msg(0, text)
            self.assertEqual(c, 422)
            self.assertNotIn(text, json.dumps(obj))
        self.assertEqual(s.get()[1]["history"], [])
        self.assertEqual(
            s.change(0, "/bookings", dict(station_id="s2", slot_start="x"))[0], 409
        )

    def test_03_lost_receipt(self):
        s = self.make()
        tag = uuid4()
        s.msg(0, key=tag)
        code, res = s.msg(0, key=tag)
        self.assertEqual((code, res["revision"], len(res["history"])), (200, 1, 1))
        self.assertEqual(s.msg(0, "1998 年 8 月", tag)[1]["code"], "REUSED")
        self.assertEqual(s.msg(0)[1]["code"], "STALE")
        self.assertEqual(s.msg(1)[1]["revision"], 2)
        self.assertEqual(s.msg(0, key=tag)[1]["revision"], 2)
        self.assertEqual(s.get()[1]["progress"]["done"], 2)

    def test_04_same_action_in_parallel(self):
        s = self.make()
        tag = uuid4()
        gate = threading.Barrier(14)

        def run(i):
            gate.wait(timeout=12)
            return s.msg(0, key=tag)

        with ThreadPoolExecutor(14) as t:
            r = list(t.map(run, range(14)))
        self.assertEqual([x[0] for x in r], [200] * 14)
        d = asyncio.run(backend(s.sid))
        self.assertEqual((d["revision"], len(d["history"]), len(d["seen"])), (1, 1, 1))
        self.assertEqual(
            [row["event"]["kind"] for row in d["journal"]],
            ["candidate.created", "candidate.updated"],
        )

    def test_05_two_tabs(self):
        s = self.make()
        bar = threading.Barrier(2)

        def run(v):
            bar.wait(timeout=10)
            return s.msg(0, v)[0]

        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(run, ["1998 年 8 月", "2001 年 5 月"]))
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(s.get()[1]["progress"]["done"], 1)

    def test_06_book_and_cancel(self):
        s = self.make()
        last = s.fill()
        self.assertIn("show_stations", last["actions"])
        self.assertIsNone(last["candidate"]["has_ebike"])
        self.assertEqual(last["candidate"]["status"], "complete")
        self.assertEqual(last["stations"][0]["name"], "杉湾东站")
        source = last["stations"][0]
        dest = last["stations"][1]
        a = dict(station_id=source["id"], slot_start=source["slots"][0])
        tag = uuid4()
        ok, resp = s.change(7, "/bookings", a, tag)
        self.assertEqual(ok, 200)
        old = resp["booking"]["id"]
        self.assertEqual(s.change(7, "/bookings", a, tag)[1]["booking"]["id"], old)
        self.assertEqual(
            s.change(8, "/bookings", {**a, "replace_id": old, "slot_start": "unknown"})[
                0
            ],
            409,
        )
        self.assertEqual(s.get()[1]["booking"]["id"], old)
        c, new = s.change(
            8,
            "/bookings",
            dict(station_id=dest["id"], slot_start=dest["slots"][1], replace_id=old),
        )
        self.assertEqual(c, 200)
        self.assertNotEqual(new["booking"]["id"], old)
        self.assertEqual(s.change(9, "/cancel", {"booking_id": old})[0], 409)
        self.assertIsNone(
            s.change(9, "/cancel", {"booking_id": new["booking"]["id"]})[1]["booking"]
        )
        data = asyncio.run(backend(s.sid))
        self.assertEqual(
            [r["event"]["kind"] for r in data["journal"]][-5:],
            [
                "candidate.completed",
                "booking.created",
                "booking.cancelled",
                "booking.created",
                "booking.cancelled",
            ],
        )

    def test_07_rights(self):
        s = self.make()
        s.fill()
        self.assertEqual(
            s.change(7, "/profile", dict(field="job_type", value="全职"))[1][
                "candidate"
            ]["job_type"],
            "fulltime",
        )
        self.assertIn("handoff", s.change(8, "/handoff", {})[1]["actions"])
        c, d = s.get("/copy")
        self.assertEqual(c, 200)
        self.assertNotIn("token", json.dumps(d))
        self.assertEqual(d["answers"]["job_type"], "全职")
        self.assertEqual(s.drop(False)[0], 422)
        self.assertEqual(s.drop()[1], dict(deleted=True))
        self.assertIsNone(asyncio.run(backend(s.sid)))
        self.assertEqual(s.get()[0], 401)

    def test_08_stop(self):
        for fill in (False, True):
            s = self.make()
            if fill:
                s.fill()
                d = s.change(
                    7, "/profile", dict(field="birth_ym", value="2014 年 6 月")
                )[1]
            else:
                d = s.msg(0, "2014 年 6 月")[1]
            self.assertEqual(d["actions"], ["end_minor"])
            for k in ["quick_replies", "history", "stations"]:
                self.assertEqual(d[k], [])
            self.assertEqual(s.msg(d["revision"], STEPS[0])[0], 409)

    def test_09_policies(self):
        s = self.make()
        opts = request("/api/v1/options")[1]
        for i, q in enumerate(opts["policy"]):
            c, d = s.msg(i, q)
            self.assertEqual(c, 200)
            self.assertIn("演示须知", d["history"][-1]["source"])
            self.assertEqual(d["progress"]["done"], 0)
        self.assertEqual(len(opts["choices"]), 7)

    def test_10_contract(self):
        doc = request("/api/v1/openapi.json")[1]
        for method, suffix in [
            ("post", ""),
            ("get", "/{sid}"),
            ("post", "/{sid}/messages"),
            ("patch", "/{sid}/profile"),
            ("post", "/{sid}/bookings"),
            ("post", "/{sid}/cancel"),
            ("delete", "/{sid}"),
            ("get", "/{sid}/copy"),
        ]:
            op = doc["paths"][ROOT + suffix][method]
            if suffix:
                self.assertIn("security", op)
        snap = doc["components"]["schemas"]["Snapshot"]
        self.assertTrue(
            set(snap["required"])
            >= {
                "reply",
                "quick_replies",
                "actions",
                "progress",
                "candidate",
                "stations",
                "booking",
            }
        )

    def test_11_schema(self):
        spec = request("/api/v1/openapi.json")[1]
        fields = spec["components"]["schemas"]["Candidate"]["required"]
        self.assertEqual(set(fields), set(self.make().first["candidate"]))
        self.assertEqual(
            set(fields),
            set(
                "id name_token phone_token birth_ym area_text job_type has_ebike start_text experience_text health_cert source_channel station_id status consent_version consent_at retention_until created_at updated_at".split()
            ),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
