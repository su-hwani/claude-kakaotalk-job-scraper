#!/bin/zsh
# 카톡 채용공고 스크랩 설치 도구. 처음 설치는 SETUP.md 의 순서를 따른다.
#
# 사용법: ./install.sh <명령>
#   doctor         준비물(맥 버전·카카오톡·명령줄 도구·파이썬·claude·설정)을 확인한다
#   build          KakaoJobScraper.app 과 watcher 를 이 폴더에 만든다 (다시 만들면 기기 제어 권한을 다시 켜야 한다)
#   list-rooms     카카오톡 채팅 목록을 state/chat-rooms.json 에 받아 출력한다 (앱의 기기 제어 권한이 필요하다)
#   load           자동 실행(로그인·깸·잠금 해제 감지, 매일 정한 시각)과 리포트 서버를 등록한다
#   unload         위 등록을 모두 해제한다
#   set-start "YYYY-MM-DD HH:MM"
#                  처음 스크랩을 이 시각부터 읽게 한다 (정하지 않으면 하루 전부터). load 전에 실행한다
#   run-now        지금 바로 한 번 스크랩한다
#   install-skill  평소에 쓰는 Claude 스킬을 ~/.claude/skills/kakaotalk-job-scraper 에 설치한다
#   uninstall      unload 하고 설치한 스킬을 지운다 (state/ 의 데이터는 남긴다)

set -eu
BASE=${0:A:h}
APP=$BASE/KakaoJobScraper.app
LABEL=local.kakaotalk-job-scraper
DOMAIN=gui/$(id -u)
PY=/usr/bin/python3
SKILL_DIR=$HOME/.claude/skills/kakaotalk-job-scraper
LSREGISTER=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister

setting() { PYTHONPATH="$BASE" "$PY" -c "import settings; print(settings.load()['$1'])" }

