"""카톡 채용공고 저장소(state/store.json).

digest.py(스크랩)와 server.py(상태 변경)가 함께 쓴다. 쓰기는 반드시 locked() 안에서 한다 —
스크랩이 공고를 더하는 사이 화면에서 상태를 바꾸면, 잠금 없이는 한쪽 변경이 사라진다.
"""

import contextlib
import datetime as dt
import fcntl
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
STORE_PATH = Path(os.environ.get("KJD_STORE") or BASE / "state" / "store.json")
LOCK_PATH = STORE_PATH.with_suffix(".lock")

STATUSES = ["기본", "보류", "지원 완료", "삭제 예정"]
DEFAULT_STATUS = "기본"
APPLIED = "지원 완료"
TO_DELETE = "삭제 예정"

EXPIRE_DAYS = 21
TOMBSTONE_DAYS = 30
TIME_FMT = "%Y-%m-%d %H:%M"


def stamp(when):
    return when.strftime(TIME_FMT)


def empty():
    return {"rooms": {}, "seen_msgs": {}, "last_run": None, "jobs": []}


def read():
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty()


def _write(data):
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STORE_PATH)


@contextlib.contextmanager
def locked():
    """잠금을 잡고 최신 내용을 넘긴다. 블록이 예외 없이 끝날 때만 저장한다."""
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_PATH, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read()
        yield data
        _write(data)


def set_status(data, job_id, status, now):
    if status not in STATUSES:
        raise ValueError(status)
    job = next((j for j in data["jobs"] if j["id"] == job_id), None)
    if job is None:
        raise KeyError(job_id)
    job["status"] = status
    job["status_changed_at"] = stamp(now)
    job["applied_at"] = (job.get("applied_at") or stamp(now)) if status == APPLIED else None
    return job


def expire(data, now):
    """목록(시트 1·2)에서 내릴 공고를 내리고 내린 건수를 돌려준다.

    삭제 예정으로 표시했거나 게시 후 3주가 지난 공고를 내린다. 지원 완료는 상태를 그대로 두므로
    시트 3 에는 계속 남는다. 그 밖의 내린 공고는 30일 뒤 지운다 — 그동안은 같은 공고가 다른 방에
    다시 올라와도 되살리지 않는 기준으로 쓴다.
    """
    posted_cutoff = stamp(now - dt.timedelta(days=EXPIRE_DAYS))
    removed = 0
    for job in data["jobs"]:
        if job.get("removed_at"):
            continue
        if job["status"] == TO_DELETE:
            reason = "삭제 예정"
        elif job["first_posted_at"] < posted_cutoff:
            reason = "게시 3주 경과"
        else:
            continue
        job["removed_at"] = stamp(now)
        job["removed_reason"] = reason
        removed += 1

    purge_cutoff = stamp(now - dt.timedelta(days=TOMBSTONE_DAYS))
    data["jobs"] = [
        j for j in data["jobs"]
        if not j.get("removed_at") or j["status"] == APPLIED or j["removed_at"] >= purge_cutoff
    ]
    return removed
