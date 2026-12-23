# CLAUDE.md

Mac 카카오톡의 채용공고방을 macOS 접근성 API 로 읽어, 새 채용공고를 누적 리포트(`http://127.0.0.1:8765/`)에 쌓는 도구다.
사람용 설명은 `README.md`, 설치 순서는 `SETUP.md`.

## 이 폴더에서 요청을 받으면

| 요청 | 따를 것 |
|---|---|
| 설치해줘 · 셋업 · 채팅방이나 스크랩 시각 바꿔줘 | `.claude/skills/kakaotalk-job-scraper-setup/SKILL.md` |
| 지금 스크랩해줘 · 새 공고 · 상태 바꿔줘 | 설치 뒤라면 `skills/kakaotalk-job-scraper/SKILL.md` 와 같은 방법으로 `./kjd.py` 를 쓴다 |
| 코드 수정 | 아래 규칙 |

## 개인 정보

- 사람마다 다른 값(읽을 채팅방, claude 위치, 폴더, 포트)은 `config.json` 에만 둔다. 코드에 경로·이름을 박지 않는다
- `config.json`·`state/`(공고 데이터·기록·채팅 목록)·`KakaoJobScraper.app`·`watcher`·`icon.png` 는 커밋하지 않는다
- 1:1 채팅방 이름은 출력하지 않는다

## 코드 규칙

- 파이썬은 macOS 기본 `/usr/bin/python3`(3.9)에서 돌아야 한다. 표준 라이브러리만 쓴다
- 카카오톡에 키를 보낼 때는 `CGEventPostToPid` 로 카카오톡 프로세스에만 보낸다. 전역 키 입력(`System Events keyCode`)은 그 순간 앞에 있는 앱에 들어간다
- JXA 에서 창은 `windows.byName()` 으로 가리킨다. `windows[i]` 는 쓸 때마다 순번을 다시 계산해 창이 열리고 닫히면 다른 창을 가리킨다
- 저장소(`state/store.json`) 쓰기는 `store.locked()` 안에서만 한다
- 테스트: `/usr/bin/python3 -m unittest discover -s tests`