case ${1:-} in
  doctor)
    failed=0
    ok() { print -r -- "✅ $1" }
    ng() { print -r -- "❌ $1"; failed=1 }
    ver=$(sw_vers -productVersion)
    if (( ${ver%%.*} >= 13 )); then ok "macOS $ver"; else ng "macOS $ver — 13 이상이 필요합니다"; fi
    if [[ -d /Applications/KakaoTalk.app ]]; then ok "카카오톡 설치됨"; else ng "카카오톡이 없습니다 — App Store 에서 Mac 용 카카오톡을 설치하세요"; fi
    if pgrep -xq KakaoTalk; then ok "카카오톡 실행 중"; else ng "카카오톡을 실행하고 로그인하세요"; fi
    if xcode-select -p >/dev/null 2>&1 && command -v swiftc >/dev/null; then ok "명령줄 도구(swiftc)"; else ng "명령줄 도구가 없습니다 — xcode-select --install"; fi
    if "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then ok "파이썬 $("$PY" -V 2>&1)"; else ng "/usr/bin/python3 3.9 이상이 필요합니다 — xcode-select --install"; fi
    claude=$(setting claude_path)
    if [[ -n $claude ]]; then ok "claude: $claude"; else ng "claude CLI 를 찾지 못했습니다 — Claude Code 를 설치하고, 안 되면 config.json 의 claude_path 에 \`which claude\` 결과를 적으세요"; fi
    if [[ -n $claude ]]; then
      if login=$(PYTHONPATH="$BASE" "$PY" -c '
import datetime as dt, digest, settings
days = digest.claude_login(settings.load(), dt.datetime.now(dt.timezone.utc))
print("만료일 확인 안 됨" if days is None else "%d일 뒤 만료" % days)' 2>/dev/null); then
        ok "claude 로그인 — $login"
      else
        ng "claude 로그인이 필요합니다 — Claude Code 에서 /login 하세요"
      fi
    fi
    if [[ -f $BASE/config.json ]]; then
      rooms=$(PYTHONPATH="$BASE" "$PY" -c 'import settings; print(len(settings.load()["rooms"]))')
      if (( rooms > 0 )); then ok "config.json — 읽을 방 ${rooms}개"; else ng "config.json 의 rooms 가 비어 있습니다 — SETUP.md 5단계"; fi
    else
      ng "config.json 이 없습니다 — SETUP.md 3단계"
    fi
    port=$(setting port)
    if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1 && ! launchctl print "$DOMAIN/$LABEL.server" >/dev/null 2>&1; then
      ng "포트 $port 를 다른 프로그램이 쓰고 있습니다 — config.json 의 port 를 바꾸세요"
    else
      ok "포트 $port"
    fi
    exit $failed
    ;;
  build)
    rm -rf "$APP"
    osacompile -o "$APP" "$BASE/applet.applescript"
    plist=$APP/Contents/Info.plist
    /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $LABEL" "$plist" 2>/dev/null \
      || /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string $LABEL" "$plist"
    /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$plist"
    /usr/libexec/PlistBuddy -c "Delete :NSAppleEventsUsageDescription" "$plist" 2>/dev/null || true
    /usr/libexec/PlistBuddy -c "Add :NSAppleEventsUsageDescription string 카카오톡 공고방을 읽기 위해 System Events 를 제어합니다." "$plist"
    # 알림에 뜨는 앱 아이콘. CFBundleIconName 이 있으면 Assets.car 의 기본 아이콘이 우선하므로 지운다
    if [[ -f $BASE/icon.png ]]; then
      iconset=$(mktemp -d)/applet.iconset
      mkdir -p "$iconset"
      for s in 16 32 128 256 512; do
        sips -s format png -z $s $s "$BASE/icon.png" --out "$iconset/icon_${s}x${s}.png" >/dev/null
        sips -s format png -z $((s * 2)) $((s * 2)) "$BASE/icon.png" --out "$iconset/icon_${s}x${s}@2x.png" >/dev/null
      done
      iconutil -c icns "$iconset" -o "$APP/Contents/Resources/applet.icns"
      /usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$plist" 2>/dev/null || true
    fi
    codesign --force --deep --sign - "$APP"
    "$LSREGISTER" -f "$APP"
    swiftc -O -swift-version 5 "$BASE/watcher.swift" -o "$BASE/watcher"
    mkdir -p "$BASE/state/logs"
    echo "만듦: $APP"
    echo "만듦: $BASE/watcher"
    ;;
  list-rooms)
    [[ -d $APP ]] || { echo "먼저 ./install.sh build 를 실행하세요" >&2; exit 1 }
    mkdir -p "$BASE/state/logs"
    rm -f "$BASE/state/chat-rooms.json"
    print rooms > "$BASE/state/trigger"
    open -g "$APP"
    for i in {1..120}; do
      [[ -s $BASE/state/chat-rooms.json ]] && break
      sleep 2
    done
    [[ -s $BASE/state/chat-rooms.json ]] || { echo "4분 안에 채팅 목록을 받지 못했습니다. state/logs 의 기록을 확인하세요" >&2; exit 1 }
    cat "$BASE/state/chat-rooms.json"
    ;;
  load)
    [[ -d $APP && -x $BASE/watcher ]] || { echo "먼저 ./install.sh build 를 실행하세요" >&2; exit 1 }
    mkdir -p "$BASE/state/logs"
    for label in $("$PY" "$BASE/launchd.py" labels); do
      launchctl bootout "$DOMAIN/$label" 2>/dev/null || true
    done
    for label in $("$PY" "$BASE/launchd.py" write); do
      launchctl bootstrap "$DOMAIN" "$HOME/Library/LaunchAgents/$label.plist"
      echo "등록: $label"
    done
    ;;
  unload)
    for label in $("$PY" "$BASE/launchd.py" labels); do
      launchctl bootout "$DOMAIN/$label" 2>/dev/null || true
      rm -f "$HOME/Library/LaunchAgents/$label.plist"
      echo "해제: $label"
    done
    ;;
  set-start)
    [[ ${2:-} == <->-<->-<->\ <->:<-> ]] || { echo '형식: ./install.sh set-start "2026-01-01 09:00"' >&2; exit 1 }
    PYTHONPATH="$BASE" "$PY" - "$2" <<'PY'
import sys
import settings
import store
with store.locked() as data:
    for room in settings.load()["rooms"]:
        data["rooms"].setdefault(room, {})["last_scrap_at"] = sys.argv[1]
print(f"처음 스크랩 시작 시각: {sys.argv[1]} ({len(data['rooms'])}개 방)")
PY
    ;;
  run-now)
    mkdir -p "$BASE/state/logs"
    print force > "$BASE/state/trigger"
    open -g "$APP"
    echo "시작 — 기록: $BASE/state/logs/$(date +%F).log"
    ;;
  install-skill)
    mkdir -p "$SKILL_DIR"
    "$PY" - "$BASE" "$SKILL_DIR/SKILL.md" <<'PY'
import sys
from pathlib import Path
base, target = sys.argv[1], Path(sys.argv[2])
template = (Path(base) / "skills" / "kakaotalk-job-scraper" / "SKILL.md").read_text(encoding="utf-8")
target.write_text(template.replace("{{INSTALL_DIR}}", base), encoding="utf-8")
PY
    echo "설치: $SKILL_DIR/SKILL.md"
    ;;
  uninstall)
    "$0" unload
    rm -rf "$SKILL_DIR"
    echo "지움: $SKILL_DIR"
    echo "기기 제어 권한 목록의 KakaoJobScraper 는 시스템 설정에서 직접 지우세요. 데이터(state/)는 남겨 두었습니다."
    ;;
  *)
    sed -n '2,15p' "$0"
    exit 1
    ;;
esac
