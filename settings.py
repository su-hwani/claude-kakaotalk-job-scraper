"""설정 읽기. config.example.json 을 기본값으로 쓰고, 사용자가 만든 config.json 의 값으로 덮는다.

config.json 은 사람마다 다른 값(읽을 채팅방, claude 위치 등)이라 저장소에 올리지 않는다.
"""

import json
import os
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent
APP_NAME = "KakaoJobScraper"
LABEL = "local.kakaotalk-job-scraper"

# launchd 로 실행되면 PATH 에 사용자 bin 폴더가 없어서 which 로는 claude 를 못 찾는다
CLAUDE_CANDIDATES = ["~/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude", "~/.claude/local/claude"]


def find_claude(configured=""):
    for path in [configured, shutil.which("claude") or "", *CLAUDE_CANDIDATES]:
        path = os.path.expanduser(path or "")
        if path and os.access(path, os.X_OK):
            return path
    return ""


def load():
    cfg = json.loads((BASE / "config.example.json").read_text(encoding="utf-8"))
    user = BASE / "config.json"
    if user.exists():
        cfg.update(json.loads(user.read_text(encoding="utf-8")))
    cfg["output_dir"] = os.path.expanduser(cfg["output_dir"])
    cfg["claude_path"] = find_claude(cfg.get("claude_path"))
    cfg["port"] = int(os.environ.get("KJD_PORT") or cfg["port"])
    return cfg


def report_url(cfg):
    return f"http://127.0.0.1:{cfg['port']}/"
