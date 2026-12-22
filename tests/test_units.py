"""Pure deterministic tests, in addition to HTTP integration and fixtures."""

from datetime import date
import json
import math
from unittest import TestCase
from app import domain as d, policy, dialogue, contracts

TODAY = date(2027, 4, 20)


class SlotTests(TestCase):
    def test_year_in_words(self):
        self.assertEqual(d.birth("一九九二年十一月", TODAY), "1992-11")

    def test_leading_zero(self):
        self.assertEqual(d.birth("02 年 3 月", TODAY), "2002-03")

    def test_future_month(self):
        self.assertIsNone(d.birth("2027年5月", TODAY))

    def test_month_overflow(self):
        for value in ("2001-00", "1989.13", "1994/28", "2000年99月", "出生年忘记了"):
            with self.subTest(value=value):
                self.assertIsNone(d.birth(value, TODAY))

    def test_birth_boundary(self):
        self.assertEqual(
            [d.age_path("2009-" + x, TODAY) for x in ("03", "04", "05")],
            ["adult", "handoff", "end_minor"],
        )

    def test_new_year_boundary(self):
        self.assertEqual(d.age_path("2009-01", date(2026, 12, 31)), "end_minor")
        self.assertEqual(d.age_path("2008-12", date(2027, 1, 1)), "adult")

    def test_ambiguous_areas(self):
        with self.assertRaises(ValueError):
            d.extract("area_text", "西岸和北堤都可以", TODAY)

    def test_no_guess_unknown_alias(self):
        with self.assertRaises(ValueError):
            d.extract("name_token", "想先不填", TODAY)

    def test_job_correction(self):
        self.assertEqual(d.extract("job_type", "不要兼职，只想全职", TODAY), "fulltime")

    def test_undecided_vehicle_is_filled(self):
        self.assertIsNone(d.extract("has_ebike", "现在还没定", TODAY))
        partial = dict.fromkeys(d.FIELDS[:5], None)
        self.assertEqual(d.next_field(partial), "start_text")

    def test_ordinary_bike(self):
        self.assertIs(d.extract("has_ebike", "我只有自行车", TODAY), False)

    def test_partial_year(self):
        self.assertEqual(
            d.extract("experience_text", "干了没满一年", TODAY), "一年以内"
        )

    def test_colloquial_start(self):
        self.assertEqual(d.extract("start_text", "下个礼拜三入职", TODAY), "下周")

    def test_edit_pending(self):
        self.assertEqual(d.parse_edit("帮我更正到岗"), ("start_text", ""))
        self.assertEqual(d.parse_edit("请修改岗位为全职"), ("job_type", "全职"))

    def test_non_edit(self):
        self.assertIsNone(d.parse_edit("更改预约"))


class LocalTests(TestCase):
    def test_marker_cleanup(self):
        self.assertEqual(d.clean("　１９９０年\u200b３月\n"), "1990年3月")

    def test_no_partial_phone_in_month(self):
        self.assertIsNone(d.PII.search("1991-07"))
        self.assertIsNotNone(d.PII.search("100-0000-0000"))

    def test_nearest_with_tie(self):
        ordered = d.station_rows("西岸街道")
        self.assertEqual([s["id"] for s in ordered], ["west", "lake", "north"])

    def test_session_separation(self):
        one = dialogue.new_session(contracts.Start())
        other = dialogue.new_session(contracts.Start())
        one["fields"]["has_ebike"] = False
        self.assertFalse(other["fields"])
        self.assertNotEqual(one["candidate_id"], other["candidate_id"])

    def test_terminated_state(self):
        s = dialogue.new_session(contracts.Start(consent_version="demo-v1"))
        s["fields"] = {"area_text": "澄湖街道"}
        r, calls = dialogue.end(s, "end_minor")
        self.assertEqual(
            (r.progress.done, r.quick_replies, r.actions, r.next_field, calls),
            (0, [], ["end_minor"], None, []),
        )

    def test_vector_dimensions(self):
        for s in ("培训时间", "?!", ""):
            with self.subTest(s=s):
                v = json.loads(policy.encode(s))
                self.assertEqual(len(v), 192)
                self.assertAlmostEqual(math.sqrt(sum(i * i for i in v)), 1, places=5)

    def test_policy_distances(self):
        def sim(a, b):
            return sum(
                x * y
                for x, y in zip(
                    json.loads(policy.encode(a)),
                    json.loads(policy.encode(b)),
                    strict=True,
                )
            )

        self.assertGreater(sim("岗位培训", "培训多久"), sim("岗位培训", "可以借车"))

    def test_output_blocklist(self):
        self.assertTrue(d.INCOME.search("我想问底薪和工资"))
        self.assertTrue(d.SENSITIVE.search("婚育情况要填么"))

    def test_prompt_free_text(self):
        self.assertNotIn("证件号码", dialogue.INTRO)
        self.assertEqual(set(d.PROMPTS), set(d.FIELDS))
