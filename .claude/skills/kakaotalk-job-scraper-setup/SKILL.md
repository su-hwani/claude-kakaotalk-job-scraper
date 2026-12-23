---
name: kakaotalk-job-scraper-setup
description: "카톡 채용공고 스크랩(claude-kakaotalk-job-scraper)을 처음 설치해 달라고 할 때, 또는 스크랩할 카카오톡 채팅방·매일 스크랩 시각·리포트 폴더 같은 설정을 바꿔 달라고 할 때 사용한다. Triggers: 설치해줘, 셋업해줘, 처음 설정해줘, 채팅방 바꿔줘, 스크랩할 방 추가해줘, 스크랩 시각 바꿔줘, install, setup"
allowed-tools: Bash Read Edit Write AskUserQuestion
---

# 카톡 채용공고 스크랩 설치

## 개요

저장소의 `SETUP.md` 순서를 대신 진행하는 절차다. 명령은 모두 설치 폴더(이 저장소 루트)에서 `./install.sh` 로 하고,
사람마다 다른 값은 `config.json` 에만 쓴다. 사람이 정할 것은 AskUserQuestion 으로 묻고,
**macOS 권한 스위치와 확인 창은 사용자가 직접 누르게 안내만 한다.**

## 설치 순서

| 단계 | 할 일 |
|---|---|
| 1 | `./install.sh doctor`. `config.json`·`rooms` 를 뺀 ❌ 항목은 해결 방법을 알려 주고, 해결될 때까지 다음으로 가지 않는다 |
| 2 | 설치 폴더가 `~/Desktop`·`~/Documents`·`~/Downloads` 아래면, 폴더 접근 제한 때문에 자동 실행이 막힐 수 있다고 알리고 홈 바로 아래(`~/kakaotalk-job-scraper`)로 옮길지 묻는다. 옮기면 새 위치에서 이어 간다 |
| 3 | `config.json` 이 없으면 `cp config.example.json config.json`. doctor 가 claude 를 못 찾았으면 `which claude` 결과를 `claude_path` 에 쓴다 |
| 4 | `./install.sh build` |
| 5 | 채팅 목록 받기와 권한 켜기 (아래 절) |
| 6 | 읽을 방 고르기 (아래 절) → `config.json` 의 `rooms` 에 쓴다 |
| 7 | 나머지 설정 묻기 (아래 절) → `config.json` 에 쓴다 |
| 8 | 첫 스크랩을 언제부터 읽을지 묻는다: 「하루 전부터 (기본)」·「3일 전부터」·직접 입력. 기본이 아니면 `./install.sh set-start "YYYY-MM-DD HH:MM"` |
| 9 | `./install.sh load` 후 `./install.sh install-skill` |
| 10 | 첫 스크랩 확인 (아래 절) |
| 11 | 마무리 보고: 리포트 주소, 「지금 스크랩해줘」 같은 평소 사용법, 켜 둔 권한 목록 |

### 5. 채팅 목록 받기와 권한 켜기

`./install.sh list-rooms` 를 Bash `run_in_background: true` 로 실행하고 끝나기를 기다린다. 4분까지 걸린다.

| 출력 | 대응 |
|---|---|
| `"rooms": [...]` | 성공. 6단계로 |
| `"error": "noAccessibility"` | `open "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_Accessibility"` 로 설정 화면을 연다. 「개인정보 보호 및 보안 > 기기 제어 및 데이터 접근」(macOS 15 이하는 「손쉬운 사용」)에서 **KakaoJobScraper** 를 켜 달라고 한다. 목록에 없으면 `+` 와 `⌘⇧G` 로 설치 폴더의 `KakaoJobScraper.app` 을 추가하게 한다. 켰다고 하면 다시 실행한다 |
| `"error": "kakaoNotRunning"` | 카카오톡을 열고 로그인해 달라고 한 뒤 다시 실행한다 |
| `"error": "readerFailed"` 또는 시간 초과 | 「System Events 제어」 확인 창을 2분 안에 허용하지 않았을 수 있다. 창이 뜨면 허용해 달라고 하고 다시 실행한다 |

이미 켜 둔 권한이 있는데도 noAccessibility 가 나오면, 앱을 다시 빌드해 서명이 바뀐 것이다. 스위치를 껐다 켜는 것으로는 안 되고, 목록에서 `−` 로 지운 뒤 다시 추가해야 한다.

