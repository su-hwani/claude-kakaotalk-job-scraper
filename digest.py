#!/usr/bin/python3
"""카카오톡 공고방을 스크랩해 누적 저장소(state/store.json)에 새 채용공고를 더한다.

방마다 마지막 스크랩 시각 이후 올라온 메시지만 읽고, claude CLI 로 공고 단위로 나눈 뒤,
같은 공고(같은 회사·같은 직무·같은 연차)는 링크가 달라도 하나로 합친다. 저장할 때 목록에서
내릴 공고(삭제 예정, 게시 3주 경과)도 함께 정리한다. 화면은 server.py 가 그린다.

종료 코드: 0 성공, 75 다음 기회에 다시(화면 잠김·카카오톡 미실행), 77 기기 제어 권한 없음, 78 claude CLI 로그인 필요, 1 실패
"""

import argparse
import copy
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import settings
import store

BASE = Path(__file__).resolve().parent
EX_TEMPFAIL = 75
EX_NOPERM = 77
EX_LOGIN = 78
SEEN_RETENTION_DAYS = 30
LAUNCHER_NAME = "카톡-채용공고-리포트.html"

CATEGORIES = [
    "백엔드", "프론트엔드", "풀스택", "모바일", "데이터·AI",
    "인프라·DevOps·SRE", "보안", "QA·테스트", "기타 개발", "비개발",
]

# 화면의 연차순 정렬 순서이기도 하다. 경력은 같은 단계 안에서 최소 연차가 적은 순.
CAREER_LEVELS = ["인턴", "신입", "경력 무관", "경력"]

EXTRACT_PROMPT = """너는 카카오톡 채용공고방 메시지에서 채용공고를 뽑아 한 건씩 정리한다.

입력은 JSON 배열이고 각 항목은 {id, room, date, text} 다.

규칙:
- 한 메시지에 공고가 여러 건이면 공고마다 한 항목으로 나눈다. msg_id 에는 그 공고가 들어 있던 메시지의 id 를 적는다.
- 채용공고만 넣는다. 강의·부트캠프·컨설팅·이벤트 홍보, 방 공지, 잡담, 채용박람회 안내, 여러 공고를 모아 둔 목록 페이지 링크("IT·개발 직무 채용공고 리스트" 같은 것)는 넣지 않는다.
- 메시지에 적힌 정보만 쓴다. 적혀 있지 않으면 빈 문자열로 둔다. 회사 웹사이트나 상식으로 추측해 채우지 않는다.
- url 은 메시지에 있는 그 공고의 링크를 한 글자도 바꾸지 않고 그대로 옮긴다. 링크가 없으면 빈 문자열.
- posted_name 은 올린 사람이 그 링크에 붙여 적어 둔 공고 이름이다. 보통 링크 바로 윗줄이나 같은 줄 링크 앞에 있다. 메시지에 적힌 그대로 한 글자도 바꾸지 않고 옮기되, 맨 앞의 번호 이모지(1️⃣ 등)와 글머리 기호만 뺀다. 링크 없이 올라온 공고면 그 공고의 제목 줄을 옮긴다.
- company 는 회사명, title 은 공고 제목에서 회사명을 뺀 직무·공고명이다.
- career 는 메시지에 적힌 경력 조건 표기 그대로(예: 신입, 경력 3년 이상, 경력 무관, 1~10년차), employment 는 고용 형태(예: 정규직, 계약직, 인턴, 체험형 인턴)다.
- career_level 은 지원 자격을 하나로 정한다.
  - 신입이 지원할 수 있으면 "신입" (신입, 신입/경력, 신입 및 경력, 신입/인턴, "신입, 1~10년차" 등)
  - 인턴 채용이고 신입 표기가 따로 없으면 "인턴" (체험형·채용연계형·정규직 전환형 인턴 포함)
  - 경력자만 뽑으면 "경력"
  - "경력 무관"·"연차 무관"이라고 적혀 있거나, 경력·신입·인턴·연차에 관한 말이 전혀 없으면 "경력 무관". 단, 직무명에 Senior·시니어·Lead·리드·Principal 이 있으면 "경력"
- min_years 는 career_level 이 "경력"일 때 요구하는 최소 연차다(3~10년차 → 3, 3년 이상 → 3). 연차가 적혀 있지 않거나 "경력"이 아니면 0.
- deadline 은 메시지에 적힌 마감 표기를 그대로 옮긴다(예: ~27.01.28, 상시, ~12/28 09:00).
- location 은 근무지다.
- category 는 직무를 보고 정해진 값 중 하나를 고른다. 개발 직군이 아니면(영업·기획·디자인·행정 등) "비개발"."""

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "jobs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "msg_id": {"type": "string"},
                    "posted_name": {"type": "string"},
                    "company": {"type": "string"},
                    "title": {"type": "string"},
                    "career": {"type": "string"},
                    "career_level": {"type": "string", "enum": CAREER_LEVELS},
                    "min_years": {"type": "integer"},
                    "employment": {"type": "string"},
                    "deadline": {"type": "string"},
                    "location": {"type": "string"},
                    "url": {"type": "string"},
                    "category": {"type": "string", "enum": CATEGORIES},
                },
                "required": ["msg_id", "posted_name", "company", "title", "career", "career_level",
                             "min_years", "employment", "deadline", "location", "url", "category"],
            },
        }
    },
    "required": ["jobs"],
}
TEXT_FIELDS = ["posted_name", "company", "title", "career", "career_level", "employment",
               "deadline", "location", "url", "category"]

