#!/usr/bin/python3
"""install.sh load 가 쓰는 launchd 설정 파일(plist)을 설치 폴더 경로와 config.json 에 맞춰 만든다.

  launchd.py write    ~/Library/LaunchAgents 에 plist 를 쓰고, 등록할 이름을 출력한다
  launchd.py labels   이 프로그램이 쓰는 이름 전부를 출력한다 (해제용)
"""

import plistlib
import sys
from pathlib import Path

import settings

AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
ALL_LABELS = [settings.LABEL, f"{settings.LABEL}.watcher", f"{settings.LABEL}.server"]


def agents(cfg, base=settings.BASE):
    logs = base / "state" / "logs"
    out = {
        f"{settings.LABEL}.watcher": {
            "Label": f"{settings.LABEL}.watcher",
            "ProgramArguments": [str(base / "watcher")],
            "RunAtLoad": True,
            "KeepAlive": True,
            "StandardErrorPath": str(logs / "watcher.log"),
        },
        f"{settings.LABEL}.server": {
            "Label": f"{settings.LABEL}.server",
            "ProgramArguments": ["/usr/bin/python3", str(base / "server.py")],
            "WorkingDirectory": str(base),
            "RunAtLoad": True,
            "KeepAlive": True,
            "StandardErrorPath": str(logs / "server.log"),
        },
    }
    if cfg.get("daily_time"):
        hour, minute = (int(x) for x in cfg["daily_time"].split(":"))
        open_app = f'touch "{base}/state/trigger" && /usr/bin/open -g "{base}/{settings.APP_NAME}.app"'
        out[settings.LABEL] = {
            "Label": settings.LABEL,
            "ProgramArguments": ["/bin/zsh", "-c", open_app],
            "StartCalendarInterval": {"Hour": hour, "Minute": minute},
            "StandardOutPath": str(logs / "launchd.log"),
            "StandardErrorPath": str(logs / "launchd.log"),
        }
    return out


def write():
    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    wanted = agents(settings.load())
    for label in ALL_LABELS:
        path = AGENTS_DIR / f"{label}.plist"
        if label in wanted:
            path.write_bytes(plistlib.dumps(wanted[label]))
        elif path.exists():
            path.unlink()
    print(" ".join(wanted))


if __name__ == "__main__":
    if sys.argv[1:] == ["write"]:
        write()
    elif sys.argv[1:] == ["labels"]:
        print(" ".join(ALL_LABELS))
    else:
        sys.exit(__doc__)
