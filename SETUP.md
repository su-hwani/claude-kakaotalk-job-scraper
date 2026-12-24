# 처음 설치 사용설명서

이 문서의 순서대로 하면 설치가 끝납니다. 직접 해도 되고, **Claude Code 에게 맡겨도 됩니다.**
Claude 에게 맡기면 이 순서를 대신 진행하면서, 사람이 정해야 하는 것(읽을 채팅방, 매일 스크랩할 시각 등)은 물어봅니다.
macOS 권한 스위치와 확인 창은 어느 쪽이든 직접 눌러야 합니다.

## 0. 준비물

| 준비물 | 확인 방법 |
|---|---|
| macOS 13 이상 | 메뉴 막대  > 이 Mac 에 관하여 |
| Mac 용 카카오톡, 로그인 상태 | 카카오톡을 열어 채팅 목록이 보이면 됩니다. 읽을 채팅방에 미리 들어가 있어야 합니다 |
| Claude Code, 로그인 상태 | 터미널에서 `claude auth status` 를 실행해 `"loggedIn": true` 가 나오면 됩니다 |
| 명령줄 도구 | 터미널에서 `xcode-select -p`. 경로가 안 나오면 `xcode-select --install` |

## 1. 내려받기

홈 폴더 바로 아래에 받습니다. 데스크탑·문서·다운로드 폴더 안은 macOS 폴더 접근 제한 때문에 자동 실행이 막힐 수 있어 피합니다.

```bash
git clone https://github.com/su-hwani/claude-kakaotalk-job-scraper.git ~/kakaotalk-job-scraper
cd ~/kakaotalk-job-scraper
```

## 2. Claude 에게 맡기기 (권장)

```bash
cd ~/kakaotalk-job-scraper
claude
```

Claude Code 가 열리면 「설치해줘」라고 입력합니다.

- 이 폴더의 설치 스킬(`.claude/skills/kakaotalk-job-scraper-setup`)이 아래 3~10단계를 진행합니다
- 중간에 권한 안내가 나오면 4단계 「권한 켜기」대로 켜면 됩니다

직접 설치하려면 아래 3단계부터 따라 합니다.

## 3. 준비물 점검과 설정 파일 만들기

```bash
./install.sh doctor
cp config.example.json config.json
```

`doctor` 가 ❌ 로 알려 주는 항목을 해결합니다. 아직 `config.json`·`rooms` 관련 ❌ 는 괜찮습니다(5단계에서 채웁니다).

`claude` 를 찾지 못했다고 나오면 `which claude` 결과를 `config.json` 의 `claude_path` 에 적습니다.

## 4. 앱 만들기와 권한 켜기

```bash
./install.sh build
./install.sh list-rooms
```

`build` 는 설치 폴더 안에 `KakaoJobScraper.app`(권한을 받는 앱)과 `watcher`(잠금 해제 감지)를 만듭니다.
`list-rooms` 는 그 앱으로 카카오톡 채팅 목록을 읽습니다. **처음에는 권한이 없어서** `{"error": "noAccessibility"}` 가 나오고 권한 안내 창이 뜹니다.

### 권한 켜기

| macOS 버전 | 위치 |
|---|---|
| macOS 26 이상 | 시스템 설정 > 개인정보 보호 및 보안 > **기기 제어 및 데이터 접근** |
| macOS 15 이하 | 시스템 설정 > 개인정보 보호 및 보안 > **손쉬운 사용** |

1. 목록에서 **KakaoJobScraper** 스위치를 켭니다. 목록에 없으면 아래 `+` 를 누르고 `⌘⇧G` 로 설치 폴더의 `KakaoJobScraper.app` 을 고릅니다
2. 다시 `./install.sh list-rooms` 를 실행합니다
3. 「KakaoJobScraper이(가) System Events을(를) 제어하려고 합니다」 창이 뜨면 **허용**을 누릅니다. 2분 안에 누르지 않으면 실패하니 다시 실행합니다

채팅방 이름이 담긴 목록이 출력되면 성공입니다. 목록은 `state/chat-rooms.json` 에도 저장됩니다.

> `./install.sh build` 를 다시 하면(아이콘을 바꿀 때 등) 앱 서명이 바뀌어 권한이 풀립니다. 스위치가 켜져 보여도 실제로는 꺼진 상태라,
> 목록에서 KakaoJobScraper 를 `−` 로 지우고 `+` 로 다시 추가해야 합니다. 스위치를 껐다 켜는 것만으로는 안 됩니다.

