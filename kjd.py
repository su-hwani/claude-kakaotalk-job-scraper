#!/usr/bin/python3
"""카톡 채용공고 자동화를 대화 중에 다룰 때 쓰는 명령줄 도구.

  kjd.py scrap                지금 스크랩하고 끝날 때까지 기다려 결과를 출력한다
  kjd.py new                  마지막 스크랩에서 새로 들어온 공고 표
  kjd.py list [--status S]    목록(시트 1) 공고 표. --status 를 주면 그 상태의 공고 전부(지원 완료는 시트 3 과 같음)
  kjd.py set <id> <상태>      상태 변경. 화면과 같은 서버 API 를 써서 세 시트에 똑같이 반영된다
  kjd.py open                 리포트 화면을 브라우저로 연다

종료 코드: 0 성공, 2 이번에는 건너뜀(화면 잠김·이미 실행 중), 1 실패
"""

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import settings
import store
from digest import CAREER_LEVELS, career_label

BASE = Path(__file__).resolve().parent
REPORT_URL = settings.report_url(settings.load())
SCRAP_TIMEOUT_SECONDS = 15 * 60
DONE = re.compile(r"완료: (\{.*\})")
SKIPPED = re.compile(r"화면 잠김|이미 실행 중")
FAILED = re.compile(r"실패 \(code|권한 없음|로그인 필요")


# 연차가 안 적힌 경력 공고는 몇 년을 요구하는지 알 수 없어 경력 공고 중 맨 뒤에 둔다
def career_rank(job):
    years = (job["min_years"] or 99) if job["career_level"] == "경력" else 0
    return (CAREER_LEVELS.index(job["career_level"]), years)


def table(jobs):
    jobs = sorted(sorted(jobs, key=lambda j: j["first_posted_at"], reverse=True), key=career_rank)
    lines = ["| 연차 | 회사 | 공고 이름 (올린 그대로) | 링크 | 게시 | 상태 | id |", "|---|---|---|---|---|---|---|"]
    for j in jobs:
        url = next((l["url"] for l in j["links"] if l["url"]), "")
        name = (j["posted_name"] or j["title"]).replace("|", "｜")
        lines.append(f"| {career_label(j)} | {j['company']} | {name} | {url} | {j['first_posted_at'][5:]} | {j['status']} | {j['id']} |")
    return "\n".join(lines) if jobs else "(해당 공고 없음)"


def cmd_scrap(_args):
    log = BASE / "state" / "logs" / f"{dt.date.today():%Y-%m-%d}.log"
    start = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    subprocess.run([str(BASE / "install.sh"), "run-now"], check=True, capture_output=True)
    deadline = time.time() + SCRAP_TIMEOUT_SECONDS
    while time.time() < deadline:
        time.sleep(5)
        lines = log.read_text(encoding="utf-8").splitlines()[start:] if log.exists() else []
        text = "\n".join(lines)
        done = DONE.search(text)
        if done:
            print("\n".join(lines))
            result = json.loads(done.group(1))
            print(f"\n리포트: {REPORT_URL}\n추가 {result['added']}건 · 병합 {result['merged']}건 · "
                  f"목록에서 내림 {result['removed']}건 · 목록 {result['total']}건 · 실패한 방 {result['failed_rooms'] or '없음'}")
            cmd_new(None)
            return 0
        if SKIPPED.search(text):
            print("\n".join(lines))
            return 2
        if FAILED.search(text):
            print("\n".join(lines))
            return 1
    print(f"{SCRAP_TIMEOUT_SECONDS // 60}분 안에 끝나지 않았습니다. 기록: {log}")
    return 1


def cmd_new(_args):
    data = store.read()
    run = data.get("last_run")
    if not run:
        print("아직 스크랩한 적이 없습니다.")
        return 0
    fresh = [j for j in data["jobs"] if j["added_at"] == run["at"]]
    print(f"\n마지막 스크랩 {run['at']} 에 새로 들어온 공고 {len(fresh)}건")
    for r in run["rooms"]:
        print(f"- {r['room']}: {r['since']} ~ {r.get('read_at')} · 새 메시지 {r['new_msgs']} · "
              f"새 공고 {r['new_jobs']} · {'정상' if r['ok'] else '실패 — ' + str(r['error'])}")
    for note in run["notes"]:
        print(f"- 확인 필요: {note}")
    print(table(fresh))
    return 0


def cmd_list(args):
    jobs = store.read()["jobs"]
    if args.status:
        jobs = [j for j in jobs if j["status"] == args.status]
    else:
        jobs = [j for j in jobs if not j.get("removed_at")]
    print(table(jobs))
    return 0


def cmd_set(args):
    req = urllib.request.Request(
        f"{REPORT_URL}api/jobs/{args.id}/status",
        data=json.dumps({"status": args.status}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-KJD": "1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            job = json.loads(res.read())
    except urllib.error.HTTPError as e:
        print(f"상태 변경 실패 ({e.code}): {e.read().decode('utf-8', 'replace')}")
        return 1
    except urllib.error.URLError:
        print(f"리포트 서버에 연결할 수 없습니다. {BASE / 'install.sh'} load 로 켜세요.")
        return 1
    print(f"{job['company']} | {job['posted_name'] or job['title']} → {job['status']}")
    return 0


def cmd_open(_args):
    subprocess.run(["/usr/bin/open", REPORT_URL], check=False)
    return 0


def main():
    parser = argparse.ArgumentParser(description="카톡 채용공고 자동화")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scrap").set_defaults(func=cmd_scrap)
    sub.add_parser("new").set_defaults(func=cmd_new)
    sub.add_parser("open").set_defaults(func=cmd_open)
    p = sub.add_parser("list")
    p.add_argument("--status", choices=store.STATUSES)
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("set")
    p.add_argument("id")
    p.add_argument("status", choices=store.STATUSES)
    p.set_defaults(func=cmd_set)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
