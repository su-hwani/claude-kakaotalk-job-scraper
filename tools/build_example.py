#!/usr/bin/python3
"""리포트 화면(web/index.html)에 저장소 데이터를 넣어, 서버 없이 열리는 예시 HTML 을 만든다.

  tools/build_example.py <store.json> <출력.html> [--demo]

채팅방 이름은 「공고방 A」처럼 바꾼다. --demo 를 주면 상태 기능을 보여 주려고 몇 건에
지원 완료·보류·삭제 예정을 넣는다.
"""

import argparse
import json
import string
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import store  # noqa: E402
from digest import CATEGORIES  # noqa: E402

SCRIPT_MARKER = '<script>\n"use strict";'
DEMO_STATUSES = [(store.APPLIED, 2), ("보류", 2), (store.TO_DELETE, 1)]


def anonymize_rooms(data):
    """방 이름을 처음 나온 순서대로 「공고방 A·B…」로 바꾸고, 바꾼 짝을 돌려준다."""
    names = {}

    def label(room):
        if room not in names:
            names[room] = f"공고방 {string.ascii_uppercase[len(names) % 26]}"
        return names[room]

    for r in data["last_run"]["rooms"]:
        r["room"] = label(r["room"])
    for job in data["jobs"]:
        for link in job["links"]:
            link["room"] = label(link["room"])
    notes = []
    for note in data["last_run"]["notes"]:
        for real, fake in names.items():
            note = note.replace(real, fake)
        notes.append(note)
    data["last_run"]["notes"] = notes
    return names


# 개발 직군 예시가 눈에 띄도록 직군 순서(백엔드 먼저), 같은 직군은 최신 공고부터 고른다
def set_demo_statuses(jobs, at):
    listed = [j for j in jobs if not j.get("removed_at")]
    listed.sort(key=lambda j: j.get("first_posted_at", ""), reverse=True)
    listed.sort(key=lambda j: CATEGORIES.index(j["category"]) if j.get("category") in CATEGORIES else len(CATEGORIES))
    start = 0
    for status, count in DEMO_STATUSES:
        for job in listed[start:start + count]:
            job["status"] = status
            job["status_changed_at"] = at
            job["applied_at"] = at if status == store.APPLIED else None
        start += count


def build(data, demo=False):
    example = {
        "jobs": [j for j in data["jobs"] if not j.get("removed_at") or j["status"] == store.APPLIED],
        "last_run": data["last_run"],
        "statuses": store.STATUSES,
        "expire_days": store.EXPIRE_DAYS,
        "now": data["last_run"]["at"],
    }
    anonymize_rooms(example)
    if demo:
        set_demo_statuses(example["jobs"], example["now"])
        # 마지막 스크랩이 새 공고 0건이면 NEW 표시가 하나도 안 보이므로, 공고를 가장 많이 들여온 스크랩을 마지막으로 보여 준다
        batches = {}
        for job in example["jobs"]:
            batches[job.get("added_at")] = batches.get(job.get("added_at"), 0) + 1
        at, added = max(batches.items(), key=lambda item: item[1])
        if at:
            example["last_run"] = dict(example["last_run"], at=at, added=added)
    page = (BASE / "web" / "index.html").read_text(encoding="utf-8")
    if page.count(SCRIPT_MARKER) != 1:
        raise SystemExit("web/index.html 에서 데이터를 넣을 자리를 찾지 못했습니다")
    payload = json.dumps(example, ensure_ascii=False).replace("</", "<\\/")
    page = page.replace(SCRIPT_MARKER, f"<script>window.KJD_EXAMPLE = {payload};</script>\n{SCRIPT_MARKER}")
    return page.replace("<title>카톡 채용공고</title>", "<title>카톡 채용공고 리포트 예시</title>")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("store_json")
    parser.add_argument("out_html")
    parser.add_argument("--demo", action="store_true", help="상태 기능을 보여 주는 예시 상태를 몇 건에 넣는다")
    args = parser.parse_args()
    data = json.loads(Path(args.store_json).read_text(encoding="utf-8"))
    if not data.get("last_run"):
        raise SystemExit("아직 스크랩한 적이 없는 저장소입니다")
    Path(args.out_html).write_text(build(data, args.demo), encoding="utf-8")
    print(f"만듦: {args.out_html}")


if __name__ == "__main__":
    main()
