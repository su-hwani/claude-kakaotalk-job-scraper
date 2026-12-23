// 로그인, 잠자기에서 깸, 화면 잠금 해제 때마다 KakaoJobScraper.app 을 열어 스크랩하게 한다.
// 맥북은 대개 덮개를 닫았다 여는 식으로 쓰므로, 여는 순간 지난 스크랩 이후의 공고를 가져오게 한다.
// 방금 스크랩했거나 화면이 잠겨 있으면 run.sh 가 바로 끝내므로 여기서는 아무것도 판단하지 않는다.
//
// 빌드: install.sh build. 실행 파일이 있는 폴더(설치 폴더)를 기준으로 동작한다.

import AppKit

let base = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent().path

func trigger(_ reason: String) {
    FileManager.default.createFile(atPath: base + "/state/trigger", contents: nil)
    let open = Process()
    open.executableURL = URL(fileURLWithPath: "/usr/bin/open")
    open.arguments = ["-g", base + "/KakaoJobScraper.app"]
    do {
        try open.run()
        fputs("\(Date()) trigger: \(reason)\n", stderr)
    } catch {
        fputs("\(Date()) trigger 실패 (\(reason)): \(error)\n", stderr)
    }
}

DistributedNotificationCenter.default().addObserver(
    forName: Notification.Name("com.apple.screenIsUnlocked"), object: nil, queue: .main
) { _ in trigger("unlock") }

NSWorkspace.shared.notificationCenter.addObserver(
    forName: NSWorkspace.didWakeNotification, object: nil, queue: .main
) { _ in trigger("wake") }

trigger("login")
RunLoop.main.run()
