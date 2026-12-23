// 카카오톡 채팅방 창을 macOS 접근성 API 로 읽어, 지정한 날짜 이후 메시지를 JSON 으로 출력한다.
//
// 사용법: osascript -l JavaScript reader.js <since:YYYY-MM-DD> <방 이름> [<방 이름> ...]
// 출력:   {"locked": bool, "rooms": [{room, ok, error, opened, rowsLoaded, reachedSince, messages: [...]}]}
//
// 채팅 목록: osascript -l JavaScript reader.js --rooms
// 출력:   {"rooms": [{title, members, last}]}  — members 는 단체·오픈채팅방 인원수, 1:1 방은 null
//
// 카카오톡을 앞으로 가져오지 않는다. 방은 채팅 목록 행을 고른 뒤 카카오톡 프로세스에만 엔터를
// 보내 열고, 스크롤·읽기는 창이 뒤에 있어도 동작한다. 화면이 잠겨 있을 때 이 방식이 통하는지는
// 확인하지 못했으므로, 잠겨 있으면 방을 열지 않고 needsOpen 으로 돌려준다.

ObjC.import("CoreGraphics");
ObjC.import("ApplicationServices");
ObjC.import("AppKit");

const SE = Application("System Events");
const TIME_RE = /(오전|오후)\s*(\d{1,2}):(\d{2})/;
const HELP_DATE_RE = /(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})/;

function kakao() {
  return SE.processes.byName("KakaoTalk");
}

function screenLocked() {
  const ref = $.CGSessionCopyCurrentDictionary();
  if (!ref) return true;
  const d = ObjC.deepUnwrap(ObjC.castRefToObject(ref));
  return !!(d && d.CGSSessionScreenIsLocked);
}

function isoFromHelp(help) {
  const m = HELP_DATE_RE.exec(String(help || ""));
  if (!m) return null;
  return `${m[1]}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}`;
}

function to24h(ampm, h, mm) {
  let hour = Number(h);
  if (ampm === "오후" && hour !== 12) hour += 12;
  if (ampm === "오전" && hour === 12) hour = 0;
  return `${String(hour).padStart(2, "0")}:${mm}`;
}

// 창은 반드시 이름으로 가리킨다. JXA 의 windows[i] 는 쓸 때마다 순번을 다시 계산하므로
// 방을 열고 닫아 창 순서가 바뀌면 다른 창을 가리키거나 범위를 벗어난다.
function findWindow(room) {
  const p = kakao();
  return p.windows.name().includes(room) ? p.windows.byName(room) : null;
}

// 키 입력은 카카오톡 프로세스에만 보낸다. 전역으로 보내면 그 순간 앞에 있는 앱(다른 메신저의
// 입력창 등)에 엔터가 들어간다. 백그라운드 앱이 카카오톡을 앞으로 가져오라고 요청해도 macOS 가
// 무시하는 경우가 있어서, 전역 엔터는 실제로 시스템 설정 창에 들어간 적이 있다.
function pressReturnInKakao() {
  const apps = $.NSRunningApplication.runningApplicationsWithBundleIdentifier("com.kakao.KakaoTalkMac");
  if (!apps.count) throw new Error("카카오톡 프로세스 없음");
  const pid = apps.firstObject.processIdentifier;
  $.CGEventPostToPid(pid, $.CGEventCreateKeyboardEvent(null, 36, true));
  $.CGEventPostToPid(pid, $.CGEventCreateKeyboardEvent(null, 36, false));
}

function mainWindow() {
  const p = kakao();
  return p.windows.name().includes("카카오톡") ? p.windows.byName("카카오톡") : null;
}

function findChatRow(main, room) {
  if (!main) return null;
  for (const row of main.scrollAreas[0].tables[0].rows()) {
    try {
      if (String(row.uiElements[0].staticTexts[0].value()) === room) return row;
    } catch (e) {}
  }
  return null;
}

function openRoom(room) {
  const p = kakao();
  let main = mainWindow();
  let target = findChatRow(main, room);
  if (!target) {
    // 메인 창이 닫혀 있거나 친구 탭이면 채팅 목록 표가 없다
    try { p.menuBars[0].menuBarItems.byName("창").menus[0].menuItems.byName("채팅").click(); } catch (e) {}
    delay(1);
    main = mainWindow();
    target = findChatRow(main, room);
  }
  if (!target) throw new Error("채팅 목록에서 방을 찾지 못함");

  // 표에 포커스가 없으면 선택을 바꿔도 엔터가 이전에 고른 방을 연다
  const table = main.scrollAreas[0].tables[0];
  try { main.attributes.byName("AXMain").value = true; } catch (e) {}
  try { table.attributes.byName("AXFocused").value = true; } catch (e) {}
  target.selected = true;
  delay(0.3);
  if (!target.selected()) throw new Error("채팅 목록에서 방을 선택하지 못함");

  const before = p.windows.name();
  pressReturnInKakao();
  let win = null;
  for (let i = 0; i < 20 && !win; i++) {
    delay(0.25);
    win = findWindow(room);
  }
  if (!win) {
    for (const name of p.windows.name()) {
      if (!before.includes(name) && name !== "Window") closeWindow(p.windows.byName(name));
    }
    throw new Error("방 창이 열리지 않음");
  }
  return win;
}