DEDUPE_PROMPT = """너는 채용공고 목록에서 같은 공고를 짝짓는다.

같은 공고란 같은 회사가 낸 같은 직무·같은 연차 조건의 공고다. 여러 채용 사이트가 같은 공고를 퍼 나르면
링크와 제목 표기가 달라진다(예: "SK - [SK inc.(AX)] 반도체 영역 …" 과 "SK inc.(AX)｜반도체 영역 …").
회사명 표기 차이(주식회사·(주), 한글·영문, 계열사 괄호 표기)는 같은 회사로 본다.
팀이나 직무가 다르면 다른 공고다. 연차 조건(career)이 둘 다 적혀 있는데 서로 다르면 다른 공고다.
한쪽이 "(표기 없음)"이거나 "경력"만 적혀 연차가 없으면 연차로는 구분하지 않는다.
확실하지 않으면 다른 공고로 둔다.

입력은 {existing, new} 다. existing 은 이미 정리한 공고, new 는 이번에 새로 찾은 공고다.
new 의 모든 항목에 대해 same_as 를 정한다. existing 에 같은 공고가 있으면 그 id,
없고 new 의 앞쪽 항목과 같으면 그 항목의 id, 같은 것이 없으면 빈 문자열."""

DEDUPE_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "same_as": {"type": "string"}},
                "required": ["id", "same_as"],
            },
        }
    },
    "required": ["matches"],
}

URL_RE = re.compile(r"https?://[^\s<>()\[\]{}\"']+")
TRACKING_PARAM = re.compile(r"^(utm_|fbclid|gclid|igshid|ref$|referrer$|source$)", re.I)
# claude CLI 의 로그인이 풀리거나 만료됐을 때 나오는 문구. 이때는 다시 시도해도 소용없고 사용자가 /login 해야 한다.
LOGIN_ERROR = re.compile(r"/login|not logged in|logged out|oauth|authenticat|unauthori[sz]ed|invalid api key", re.I)
LEADING_BULLET = re.compile(r"^(?:[\s\-–—•·▶▷►★☆◆◇■□※#*✅✔️👉📌🔥🔔]+|\d️?⃣)+")


def parse_stamp(value):
    return dt.datetime.strptime(value, store.TIME_FMT)


# 처음 읽는 방은 하루 전부터. 3주보다 오래된 공고는 어차피 목록에서 내리므로 그 이전은 읽지 않는다.
def room_since(data, room, now, override=None):
    if override:
        return override
    floor = store.stamp(now - dt.timedelta(days=store.EXPIRE_DAYS))
    last = data["rooms"].get(room, {}).get("last_scrap_at")
    return max(last or store.stamp(now - dt.timedelta(days=1)), floor)


