#!/usr/bin/python3
"""카톡 채용공고 리포트 화면을 이 Mac 안에서만 보여 주고, 화면에서 바꾼 상태를 저장소에 쓴다.

GET  /                       화면 (web/index.html)
GET  /api/data               공고 전부와 마지막 스크랩 정보
POST /api/jobs/<id>/status   {"status": "보류"} 로 상태 변경
"""

import datetime as dt
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import settings
import store

BASE = Path(__file__).resolve().parent
PORT = settings.load()["port"]
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://{host}" for host in ALLOWED_HOSTS}
INDEX = BASE / "web" / "index.html"
STATUS_PATH = re.compile(r"^/api/jobs/([A-Za-z0-9]+)/status$")


class Handler(BaseHTTPRequestHandler):
    server_version = "kakao-job-digest"

    def send_body(self, code, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # 다른 사이트가 브라우저를 거쳐 이 서버를 부르지 못하게 한다. Host 검사는 DNS 리바인딩을,
    # Origin 검사와 POST 의 X-KJD 헤더는 교차 사이트 요청을 막는다(사용자 지정 헤더는 사전 확인이
    # 필요한데 이 서버는 OPTIONS 에 응답하지 않으므로 브라우저가 요청을 보내지 않는다).
    def trusted(self):
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def do_GET(self):
        if not self.trusted():
            return self.send_body(403, {"error": "forbidden"})
        if self.path in ("/", "/index.html"):
            return self.send_body(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/data":
            data = store.read()
            return self.send_body(200, {
                "jobs": data["jobs"],
                "last_run": data.get("last_run"),
                "statuses": store.STATUSES,
                "expire_days": store.EXPIRE_DAYS,
            })
        self.send_body(404, {"error": "not found"})

    def do_POST(self):
        content_type = self.headers.get("Content-Type") or ""
        if not self.trusted() or self.headers.get("X-KJD") != "1" or not content_type.startswith("application/json"):
            return self.send_body(403, {"error": "forbidden"})
        match = STATUS_PATH.match(self.path)
        if not match:
            return self.send_body(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1000:
            return self.send_body(413, {"error": "too large"})
        try:
            status = json.loads(self.rfile.read(length) or b"{}").get("status")
            with store.locked() as data:
                job = store.set_status(data, match.group(1), status, dt.datetime.now())
        except (ValueError, AttributeError):
            return self.send_body(400, {"error": "bad status"})
        except KeyError:
            return self.send_body(404, {"error": "no such job"})
        sys.stderr.write(f"[{dt.datetime.now():%F %T}] {match.group(1)} → {status}\n")
        self.send_body(200, job)

    def log_message(self, fmt, *args):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    sys.stderr.write(f"[{dt.datetime.now():%F %T}] listening on http://127.0.0.1:{PORT}/\n")
    server.serve_forever()


if __name__ == "__main__":
    main()