function closeWindow(win) {
  try {
    win.buttons.whose({ description: "닫기 버튼" })[0].click();
  } catch (e) {}
}

// 표 앞쪽(가장 오래된 쪽)에서 처음 만나는 날짜. 날짜 툴팁은 시각 텍스트에만 붙는다.
function earliestLoadedDate(table) {
  const n = table.rows.length;
  for (let i = 0; i < Math.min(n, 60); i++) {
    let helps;
    try { helps = table.rows[i].uiElements[0].uiElements.help(); } catch (e) { continue; }
    for (const h of helps) {
      const d = isoFromHelp(h);
      if (d) return d;
    }
  }
  return null;
}

// 스크롤을 맨 위로 올리면 카카오톡이 과거 메시지를 50개씩 더 불러온다. 창이 뒤에 있어도 된다.
function loadUntil(win, since) {
  const area = win.scrollAreas[0];
  const table = area.tables[0];
  const bar = area.scrollBars[0];
  let prev = table.rows.length;
  let stagnant = 0;
  for (let i = 0; i < 60; i++) {
    const earliest = earliestLoadedDate(table);
    if (earliest && earliest < since) return true;
    bar.value = 0;
    delay(1.2);
    const n = table.rows.length;
    if (n > prev) {
      prev = n;
      stagnant = 0;
    } else if (++stagnant >= 3) {
      return false;
    }
  }
  return false;
}

// 이모티콘 패널도 창 이름이 "Window" 라서, 「…님의 메시지」 제목이 붙은 창만 전문 창으로 본다
function findViewer() {
  const p = kakao();
  const names = p.windows.name();
  for (let i = 0; i < names.length; i++) {
    if (names[i] !== "Window") continue;
    const w = p.windows[i];
    try {
      if (w.staticTexts.value().some((s) => /님의 메시지$/.test(String(s)))) return w;
    } catch (e) {}
  }
  return null;
}

// 긴 메시지는 말풍선에 500자까지만 들어 있고 끝이 "…" 이다. 「전체보기」 버튼을 누르면
// 카카오톡을 앞으로 가져오지 않고 전문 창이 열린다.
function readFullText(cell) {
  cell.buttons.whose({ description: "버튼" })[0].actions.byName("AXPress").perform();
  let viewer = null;
  for (let i = 0; i < 12 && !viewer; i++) {
    delay(0.25);
    viewer = findViewer();
  }
  if (!viewer) return null;
  try {
    return String(viewer.scrollAreas[0].textAreas[0].value());
  } finally {
    try { viewer.buttons.whose({ subrole: "AXCloseButton" })[0].click(); } catch (e) {}
  }
}

function readRow(row) {
  const cell = row.uiElements[0];
  const roles = cell.uiElements.role();
  if (!roles.includes("AXTextArea") && !roles.includes("AXImage")) return null;

  const descs = cell.uiElements.description();
  const helps = cell.uiElements.help();
  const values = cell.uiElements.value();

  let date = null;
  let time = null;
  let hasProfile = false;
  let hasImage = false;
  const bodies = [];
  for (let i = 0; i < roles.length; i++) {
    if (roles[i] === "AXButton" && descs[i] === "프로필") hasProfile = true;
    if (roles[i] === "AXImage" && descs[i] === "이미지") hasImage = true;
    if (roles[i] === "AXStaticText") {
      const m = TIME_RE.exec(String(values[i] || ""));
      if (m) time = to24h(m[1], m[2], m[3]);
      const d = isoFromHelp(helps[i]);
      if (d) date = d;
    }
    if (roles[i] === "AXTextArea" && values[i]) bodies.push(String(values[i]));
  }

  // 입장·퇴장 안내 같은 시스템 메시지는 말풍선 이미지 없이 텍스트만 있다
  const system = !hasImage && !hasProfile && time === null;
  if (system) return null;

  let truncated = false;
  if (bodies.length === 1 && bodies[0].endsWith("…") &&
      roles.some((r, i) => r === "AXButton" && descs[i] === "버튼")) {
    let full = null;
    try { full = readFullText(cell); } catch (e) {}
    if (full) bodies[0] = full;
    else truncated = true;
  }

  return {
    date,
    time,
    body: bodies.join("\n"),
    media: bodies.length === 0,
    truncated,
  };
}