### 6. 읽을 방 고르기

`state/chat-rooms.json` 의 `rooms` 중 `members` 가 숫자인 방(단체·오픈채팅)만 후보로 쓴다.
**1:1 방(`members` 가 null)의 이름은 화면에 출력하지도, 질문에 넣지도 않는다.** 친구 이름이 들어 있다.

1. 이름에 `채용`·`공고`·`구인`·`취업`·`이직`·`커리어`·`개발자`·`잡`·`job`·`hiring`·`recruit` 가 든 방을 먼저 후보로 뽑는다
2. AskUserQuestion 을 `multiSelect: true` 로 묻는다. 질문 하나에 선택지가 4개까지라, 후보를 4개씩 나눠 질문을 여러 개(최대 4개) 만든다. 선택지 설명에 인원수를 적는다
3. 후보가 16개를 넘거나 원하는 방이 없으면 「Other」 에 방 이름 일부를 적게 한다. 그 글자가 든 단체방을 찾아 다시 묻는다
4. 고른 방의 `title` 을 **한 글자도 바꾸지 않고** `rooms` 에 쓴다. 이모지·공백까지 같아야 방을 찾는다

공고만 올라오는 방(대화 금지 방)이 가장 잘 맞는다고 알려 준다. 대화가 많은 방은 공고를 골라내는 비용이 더 든다.

### 7. 나머지 설정 묻기

질문 하나에 한 항목씩, 기본값을 첫 선택지로 둔다.

| 항목 | 선택지 | `config.json` |
|---|---|---|
| 매일 정해진 시각 스크랩 | 「08:00 (기본)」·「끄기 — 잠금 해제·로그인 때만」·직접 입력 | `daily_time`: `"HH:MM"` 또는 `null` |
| 리포트 바로가기 폴더 | 「~/Downloads/카톡 채용공고 (기본)」·직접 입력 | `output_dir` |
| 포트 | doctor 가 포트 충돌을 알렸을 때만 묻는다. 「8766」·「8780」·직접 입력 | `port` |

기본값을 고른 항목은 `config.json` 에 적지 않아도 된다(`config.example.json` 값을 쓴다).

### 10. 첫 스크랩 확인

`./kjd.py scrap` 을 Bash `run_in_background: true` 로 실행한다.

| 종료 코드 · 출력 | 대응 |
|---|---|
| 0 | 추가 건수와 새 공고 표, 리포트 주소를 보여 준다 |
| 2 · 「이미 실행 중」 | 9단계 `load` 가 시작한 첫 스크랩이 도는 중이다. 2~3분 뒤 `./kjd.py new` |
| 1 · 「권한 없음」 | 5단계 권한 안내로 돌아간다 |
| 그 밖의 실패 | `state/logs/<오늘 날짜>.log` 를 읽고 원인을 알린다 |

처음 스크랩할 때 「다운로드 폴더 접근」과 「알림」 확인 창이 뜨면 허용해 달라고 미리 알린다.

## 설정만 바꿀 때

| 요청 | 할 일 |
|---|---|
| 읽을 방 추가·삭제 | 5·6단계를 다시 하고 `rooms` 를 고친다. 새 방은 다음 스크랩 때 하루 전부터 읽는다 |
| 매일 스크랩 시각, 포트 | 7단계 질문 → `config.json` 수정 → `./install.sh load` |
| 바로가기 폴더 | 7단계 질문 → `config.json` 수정. 다음 스크랩부터 적용 |

## 하지 않는 것

| 하지 않는 것 | 이유 |
|---|---|
| 권한 스위치를 켜거나 확인 창을 대신 누르기 | 보안 권한은 사용자가 직접 승인해야 한다 |
| 컴퓨터 조작 도구로 카카오톡을 열거나 키 입력 | 키 입력이 그 순간 앞에 있는 앱으로 간다. 카카오톡은 `install.sh`·`kjd.py` 를 거쳐서만 다룬다 |
| `config.json`·`state/`·`KakaoJobScraper.app`·`watcher`·`icon.png` 를 git 에 커밋 | 채팅방 이름과 스크랩한 공고 같은 개인 정보다. `.gitignore` 에 이미 있다 |
| 1:1 채팅방 이름을 출력하거나 질문에 넣기 | 친구 이름이 들어 있다 |
