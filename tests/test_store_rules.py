import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["KJD_STORE"] = str(Path(tempfile.mkdtemp()) / "store.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import digest  # noqa: E402
import store  # noqa: E402

NOW = dt.datetime(2026, 1, 5, 17, 0)


def cand(tmp, company="토스", title="Server Developer", url="", level="경력", years=3,
         room="A방", posted_at="2026-01-03 10:00", career=None):
    if career is None:
        career = f"경력 {years}년 이상" if level == "경력" and years else level
    return {"tmp_id": tmp, "company": company, "title": title, "posted_name": f"{company}｜{title}",
            "career": career, "career_level": level, "min_years": years, "employment": "", "deadline": "",
            "location": "", "url": url, "category": "백엔드", "room": room, "posted_at": posted_at}


def job(jid, url="https://a.com/1", level="경력", years=3, status="기본", posted="2026-01-02 09:00",
        removed_at=None):
    j = digest.new_job(cand("x", url=url, level=level, years=years, posted_at=posted), NOW)
    j.update(id=jid, status=status, removed_at=removed_at)
    return j


class RangeTest(unittest.TestCase):
    def test_keeps_only_messages_after_last_scrap_and_not_seen(self):
        room = {"room": "A방", "messages": [
            {"date": "2026-01-01", "time": "13:59", "body": "이전"},
            {"date": "2026-01-01", "time": "14:00", "body": "경계 분 — 처리함"},
            {"date": "2026-01-01", "time": "14:00", "body": "경계 분 — 처음"},
            {"date": "2026-01-05", "time": "16:59", "body": "나중"},
        ]}
        seen = {digest.msg_key("A방", room["messages"][1]): "2026-01-01"}
        bodies = [m["body"] for m in digest.new_messages(room, "2026-01-01 14:00", seen)]
        self.assertEqual(bodies, ["경계 분 — 처음", "나중"])

    def test_first_scrap_starts_one_day_ago_and_never_older_than_three_weeks(self):
        data = store.empty()
        self.assertEqual(digest.room_since(data, "A방", NOW), "2026-01-04 17:00")
        data["rooms"]["A방"] = {"last_scrap_at": "2025-11-01 10:00"}
        self.assertEqual(digest.room_since(data, "A방", NOW), "2025-12-15 17:00")
        data["rooms"]["A방"] = {"last_scrap_at": "2026-01-01 14:00"}
        self.assertEqual(digest.room_since(data, "A방", NOW), "2026-01-01 14:00")


class MergeTest(unittest.TestCase):
    def plan(self, data, candidates, pairs):
        with mock.patch.object(digest, "dedupe_pairs", return_value=(pairs, 0.0)):
            final, _ = digest.plan_merge({}, data, candidates, NOW)
        return [(k, c["tmp_id"], t) for k, c, t in final]

    def test_same_link_merges_without_asking_model(self):
        data = {"jobs": [job("j1", url="https://a.com/1?utm_source=kakao")]}
        plan = self.plan(data, [cand("n0", url="https://a.com/1")], {})
        self.assertEqual(plan, [("existing", "n0", "j1")])

    def test_model_pair_accepted_only_when_career_matches(self):
        data = {"jobs": [job("j1", url="https://a.com/1", years=3)]}
        plan = self.plan(data, [cand("n0", url="https://b.com/9", years=3),
                                cand("n1", url="https://c.com/7", years=5)],
                         {"n0": "j1", "n1": "j1"})
        self.assertEqual(plan, [("existing", "n0", "j1"), ("new", "n1", None)])

    def test_missing_years_on_one_side_does_not_block_and_fills_in(self):
        data = {"jobs": [job("j1", url="https://a.com/1", years=0)]}
        data["jobs"][0]["career"] = "경력"
        plan = self.plan(data, [cand("n0", url="https://b.com/2", years=3, room="B방"),
                                cand("n1", url="https://c.com/3", level="신입", years=0)],
                         {"n0": "j1", "n1": "j1"})
        self.assertEqual(plan, [("existing", "n0", "j1"), ("new", "n1", None)])
        digest.apply_plan(data, [("existing", cand("n0", url="https://b.com/2", years=3, room="B방"), "j1")], NOW)
        self.assertEqual((data["jobs"][0]["career"], data["jobs"][0]["min_years"]), ("경력 3년 이상", 3))

    def test_pair_within_batch_and_chain_into_existing(self):
        data = {"jobs": [job("j1", url="https://a.com/1")]}
        plan = self.plan(data, [cand("n0", url="https://a.com/1"),
                                cand("n1", url="https://b.com/2"),
                                cand("n2", url="https://c.com/3", company="당근"),
                                cand("n3", url="https://d.com/4", company="당근")],
                         {"n1": "n0", "n3": "n2"})
        self.assertEqual(plan, [("existing", "n0", "j1"), ("existing", "n1", "j1"),
                                ("new", "n2", None), ("batch", "n3", "n2")])

    def test_apply_adds_links_and_drops_duplicates_of_removed_jobs(self):
        data = {"jobs": [job("j1", url="https://a.com/1"),
                         job("j2", url="https://z.com/1", removed_at="2026-01-04 10:00")]}
        final = [("existing", cand("n0", url="https://b.com/2", room="B방", posted_at="2026-01-01 08:00"), "j1"),
                 ("existing", cand("n1", url="https://z.com/1"), "j2"),
                 ("new", cand("n2", company="당근", url="https://c.com/3"), None),
                 ("batch", cand("n3", company="당근", url="https://d.com/4", room="B방"), "n2")]
        added, merged, dropped = digest.apply_plan(data, final, NOW)
        self.assertEqual((added, merged, dropped), (1, 2, 1))
        j1 = data["jobs"][0]
        self.assertEqual([l["room"] for l in j1["links"]], ["A방", "B방"])
        self.assertEqual(j1["first_posted_at"], "2026-01-01 08:00")
        self.assertEqual(len(data["jobs"][2]["links"]), 2)

    def test_same_link_from_another_room_records_the_room_once(self):
        data = {"jobs": [job("j1", url="https://a.com/1")]}
        final = [("existing", cand("n0", url="https://a.com/1?utm_source=x", room="B방"), "j1"),
                 ("existing", cand("n1", url="https://a.com/1", room="B방"), "j1")]
        digest.apply_plan(data, final, NOW)
        self.assertEqual([l["room"] for l in data["jobs"][0]["links"]], ["A방", "B방"])


class ExpireTest(unittest.TestCase):
    def test_rules(self):
        data = {"jobs": [
            job("keep", posted="2026-01-04 09:00"),
            job("todelete", status="삭제 예정", posted="2026-01-04 09:00"),
            job("old", posted="2025-12-14 09:00"),
            job("old_applied", status="지원 완료", posted="2025-12-14 09:00"),
            job("tomb_old", removed_at="2025-12-01 09:00"),
            job("applied_tomb_old", status="지원 완료", removed_at="2025-11-01 09:00"),
        ]}
        removed = store.expire(data, NOW)
        by_id = {j["id"]: j for j in data["jobs"]}
        self.assertEqual(removed, 3)
        self.assertIsNone(by_id["keep"]["removed_at"])
        self.assertEqual(by_id["todelete"]["removed_reason"], "삭제 예정")
        self.assertEqual(by_id["old"]["removed_reason"], "게시 3주 경과")
        self.assertEqual(by_id["old_applied"]["status"], "지원 완료")
        self.assertIsNotNone(by_id["old_applied"]["removed_at"])
        self.assertNotIn("tomb_old", by_id)
        self.assertIn("applied_tomb_old", by_id)

    def test_set_status_tracks_applied_date(self):
        data = {"jobs": [job("j1")]}
        store.set_status(data, "j1", "지원 완료", NOW)
        self.assertEqual(data["jobs"][0]["applied_at"], "2026-01-05 17:00")
        store.set_status(data, "j1", "보류", NOW)
        self.assertIsNone(data["jobs"][0]["applied_at"])
        with self.assertRaises(ValueError):
            store.set_status(data, "j1", "아무거나", NOW)
        with self.assertRaises(KeyError):
            store.set_status(data, "없음", "보류", NOW)

    def test_locked_saves_only_when_block_succeeds(self):
        with store.locked() as data:
            data["rooms"]["A방"] = {"last_scrap_at": "2026-01-05 17:00"}
        with self.assertRaises(RuntimeError):
            with store.locked() as data:
                data["rooms"]["A방"] = {"last_scrap_at": "망가짐"}
                raise RuntimeError("중간 실패")
        self.assertEqual(store.read()["rooms"]["A방"]["last_scrap_at"], "2026-01-05 17:00")


if __name__ == "__main__":
    unittest.main()