function readMessages(win, since) {
  const table = win.scrollAreas[0].tables[0];
  const rows = table.rows();
  const collected = [];
  for (let i = rows.length - 1; i >= 0; i--) {
    let msg;
    try { msg = readRow(rows[i]); } catch (e) { continue; }
    if (!msg) continue;
    if (msg.date && msg.date < since) break;
    collected.push(msg);
  }
  collected.reverse();

  // 카카오톡은 같은 사람이 같은 분에 연달아 보낸 말풍선 묶음의 마지막에만 시각(과 날짜 툴팁)을 단다.
  // 그래서 시각이 없는 메시지는 뒤따르는 메시지의 시각·날짜를 이어받는다.
  let nextDate = null;
  let nextTime = null;
  for (let i = collected.length - 1; i >= 0; i--) {
    const m = collected[i];
    if (m.time) {
      nextTime = m.time;
      nextDate = m.date || nextDate;
    } else {
      m.time = nextTime;
      if (!m.date) m.date = nextDate;
    }
  }
  let lastDate = null;
  for (const m of collected) {
    if (m.date) lastDate = m.date;
    else m.date = lastDate || since;
  }
  return collected;
}

function localStamp(d) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

// readAt 은 다음 스크랩의 시작 시각이 된다. 읽는 도중 올라온 메시지는 다음 스크랩이 다시 읽고,
// 이미 처리한 메시지는 digest.py 가 걸러 내므로 겹치지 않는다.
function readRoom(room, since, locked) {
  const result = { room, ok: false, error: null, opened: false, rowsLoaded: 0, reachedSince: false,
                   readAt: localStamp(new Date()), messages: [] };
  let win = findWindow(room);
  if (!win) {
    if (locked) {
      result.error = "needsOpen";
      return result;
    }
    win = openRoom(room);
    result.opened = true;
  }
  try {
    result.reachedSince = loadUntil(win, since);
    result.rowsLoaded = win.scrollAreas[0].tables[0].rows.length;
    result.messages = readMessages(win, since);
    result.ok = true;
  } finally {
    try { win.scrollAreas[0].scrollBars[0].value = 1; } catch (e) {}
    if (result.opened) closeWindow(win);
  }
  return result;
}

// 설치할 때 읽을 방을 고르도록 채팅 목록을 돌려준다. 행의 첫 텍스트가 방 이름이고, 단체·오픈채팅방은
// 그다음에 인원수가 온다(1:1 방은 바로 마지막 메시지 시각이 온다).
function listRooms() {
  try { kakao().menuBars[0].menuBarItems.byName("창").menus[0].menuItems.byName("채팅").click(); } catch (e) {}
  delay(1);
  const main = mainWindow();
  if (!main) throw new Error("카카오톡 메인 창을 찾지 못함");
  // 행마다 따로 물으면 수백 번 왕복해 몇 분이 걸린다. 표 전체의 텍스트를 한 번에 받는다.
  const out = [];
  for (const cells of main.scrollAreas[0].tables[0].rows.uiElements.staticTexts.value()) {
    const texts = (cells[0] || []).map(String);
    if (!texts.length || !texts[0]) continue;
    const members = texts.length >= 3 && /^\d+$/.test(texts[1]) ? Number(texts[1]) : null;
    out.push({ title: texts[0], members, last: (members === null ? texts[1] : texts[2]) || "" });
  }
  return out;
}

function run(argv) {
  const listMode = argv[0] === "--rooms";
  const [since, ...rooms] = argv;
  if (!listMode && (!/^\d{4}-\d{2}-\d{2}$/.test(since || "") || rooms.length === 0)) {
    throw new Error("usage: reader.js <YYYY-MM-DD> <room> [room...] | reader.js --rooms");
  }
  // 권한이 없으면 시스템 설정으로 안내하는 창을 띄우고 돌아간다. 호출 쪽이 잠시 뒤 다시 부른다.
  const prompt = $.NSDictionary.dictionaryWithObjectForKey($.kCFBooleanTrue, "AXTrustedCheckOptionPrompt");
  if (!$.AXIsProcessTrustedWithOptions(prompt)) {
    return JSON.stringify({ locked: screenLocked(), error: "noAccessibility", rooms: [] });
  }
  if (!kakao().exists()) {
    return JSON.stringify({ locked: screenLocked(), error: "kakaoNotRunning", rooms: [] });
  }
  if (listMode) return JSON.stringify({ rooms: listRooms() });
  const locked = screenLocked();
  const out = { locked, rooms: [] };
  for (const room of rooms) {
    try {
      out.rooms.push(readRoom(room, since, locked));
    } catch (e) {
      out.rooms.push({ room, ok: false, error: String(e.message || e), messages: [] });
    }
  }
  return JSON.stringify(out);
}