def run_reader(since_date, rooms):
    cmd = ["/usr/bin/osascript", "-l", "JavaScript", str(BASE / "reader.js"), since_date, *rooms]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(f"reader.js 실패: {proc.stderr.strip()[:500]}")
    return json.loads(proc.stdout)


def msg_posted_at(msg):
    return f"{msg['date']} {msg['time'] or '00:00'}"


def msg_key(room, msg):
    raw = f"{room}|{msg['date']}|{msg['time']}|{msg['body']}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def new_messages(room_result, since, seen):
    """since 이후 게시됐고 아직 처리하지 않은 메시지. since 와 같은 분에 올라온 메시지는 지난번에
    이미 읽었을 수 있어서 시각만으로는 겹침을 막을 수 없다 — 처리한 메시지 표시로 한 번 더 거른다."""
    out = []
    for m in room_result["messages"]:
        if msg_posted_at(m) < since:
            continue
        key = msg_key(room_result["room"], m)
        if key in seen:
            continue
        out.append({**m, "room": room_result["room"], "id": key})
    return out


# 같은 공고가 트래킹 파라미터만 다른 링크로 여러 방에 올라오므로 비교 전에 걷어낸다
def normalize_url(url):
    url = url.strip().rstrip(".,;:!?)]}>\"'")
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING_PARAM.match(k)]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(query), ""))


class LoginRequired(RuntimeError):
    pass


