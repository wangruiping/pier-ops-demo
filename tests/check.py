"""Black-box HTTP and database tests against an isolated, unguessable demo partition."""

import asyncio
import concurrent.futures
import io
import itertools
import json
import os
import secrets
import threading
import time
import unittest
import zipfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import asyncpg
from fastapi import HTTPException

from app.domain import FLOW, ensure_transition
from app.sheet import MIME, NS

URL = "http://127.0.0.1:8000/api/v1"


def request(
    path, token="", data=None, method=None, expected=200, csv=False, xlsx=False
):
    headers = {
        "Content-Type": MIME if xlsx else "text/csv" if csv else "application/json"
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None and not (csv or xlsx):
        data = json.dumps(data, ensure_ascii=False).encode()
    try:
        r = urlopen(Request(URL + path, data, headers, method=method), timeout=40)
    except HTTPError as e:
        r = e
    with r:
        value = json.loads(r.read())
        status = r.status
        if "vault" in path:
            assert r.headers.get("Cache-Control") == "no-store"
        if expected is not None:
            assert status == expected, (path, status, value)
        if status >= 400:
            assert set(value) == {"code", "message"}
        if expected is None:
            return status, value
        return value


def login(space, actor="operator"):
    return request("/demo/session", data={"space": space, "actor": actor})[
        "access_token"
    ]


def space():
    return "test_" + secrets.token_hex(6)


def seed(n, style="round_robin"):
    k = space()
    token = login(k)
    request(
        "/leads/import", token, {"serials": list(range(1, n + 1)), "assignment": style}
    )
    return k, token, request("/candidates", token)


async def query(q, *args):
    c = await asyncpg.connect(
        host="db", database="pier", user="pier", password=os.environ["PGPASSWORD"]
    )
    try:
        return [dict(r) for r in await c.fetch(q, *args)]
    finally:
        await c.close()


class Checks(unittest.TestCase):
    def test_01_import(self):
        k = space()
        t = login(k)
        rows = (
            "demo_serial\r\n"
            + "".join(str(i) + "\r\n" for i in [*range(1, 91), *range(1, 11)])
        ).encode()
        r = request("/leads/csv", t, rows, csv=True)
        self.assertEqual((r["rows"], r["added"], r["duplicate"]), (100, 90, 10))
        total = request("/candidates", t)
        self.assertEqual(
            [
                sum(row["assignee"].endswith("0" + str(i)) for row in total)
                for i in range(1, 4)
            ],
            [30, 30, 30],
        )
        self.assertEqual(request("/leads/csv", t, rows, csv=True)["added"], 0)
        request(
            "/leads/csv", t, b"phone\nnot-allowed-in-this-demo", expected=422, csv=True
        )
        request("/leads/import", t, {"serials": [96, 10001]}, expected=422)
        self.assertEqual(len(request("/candidates", t)), 90)
        k2, t2, people = seed(7, "area")
        self.assertEqual([p["assignee"][-1] for p in people], list("1231231"))
        request(
            "/leads/import",
            t2,
            {"serials": [8, 9], "assignment": "station", "station_id": "north"},
        )
        self.assertTrue(
            all(
                x["station_id"] == "north" and x["assignee"].endswith("01")
                for x in request("/candidates", t2)[-2:]
            )
        )
        print("Import 100 -> 90 unique, 10 duplicates, pool 30/30/30. Replay +0.")

    def test_02_all_pairs(self):
        allowed = set()
        for a, b in [
            ("new", "collecting handoff"),
            ("collecting", "complete handoff"),
            ("complete", "booked handoff"),
            ("booked", "interviewed complete handoff"),
            ("interviewed", "hired rejected handoff"),
            ("handoff", "complete collecting rejected"),
        ]:
            allowed.update((a, x) for x in b.split())
        for a, b in itertools.product(
            [
                "new",
                "collecting",
                "complete",
                "booked",
                "interviewed",
                "hired",
                "rejected",
                "handoff",
            ],
            repeat=2,
        ):
            if (a, b) in allowed:
                ensure_transition(a, b, "合成原因")
            else:
                with self.assertRaises(HTTPException):
                    ensure_transition(a, b, "合成原因")
        self.assertEqual(len(FLOW), 8)
        print("64 transitions checked, 15 allowed and 49 refused.")

    def test_03_parallel(self):
        k, t, people = seed(50)
        target = request("/stations", t)[0]
        self.assertEqual((target["id"], target["open_quota"]), ("north", 5))
        values = {"station_id": "north", "slot_start": target["slots"][0]["slot_start"]}
        ready = threading.Barrier(50)

        def claim(person):
            ready.wait(timeout=30)
            return request(
                "/bookings", t, {**values, "candidate_id": person["id"]}, expected=None
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
            out = list(executor.map(claim, people))
        self.assertEqual(sum(x == 200 for x, _ in out), 5)
        self.assertEqual(sum(x == 409 for x, _ in out), 45)
        rows = asyncio.run(
            query(
                """SELECT a.open_quota,(SELECT sum(reserved) FROM slots WHERE space=$1 AND station_id='north') AS used,
        (SELECT count(DISTINCT candidate_id) FROM interviews WHERE space=$1 AND status='booked') AS won
        FROM stations a WHERE space=$1 AND id='north'""",
                k,
            )
        )
        self.assertEqual(rows, [dict(open_quota=0, used=5, won=5)])
        self.assertEqual(
            sum(p["status"] == "booked" for p in request("/candidates", t)), 5
        )
        self.assertEqual(request("/events", t)["total"], 60)
        print(
            "50 simultaneous attempts -> 5 booked, 45 conflicts. SQL remaining 0, reserved 5, unique winners 5."
        )

    def test_04_same_person_and_changes(self):
        k, t, people = seed(2)
        p = people[0]
        north, lake, west = request("/stations", t)
        payload = dict(
            candidate_id=p["id"],
            station_id="north",
            slot_start=north["slots"][0]["slot_start"],
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as e:
            out = list(
                e.map(
                    lambda i: request("/bookings", t, payload, expected=None), range(6)
                )
            )
        self.assertEqual(sorted(a for a, _ in out), [200] + [409] * 5)
        booking = next(b for a, b in out if a == 200)
        fail = {
            **payload,
            "previous_booking": booking["id"],
            "slot_start": "2027-01-01T03:02:00Z",
            "station_id": "lake",
        }
        request("/bookings", t, fail, expected=409)
        self.assertEqual(request("/bookings", t), [booking])
        oldsites = request("/stations", t)
        self.assertEqual([a["open_quota"] for a in oldsites], [4, 14, 9])
        moved = request(
            "/bookings", t, {**fail, "slot_start": lake["slots"][1]["slot_start"]}
        )
        request("/bookings/" + booking["id"] + "/cancel", t, {}, expected=409)
        self.assertEqual([a["open_quota"] for a in request("/stations", t)], [5, 13, 9])
        request("/bookings/" + moved["id"] + "/cancel", t, {})
        self.assertEqual([a["open_quota"] for a in request("/stations", t)], [5, 14, 9])
        request("/bookings/" + moved["id"] + "/cancel", t, {}, expected=409)
        print(
            "Repeat attempts 6 -> 1. Failed move preserved original. Successful move and cancellation restored quota."
        )

    def test_05_permissions_and_audit(self):
        k, t, people = seed(3)
        m = login(k, "manager")
        view = login(k, "viewer")
        other = login(space())
        p = people[1]
        path = "/candidates/" + p["id"]
        self.assertNotIn("000-0000-", json.dumps(people))
        self.assertIn("****", p["phone_mask"])
        request(path, expected=401)
        request(path, other, expected=404)
        reveal = {"token": p["phone_token"], "reason": "预约确认"}
        request("/vault/detokenize", view, reveal, expected=403)
        request("/vault/detokenize", t, {**reveal, "reason": "  "}, expected=422)
        request("/vault/detokenize", t, {"token": p["phone_token"]}, expected=422)
        self.assertTrue(request("/vault/detokenize", t, reveal)["display_once"])
        orig = {
            x: p[x]
            for x in "start_text job_type experience_text health_cert area_text has_ebike birth_ym".split()
        }
        request(path, view, {**orig, "start_text": "本周"}, "PUT", 403)
        request(path, t, {**orig, "start_text": "本周"}, "PUT")
        request(path + "/transition", m, {"status": "hired"}, expected=409)
        request(path + "/transition", t, {"status": "handoff", "reason": "模拟联系"})
        request(
            path + "/transition",
            t,
            {"status": "rejected", "reason": "合成演示"},
            expected=403,
        )
        request(
            path + "/transition",
            m,
            {"status": "rejected", "reason": "   "},
            expected=422,
        )
        request(
            path + "/transition", m, {"status": "rejected", "reason": "演示流程结束"}
        )
        changed = request(path, t)
        self.assertEqual(
            [h["category"] for h in changed["history"]],
            ["transition", "transition", "edit", "vault"],
        )
        self.assertNotIn("000-0000-", json.dumps(changed))
        print(
            "Mask, access control, rejection reason, field audit and cross-partition isolation passed."
        )

    def test_06_hooks(self):
        k, t, people = seed(2)
        request("/demo/receive", data={"event": "dummy"}, expected=401)
        request("/demo/test-delivery?fail_once=true", t, {})
        self.assertEqual(
            request("/events", t), {"total": 2, "attempts": 1, "sent": 0, "received": 0}
        )
        queued = asyncio.run(
            query(
                "SELECT last_status,next_attempt IS NOT NULL AS waiting FROM outbox WHERE space=$1 ORDER BY seq LIMIT 1",
                k,
            )
        )
        self.assertEqual(queued, [dict(last_status=503, waiting=True)])
        time.sleep(1.1)
        request("/demo/test-delivery", t, {})
        expected = {"total": 2, "attempts": 3, "sent": 2, "received": 2}
        self.assertEqual(request("/events", t), expected)
        self.assertEqual(
            request("/demo/test-delivery?replay=true", t, {})["status"], 200
        )
        self.assertEqual(request("/events", t), expected)
        print(
            "Signed loopback HTTP. One scheduled failure, two events, three tries, two effects after duplicate delivery."
        )

    def test_07_quotas_and_schemas(self):
        k, t, people = seed(2)
        m = login(k, "manager")
        request("/stations/north", t, {"capacity": 3}, "PUT", 403)
        request("/stations/north", m, {"capacity": 2}, "PUT")
        data = request("/stations", t)[0]
        self.assertEqual(data["open_quota"], 2)
        b = request(
            "/bookings",
            t,
            dict(
                candidate_id=people[0]["id"],
                station_id="north",
                slot_start=data["slots"][0]["slot_start"],
            ),
        )
        request("/stations/north", m, {"capacity": 0}, "PUT", 409)
        path = "/candidates/" + people[0]["id"] + "/transition"
        request(path, t, {"status": "interviewed", "booking_id": b["id"]})
        request(path, m, {"status": "hired"})
        self.assertEqual(request("/bookings", t)[0]["status"], "done")
        kinds = asyncio.run(
            query(
                "SELECT message::jsonb->>'event' AS event FROM outbox WHERE space=$1 ORDER BY seq",
                k,
            )
        )
        self.assertEqual(
            [x["event"] for x in kinds],
            ["candidate.created"] * 2
            + [
                "candidate.updated",
                "booking.created",
                "candidate.updated",
                "candidate.updated",
            ],
        )
        fields = set(
            "id name_token phone_token birth_ym area_text job_type has_ebike start_text experience_text health_cert source_channel station_id status consent_version consent_at retention_until created_at updated_at".split()
        )
        self.assertTrue(fields.issubset(people[0]))
        self.assertTrue(set("id name lat lng open_quota".split()).issubset(data))
        self.assertEqual(
            set(b), set("id candidate_id station_id slot_start status".split())
        )
        spec = request("/openapi.json")
        self.assertIn("/api/v1/vault/detokenize", spec["paths"])
        self.assertTrue(
            fields.issubset(spec["components"]["schemas"]["Candidate"]["properties"])
        )
        self.assertIn("slots", spec["components"]["schemas"]["Station"]["properties"])
        self.assertEqual(
            spec["paths"]["/api/v1/candidates"]["get"]["security"], [{"HTTPBearer": []}]
        )
        print(
            "Quota reduction guard, manual completion and events passed. OpenAPI and field checks passed."
        )

    def test_08_sheet_fixture(self):
        k = space()
        t = login(k)
        rows = [*range(101, 191), *range(101, 111)]

        def package(inject=""):
            # Focused XML fixture with the standard Excel shared-string header.
            package = io.BytesIO()
            root = NS[1:-1]
            contents = "".join(
                f'<row r="{i}"><c r="A{i}"><v>{x}</v></c></row>'
                for i, x in enumerate(rows, 2)
            )
            with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(
                    "xl/sharedStrings.xml",
                    f'<sst xmlns="{root}"><si><t>demo_serial</t></si></sst>',
                )
                z.writestr(
                    "xl/worksheets/sheet1.xml",
                    f'<worksheet xmlns="{root}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>{inject}</row>{contents}</sheetData></worksheet>',
                )
            return package.getvalue()

        for faulty in (
            b"bad",
            package('<c r="B1"><v>9</v></c>'),
            package("<f>2+2</f>"),
        ):
            request("/leads/xlsx", t, faulty, xlsx=True, expected=422)
        r = request("/leads/xlsx", t, package(), xlsx=True)
        self.assertEqual((r["rows"], r["added"], r["duplicate"]), (100, 90, 10))
        print(
            "XLSX subset: 100 -> 90 unique, rejected bad ZIP, unexpected columns and formulas."
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
