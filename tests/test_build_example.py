import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import build_example  # noqa: E402


def sample():
    def job(jid, room):
        return {"id": jid, "status": "기본", "removed_at": None, "links": [{"url": "https://a.com", "room": room}]}
    return {
        "jobs": [job("j1", "비밀방X"), job("j2", "비밀방Y"), job("j3", "비밀방X")],
        "last_run": {"at": "2026-01-05 17:00", "rooms": [{"room": "비밀방X"}, {"room": "비밀방Y"}],
                     "notes": ["비밀방X: 읽기 실패"]},
    }


class BuildExampleTest(unittest.TestCase):
    def test_room_names_do_not_leak_into_page(self):
        page = build_example.build(sample())
        self.assertNotIn("비밀방X", page)
        self.assertNotIn("비밀방Y", page)
        self.assertIn("공고방 A", page)
        self.assertIn("window.KJD_EXAMPLE", page)

    def test_demo_statuses_fill_every_status(self):
        data = sample()
        data["jobs"] += [dict(data["jobs"][0], id=f"x{i}") for i in range(3)]
        page = build_example.build(data, demo=True)
        example = json.loads(page.split("window.KJD_EXAMPLE = ", 1)[1].split(";</script>", 1)[0])
        statuses = [j["status"] for j in example["jobs"]]
        self.assertEqual(statuses.count("지원 완료"), 2)
        self.assertEqual(statuses.count("보류"), 2)
        self.assertEqual(statuses.count("삭제 예정"), 1)


if __name__ == "__main__":
    unittest.main()