## 5. 읽을 채팅방 고르기

`state/chat-rooms.json` 에서 읽을 방의 `title` 을 골라 `config.json` 의 `rooms` 에 **글자 그대로** 적습니다.

```json
{
  "rooms": ["IT 개발자 채용공고방", "신입 개발자 공고 공유방"]
}
```

- `members` 가 숫자인 것이 단체·오픈채팅방입니다
- 공고만 올라오는 방(대화 금지 방)이 가장 잘 맞습니다
- 대화가 많은 방도 되지만, 공고를 골라내는 비용이 더 듭니다

## 6. 나머지 설정 (선택)

`config.json` 에 필요한 것만 적습니다. 적지 않은 항목은 `config.example.json` 의 기본값을 씁니다.

| 항목 | 기본값 | 바꾸는 경우 |
|---|---|---|
| `daily_time` | `"08:00"` | 매일 다른 시각에 스크랩하고 싶을 때. 끄려면 `null` |
| `output_dir` | `"~/Downloads/카톡 채용공고"` | 리포트 바로가기 파일을 다른 폴더에 두고 싶을 때 |
| `port` | `8765` | `doctor` 가 포트를 다른 프로그램이 쓴다고 알릴 때 |
| `model` | `"sonnet"` | 공고를 골라낼 Claude 모델을 바꾸고 싶을 때 |

## 7. 첫 스크랩을 언제부터 읽을지 (선택)

정하지 않으면 **하루 전부터** 읽습니다. 더 앞부터 읽고 싶으면 등록(8단계) 전에 시각을 정합니다.

```bash
./install.sh set-start "2026-01-01 09:00"
```

카카오 서버는 확인하지 않은 메시지를 2~3일만 보관합니다. 그래서 Mac 카카오톡을 켜 두지 않았던 기간은 앞으로 당겨도 읽을 메시지가 없습니다.

## 8. 자동 실행 등록과 스킬 설치

```bash
./install.sh load
./install.sh install-skill
```

`load` 는 세 가지를 등록합니다. 등록하는 순간 감지기가 첫 스크랩을 시작합니다.
- 잠금 해제·깸·로그인 감지기
- 매일 정한 시각의 스크랩
- 리포트 서버

`install-skill` 은 평소에 쓰는 Claude 스킬을 `~/.claude/skills/kakaotalk-job-scraper` 에 설치합니다. 어느 폴더에서 Claude Code 를 열어도 「지금 스크랩해줘」를 알아듣게 됩니다.

## 9. 첫 스크랩 확인

```bash
./kjd.py scrap
```

- 「이미 실행 중」이 나오면 8단계에서 시작된 첫 스크랩이 도는 중입니다. 2~3분 뒤 `./kjd.py new` 로 결과를 봅니다
- 처음 스크랩할 때 **다운로드 폴더 접근**과 **알림** 확인 창이 뜨면 허용합니다
- 끝나면 「카톡 채용공고 +N건」 알림이 뜹니다. 누르면 리포트 화면이 열립니다

## 10. 잘 됐는지 확인

| 확인할 것 | 방법 |
|---|---|
| 리포트 화면 | `./kjd.py open` 또는 브라우저로 `http://127.0.0.1:8765/` |
| 바로가기 파일 | `~/Downloads/카톡 채용공고/카톡-채용공고-리포트.html` |
| 자동 실행 | 잠자기 후 깨워 잠금을 풀고 몇 분 뒤 `./kjd.py new` |
| 실행 기록 | `state/logs/<오늘 날짜>.log` |

## 설정 바꾸기

| 바꿀 것 | 방법 |
|---|---|
| 읽을 방 추가·삭제 | `./install.sh list-rooms` 로 이름 확인 → `config.json` 의 `rooms` 수정. 새 방은 다음 스크랩 때 하루 전부터 읽습니다 |
| 매일 스크랩 시각, 포트 | `config.json` 수정 후 `./install.sh load` |
| 바로가기 폴더 | `config.json` 수정. 다음 스크랩부터 적용됩니다 |

Claude Code 를 이 폴더에서 열고 「채팅방 바꿔줘」라고 해도 됩니다.

## 지우기

```bash
./install.sh uninstall
```

자동 실행·서버·스킬이 해제됩니다. 공고 데이터(`state/`)는 남깁니다. 시스템 설정의 권한 목록에서 KakaoJobScraper 를 지우고, 폴더를 지우면 끝입니다.
