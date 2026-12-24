#!/bin/zsh
# 카톡 공고방을 스크랩해 누적 리포트에 더한다. 범위는 방마다 마지막 스크랩 시각부터 지금까지다.
# watcher(로그인·잠자기에서 깸·화면 잠금 해제)와 launchd(매일 08:00)가 KakaoJobScraper.app 을 열고,
# 앱이 이 스크립트를 부른다.
#
# 사용법: run.sh [--force] [--open-latest] [--list-rooms]
#   --force        직전 스크랩 후 10분이 안 지났어도 실행한다
#   --open-latest  리포트 화면을 연다
#   --list-rooms   카카오톡 채팅 목록을 state/chat-rooms.json 에 쓴다 (설치할 때 읽을 방을 고르는 용도)
#
# stdout 에는 알림에 쓸 "제목<TAB>본문" 한 줄만 쓰고, 나머지는 state/logs/ 에 남긴다.
# 실패해도 종료 코드는 0 이다 — KakaoJobScraper.app 의 do shell script 는 0 이 아니면
# stdout 을 버리므로, 실패도 알림 문구로 전달한다.

set -u
BASE=${0:A:h}
STATE=$BASE/state
LOG_DIR=$STATE/logs
PY=/usr/bin/python3
MIN_INTERVAL_SECONDS=600
WAKE_SETTLE_SECONDS=180
# claude CLI 로그인 만료가 이 날수 안으로 다가오면 완료 알림에서 미리 알린다
LOGIN_WARN_DAYS=3

mkdir -p "$LOG_DIR"
today=$(date +%F)
LOG=$LOG_DIR/$today.log
exec 3>&1 >>"$LOG" 2>&1

notify() { print -r -- "$1	$2" >&3 }
log() { print -r -- "[$(date '+%F %T')] $*" }

screen_locked() {
  local state
  state=$(/usr/bin/osascript -l JavaScript -e '
    ObjC.import("CoreGraphics");
    const ref = $.CGSessionCopyCurrentDictionary();
    const d = ref ? ObjC.deepUnwrap(ObjC.castRefToObject(ref)) : null;
    String(!d || !!d.CGSSessionScreenIsLocked)' 2>/dev/null)
  [[ $state != false ]]
}

force=0
for arg in "$@"; do
  case $arg in
    --force) force=1 ;;
    --open-latest)
      "$PY" "$BASE/kjd.py" open
      exit 0 ;;
    --list-rooms)
      if out=$(/usr/bin/osascript -l JavaScript "$BASE/reader.js" --rooms); then
        print -r -- "$out" > "$STATE/chat-rooms.json"
      else
        print -r -- '{"error": "readerFailed"}' > "$STATE/chat-rooms.json"
      fi
      exit 0 ;;
  esac
done

# 잠자기에서 깰 때와 잠금을 풀 때 신호가 연달아 오므로, 방금 스크랩했으면 한 번은 건너뛴다
if (( ! force )); then
  last=$(cat "$STATE/last_run_epoch" 2>/dev/null)
  [[ $last == <-> ]] && (( $(date +%s) - last < MIN_INTERVAL_SECONDS )) && exit 0
fi

# 덮개를 닫은 채 잠깐 깨는 백그라운드 깨어남에서도 불린다. 그때 기다리거나 잠자기를 막으면
# 가방 속에서 배터리를 쓰므로, 잠겨 있으면 바로 끝내고 잠금 해제 때 watcher 가 다시 부르게 둔다.
if screen_locked; then
  log "화면 잠김, 잠금 해제 때 다시 확인"
  exit 0
fi

LOCK=$STATE/run.lock
if ! mkdir "$LOCK" 2>/dev/null; then
  if kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then log "이미 실행 중, 건너뜀"; exit 0; fi
  rm -rf "$LOCK" && mkdir "$LOCK"
fi
print $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT

caffeinate -i -w $$ &
log "시작 (force=$force)"

# 깬 직후에는 카카오톡이 밀린 메시지를 아직 받아오는 중이다
wake=$(sysctl -n kern.waketime 2>/dev/null | sed -E 's/.*sec = ([0-9]+).*/\1/')
if [[ $wake == <-> ]] && (( wake > 0 )); then
  since_wake=$(( $(date +%s) - wake ))
  if (( since_wake < WAKE_SETTLE_SECONDS )); then
    log "깬 지 ${since_wake}초, 카카오톡 동기화 대기"
    sleep $(( WAKE_SETTLE_SECONDS - since_wake ))
  fi
fi

if ! pgrep -xq KakaoTalk; then
  log "카카오톡 실행"
  open -g -a KakaoTalk
  sleep 90
fi

result=$("$PY" "$BASE/digest.py")
code=$?
case $code in
  0) ;;
  75)
    log "화면 잠김 또는 카카오톡 미실행, 다음 기회에 다시 확인"
    exit 0 ;;
  77)
    log "기기 제어 권한 없음"
    notify "카톡 채용공고: 권한 필요" "시스템 설정 > 개인정보 보호 및 보안 > 기기 제어 및 데이터 접근에서 KakaoJobScraper 를 켜 주세요"
    exit 0 ;;
  78)
    log "Claude 로그인 필요"
    notify "카톡 채용공고: Claude 로그인 필요" "Claude Code 에서 /login 하면 다음 스크랩 때 밀린 공고까지 정리됩니다"
    exit 0 ;;
  *)
    log "실패 (code=$code)"
    notify "카톡 채용공고 정리 실패" "기록: $LOG"
    exit 0 ;;
esac

date +%s > "$STATE/last_run_epoch"
log "완료: $result"

message=$(print -r -- "$result" | "$PY" -c '
import json, sys
r = json.loads(sys.stdin.read())
parts = ["목록 %d건" % r["total"]]
if r["merged"]:
    parts.append("같은 공고 병합 %d건" % r["merged"])
if r["removed"]:
    parts.append("내림 %d건" % r["removed"])
if r["failed_rooms"]:
    parts.insert(0, "읽기 실패 방 %d개" % len(r["failed_rooms"]))
days = r.get("login_days_left")
if days is not None and days <= int(sys.argv[1]):
    parts.insert(0, "Claude 로그인 %s 만료, /login 필요" % ("오늘" if days < 1 else "%d일 뒤" % days))
print("카톡 채용공고 +%d건\t%s" % (r["added"], " · ".join(parts)))
' "$LOGIN_WARN_DAYS")
print -r -- "$message" >&3