def parse_utc(text):
    # Python 3.9 의 fromisoformat 은 끝의 Z 를 읽지 못한다
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def claude_login(cfg, now):
    """claude CLI 로그인 상태를 토큰을 쓰지 않고 확인해 만료까지 남은 날수를 돌려준다(모르면 None).
    로그인에는 유효 기간이 있어서 기간이 지나면 `claude -p` 가 모델을 부르지도 못하고 실패한다.
    카카오톡을 다 읽은 뒤에 알면 헛수고라서 읽기 전에 확인한다."""
    try:
        status = json.loads(subprocess.run([cfg["claude_path"], "auth", "status"],
                                           capture_output=True, text=True, timeout=30).stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        # auth status 가 없는 CLI 판이면 여기서 막지 않고 실제 호출 결과로 판단한다
        return None
    if not status.get("loggedIn"):
        raise LoginRequired("claude CLI 에 로그인돼 있지 않음")
    expires = parse_utc(status.get("loginExpiresAt"))
    if expires is None:
        return None
    if expires <= now:
        raise LoginRequired(f"claude CLI 로그인 유효 기간이 끝남 ({status['loginExpiresAt']})")
    return (expires - now).days


def claude_failure(proc, out):
    # --output-format json 은 실패해도 stdout 에 결과 JSON 을 쓴다. 사유(result)가 긴 사용량 필드 뒤에 있어서
    # 출력 앞부분만 잘라 보면 보이지 않으므로 필드를 골라 읽는다.
    if isinstance(out, dict):
        status = out.get("api_error_status")
        reason = str(out.get("result") or out.get("errors") or out.get("subtype") or "")
    else:
        status, reason = None, (proc.stderr or proc.stdout).strip()
    message = f"claude 실패 (code={proc.returncode}, api_error_status={status}): {reason[:500]}"
    if status in (401, 403) or LOGIN_ERROR.search(reason):
        return LoginRequired(message)
    return RuntimeError(message)


def ask_claude(cfg, system, schema, payload, prompt):
    if not cfg["claude_path"]:
        raise RuntimeError("claude CLI 를 찾지 못함. config.json 의 claude_path 에 `which claude` 결과를 적으세요")
    cmd = [
        cfg["claude_path"], "-p",
        "--model", cfg["model"],
        "--tools", "",
        "--setting-sources", "",
        "--no-session-persistence",
        "--output-format", "json",
        "--system-prompt", system,
        "--json-schema", json.dumps(schema, ensure_ascii=False),
        prompt,
    ]
    proc = subprocess.run(cmd, input=json.dumps(payload, ensure_ascii=False),
                          capture_output=True, text=True, timeout=900, cwd=BASE)
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        out = None
    if proc.returncode != 0 or not isinstance(out, dict) or out.get("is_error"):
        raise claude_failure(proc, out)
    return out.get("structured_output") or json.loads(out["result"]), out.get("total_cost_usd") or 0.0


def chunked(messages, max_count=40, max_chars=40000):
    chunk, size = [], 0
    for m in messages:
        if chunk and (len(chunk) >= max_count or size + len(m["body"]) > max_chars):
            yield chunk
            chunk, size = [], 0
        chunk.append(m)
        size += len(m["body"])
    if chunk:
        yield chunk


def extract(cfg, messages):
    raw, cost = [], 0.0
    for chunk in chunked(messages):
        payload = [{"id": m["id"], "room": m["room"], "date": m["date"], "text": m["body"][:4000]} for m in chunk]
        data, spent = ask_claude(cfg, EXTRACT_PROMPT, EXTRACT_SCHEMA, payload,
                                 "입력 메시지에서 채용공고를 뽑아 정리해줘.")
        raw.extend(data["jobs"])
        cost += spent
    return raw, cost


# 모델이 링크를 고쳐 쓰거나 지어내지 않았는지, 원문 메시지에 실제로 있는 링크인지 확인한다
def verified_url(url, body):
    if not url:
        return ""
    norm = normalize_url(url)
    for found in URL_RE.findall(body):
        if normalize_url(found) == norm:
            return found.rstrip(".,;:!?)]}>\"'")
    return ""


def squash_spaces(text):
    return re.sub(r"\s+", " ", text).strip()


def strip_bullet(text):
    return LEADING_BULLET.sub("", text).strip()


# 링크와 같은 줄에서 링크 앞 글자, 없으면 바로 윗줄. 공고방은 대부분 "이름 줄 + 링크 줄" 형태다.
def name_before_url(body, url):
    pos = body.find(url)
    if pos < 0:
        return ""
    before = body[:pos].split("\n")
    same_line = strip_bullet(before[-1])
    if same_line:
        return same_line
    for line in reversed(before[:-1]):
        line = strip_bullet(line)
        if line and not URL_RE.search(line):
            return line
    return ""


# 모델이 다듬어 쓴 이름이 아니라 올린 사람이 적은 글자 그대로인지 원문과 대조한다
def verified_posted_name(name, url, body):
    name = strip_bullet(squash_spaces(name))
    if name and name in squash_spaces(body):
        return name
    return name_before_url(body, url) if url else ""


def career_label(job):
    if job["career_level"] != "경력":
        return job["career_level"]
    return f"경력 {job['min_years']}년+" if job["min_years"] else "경력 (연차 미기재)"


def years_unknown(item):
    return not item["career"] or (item["career_level"] == "경력" and not item["min_years"])


def career_compatible(a, b):
    """같은 공고일 수 있는 연차 조건인가. 한쪽에 연차 표기가 없으면 연차로는 가르지 않는다 —
    같은 공고를 한 사이트는 「경력 3년 이상」, 다른 사이트는 「[경력]」만 적어 퍼 나르는 일이 흔하다."""
    if career_label(a) == career_label(b):
        return True
    if not a["career"] or not b["career"]:
        return True
    return a["career_level"] == b["career_level"] == "경력" and (not a["min_years"] or not b["min_years"])


def to_candidates(raw_jobs, msgs_by_id):
    """모델 출력을 검증해 공고 후보로 만든다. 원문에 없는 링크·이름은 버린다."""
    out = []
    for i, raw in enumerate(raw_jobs):
        msg = msgs_by_id.get(raw.get("msg_id"))
        if not msg:
            continue
        c = {k: str(raw.get(k) or "").strip() for k in TEXT_FIELDS}
        if c["category"] not in CATEGORIES:
            c["category"] = "기타 개발"
        if c["career_level"] not in CAREER_LEVELS:
            c["career_level"] = "경력 무관"
        years = raw.get("min_years")
        c["min_years"] = years if c["career_level"] == "경력" and isinstance(years, int) and years > 0 else 0
        c["url"] = verified_url(c["url"], msg["body"])
        c["posted_name"] = verified_posted_name(c["posted_name"], c["url"], msg["body"])
        if not (c["company"] or c["posted_name"] or c["title"]):
            continue
        c["tmp_id"] = f"n{i}"
        c["room"] = msg["room"]
        c["posted_at"] = msg_posted_at(msg)
        out.append(c)
    return out


def job_id(c):
    raw = f"{c['company']}|{c['title']}|{c['posted_at']}|{c['url']}"
    return "j" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def new_job(c, now):
    return {
        "id": job_id(c),
        **{k: c[k] for k in TEXT_FIELDS if k != "url"},
        "min_years": c["min_years"],
        "links": [{"url": c["url"], "room": c["room"], "posted_at": c["posted_at"], "posted_name": c["posted_name"]}],
        "first_posted_at": c["posted_at"],
        "added_at": store.stamp(now),
        "status": store.DEFAULT_STATUS,
        "status_changed_at": None,
        "applied_at": None,
        "removed_at": None,
        "removed_reason": None,
    }


# 같은 링크라도 다른 방에 올라왔으면 남긴다. 화면의 「올라온 방」이 이 목록에서 나온다.
def add_source(job, c):
    norm = normalize_url(c["url"]) if c["url"] else ""
    for link in job["links"]:
        if link["room"] == c["room"] and (normalize_url(link["url"]) if link["url"] else "") == norm:
            return
    job["links"].append({"url": c["url"], "room": c["room"], "posted_at": c["posted_at"], "posted_name": c["posted_name"]})
    job["first_posted_at"] = min(job["first_posted_at"], c["posted_at"])
    # 퍼 나른 사이트마다 적어 둔 정보가 달라서, 비어 있던 칸은 새 출처의 값으로 채운다
    if years_unknown(job) and not years_unknown(c):
        job.update(career=c["career"], career_level=c["career_level"], min_years=c["min_years"])
    for field in ("employment", "deadline", "location"):
        if not job.get(field) and c[field]:
            job[field] = c[field]


def dedupe_pairs(cfg, existing_jobs, pending):
    """링크로 못 찾은 후보를 기존 공고·서로와 짝짓는다. {tmp_id: 짝 id} 와 비용을 돌려준다."""
    if not pending or (not existing_jobs and len(pending) < 2):
        return {}, 0.0
    def brief(item, item_id):
        return {"id": item_id, "company": item["company"], "title": item["posted_name"] or item["title"],
                "career": item["career"] or "(표기 없음)"}

    payload = {
        "existing": [brief(j, j["id"]) for j in existing_jobs],
        "new": [brief(c, c["tmp_id"]) for c in pending],
    }
    data, cost = ask_claude(cfg, DEDUPE_PROMPT, DEDUPE_SCHEMA, payload, "new 의 각 공고에 대해 같은 공고를 짝지어줘.")
    return {m["id"]: m["same_as"] for m in data["matches"] if m.get("same_as")}, cost


def plan_merge(cfg, data, candidates, now):
    """후보마다 어디로 갈지 정한다: 기존 공고에 합침 / 이번에 새로 만든 공고에 합침 / 새 공고.

    data 는 읽기 전용 스냅숏이다. 실제 반영은 apply_plan 이 잠금 안에서 한다 — 모델 호출 동안
    잠금을 잡고 있으면 그사이 화면에서 바꾼 상태가 막힌다.
    """
    by_url = {}
    for j in data["jobs"]:
        for link in j["links"]:
            if link["url"]:
                by_url.setdefault(normalize_url(link["url"]), j["id"])

    plan, batch_url = [], {}
    pending = []
    for c in candidates:
        norm = normalize_url(c["url"]) if c["url"] else None
        if norm and norm in by_url:
            plan.append(("existing", c, by_url[norm]))
        elif norm and norm in batch_url:
            plan.append(("batch", c, batch_url[norm]))
        else:
            if norm:
                batch_url[norm] = c["tmp_id"]
            plan.append(("new", c, None))
            pending.append(c)

    jobs_by_id = {j["id"]: j for j in data["jobs"]}
    pairs, cost = dedupe_pairs(cfg, list(jobs_by_id.values()), pending)
    cand_by_tmp = {c["tmp_id"]: c for c in candidates}
    # 후보 → 최종 목적지. ("existing", 공고 id) 또는 ("new", 이번에 새 공고가 될 후보의 tmp_id)
    resolved = {}
    final = []
    for kind, c, target in plan:
        if kind == "new":
            mate = pairs.get(c["tmp_id"])
            mate_job = jobs_by_id.get(mate)
            mate_cand = cand_by_tmp.get(mate)
            # 연차 조건이 둘 다 적혀 있는데 다르면 같은 공고가 아니다. 모델이 짝지어도 받지 않는다.
            if mate_job and career_compatible(mate_job, c):
                kind, target = "existing", mate
            elif mate_cand and mate in resolved and career_compatible(mate_cand, c):
                kind, target = "batch", mate
        if kind == "batch":
            # 짝이 된 앞 후보가 기존 공고에 합쳐졌으면 이 후보도 그 기존 공고로 간다
            kind, target = resolved[target]
            kind = "existing" if kind == "existing" else "batch"
        final.append((kind, c, target))
        resolved[c["tmp_id"]] = ("existing", target) if kind == "existing" else ("new", target or c["tmp_id"])
    return final, cost


def apply_plan(data, final, now):
    """잠금 안에서 최신 저장소에 계획을 반영한다. 돌려주는 값: (추가, 병합, 지운 공고와 겹쳐 버림)."""
    jobs_by_id = {j["id"]: j for j in data["jobs"]}
    created = {}
    added = merged = dropped = 0
    for kind, c, target in final:
        if kind == "new":
            job = new_job(c, now)
            while job["id"] in jobs_by_id:
                job["id"] += "x"
            data["jobs"].append(job)
            jobs_by_id[job["id"]] = job
            created[c["tmp_id"]] = job
            added += 1
            continue
        job = created.get(target) if kind == "batch" else jobs_by_id.get(target)
        if job is None:
            job = new_job(c, now)
            data["jobs"].append(job)
            jobs_by_id[job["id"]] = job
            created[c["tmp_id"]] = job
            added += 1
            continue
        created[c["tmp_id"]] = job
        if job.get("removed_at"):
            dropped += 1
            continue
        add_source(job, c)
        merged += 1
    return added, merged, dropped


def write_launcher(out_dir, url):
    path = Path(out_dir) / LAUNCHER_NAME
    content = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0; url={url}">
<title>카톡 채용공고 리포트</title></head>
<body style="font-family:-apple-system,sans-serif;padding:24px">
리포트로 이동합니다. 넘어가지 않으면 <a href="{url}">{url}</a> 을 여세요.<br>
그래도 열리지 않으면 터미널에서 <code>{BASE}/install.sh load</code> 를 실행하세요.
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", help="모든 방을 이 시각(YYYY-MM-DD HH:MM)부터 읽는다. 처음 옮길 때만 쓴다")
    parser.add_argument("--reader-json", help="카카오톡을 읽는 대신 저장해 둔 reader.js 출력을 쓴다")
    parser.add_argument("--dry-run", action="store_true", help="저장소를 바꾸지 않고 결과만 출력한다")
    args = parser.parse_args()

    cfg = settings.load()
    now = dt.datetime.now()
    login_days_left = claude_login(cfg, dt.datetime.now(dt.timezone.utc))
    snapshot = store.read()
    rooms = cfg["rooms"]
    since = {room: room_since(snapshot, room, now, args.since) for room in rooms}

    if args.reader_json:
        result = json.loads(Path(args.reader_json).read_text(encoding="utf-8"))
    else:
        result = run_reader(min(since.values())[:10], rooms)
    if result.get("error") == "noAccessibility":
        print("KakaoJobScraper 에 기기 제어 권한이 없음 (시스템 설정 > 개인정보 보호 및 보안 > 기기 제어 및 데이터 접근)",
              file=sys.stderr)
        return EX_NOPERM
    if result.get("error") == "kakaoNotRunning":
        print("카카오톡이 실행 중이 아님", file=sys.stderr)
        return EX_TEMPFAIL
    if any(r.get("error") == "needsOpen" for r in result["rooms"]):
        print("화면이 잠겨 있어 방을 열 수 없음", file=sys.stderr)
        return EX_TEMPFAIL
    if not any(r["ok"] for r in result["rooms"]):
        print("모든 방 읽기 실패: " + "; ".join(f"{r['room']}: {r.get('error')}" for r in result["rooms"]), file=sys.stderr)
        return 1

    messages, notes, room_report = [], [], []
    for r in result["rooms"]:
        report = {"room": r["room"], "ok": r["ok"], "error": r.get("error"), "since": since.get(r["room"]),
                  "read_at": r.get("readAt"), "new_msgs": 0, "new_jobs": 0}
        room_report.append(report)
        if not r["ok"]:
            notes.append(f"{r['room']}: 읽기 실패 ({r.get('error')}). 다음 스크랩 때 이번 범위까지 다시 읽습니다.")
            continue
        if not r.get("reachedSince"):
            notes.append(f"{r['room']}: {since[r['room']]} 까지 거슬러 올라가지 못해 그 사이 공고가 빠졌을 수 있습니다.")
        fresh = new_messages(r, since[r["room"]], snapshot["seen_msgs"])
        report["new_msgs"] = len(fresh)
        media = [m for m in fresh if m.get("media")]
        if media:
            notes.append(f"{r['room']}: 이미지·파일만 있는 메시지 {len(media)}건은 글자를 읽을 수 없어 빠졌습니다. 카카오톡에서 직접 확인하세요.")
        for m in fresh:
            if m.get("truncated"):
                notes.append(f"{r['room']} {msg_posted_at(m)}: 긴 메시지의 전문을 열지 못해 앞부분만 정리했습니다.")
        messages.extend(m for m in fresh if not m.get("media"))

    raw, cost = extract(cfg, messages) if messages else ([], 0.0)
    candidates = to_candidates(raw, {m["id"]: m for m in messages})
    final, dedupe_cost = plan_merge(cfg, snapshot, candidates, now)
    cost += dedupe_cost
    for kind, c, _ in final:
        if kind == "new":
            next(rep for rep in room_report if rep["room"] == c["room"])["new_jobs"] += 1

    def commit(data):
        added, merged, dropped = apply_plan(data, final, now)
        removed = store.expire(data, now)
        for r in result["rooms"]:
            if not r["ok"]:
                continue
            data["rooms"].setdefault(r["room"], {})["last_scrap_at"] = r["readAt"]
            for m in r["messages"]:
                data["seen_msgs"].setdefault(msg_key(r["room"], m), store.stamp(now)[:10])
        cutoff = (now - dt.timedelta(days=SEEN_RETENTION_DAYS)).strftime("%Y-%m-%d")
        data["seen_msgs"] = {k: v for k, v in data["seen_msgs"].items() if v >= cutoff}
        data["last_run"] = {"at": store.stamp(now), "rooms": room_report, "added": added, "merged": merged,
                            "dropped": dropped, "removed": removed, "notes": notes, "cost": round(cost, 4)}
        return added, merged, dropped, removed

    if args.dry_run:
        data = copy.deepcopy(snapshot)
        added, merged, dropped, removed = commit(data)
    else:
        with store.locked() as data:
            added, merged, dropped, removed = commit(data)
        write_launcher(cfg["output_dir"], settings.report_url(cfg))

    active = [j for j in data["jobs"] if not j.get("removed_at")]
    print(json.dumps({
        "url": settings.report_url(cfg),
        "added": added,
        "merged": merged,
        "dropped": dropped,
        "removed": removed,
        "total": len(active),
        "applied": sum(1 for j in data["jobs"] if j["status"] == store.APPLIED),
        "failed_rooms": [r["room"] for r in result["rooms"] if not r["ok"]],
        "notes": len(notes),
        "cost": round(cost, 4),
        "login_days_left": login_days_left,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except LoginRequired as e:
        # 저장소는 공고를 다 정리한 뒤에만 바뀌므로, 로그인하고 나면 다음 스크랩이 이번 범위부터 다시 읽는다
        print(f"{e}\nClaude Code 에서 /login 하면 다음 스크랩 때 밀린 공고까지 정리됩니다", file=sys.stderr)
        sys.exit(EX_LOGIN)
