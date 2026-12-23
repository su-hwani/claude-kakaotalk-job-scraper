-- KakaoJobScraper.app 의 원본. 기기 제어·자동화·다운로드 폴더 권한을 이 앱 하나에만 주기 위한 껍데기다.
-- install.sh build 가 이 파일로 앱을 만든다. 앱은 설치 폴더 안에 있고, 같은 폴더의 run.sh 를 부른다.
--
-- state/trigger 가 있으면 그 내용대로 실행하고 지운다.
--   빈 파일  스크랩 (launchd·watcher 가 만든다)
--   force    직전 스크랩 후 10분이 안 지났어도 스크랩 (install.sh run-now)
--   rooms    채팅 목록을 state/chat-rooms.json 에 쓴다 (install.sh list-rooms)
-- trigger 없이 열리면(알림을 누르거나 앱을 더블클릭) 리포트 화면을 연다.

on run
	set appPath to POSIX path of (path to me)
	set baseDir to do shell script "dirname " & quoted form of appPath
	set triggerPath to quoted form of (baseDir & "/state/trigger")
	set runScript to quoted form of (baseDir & "/run.sh")
	set mode to do shell script "if [ -e " & triggerPath & " ]; then cat " & triggerPath & "; rm -f " & triggerPath & "; echo ' TRIGGERED'; else echo MANUAL; fi"
	if mode ends with "TRIGGERED" then
		set extraArgs to ""
		if mode starts with "force" then set extraArgs to " --force"
		if mode starts with "rooms" then set extraArgs to " --list-rooms"
		set output to do shell script runScript & extraArgs
		if output contains tab then
			set AppleScript's text item delimiters to tab
			set parts to text items of output
			set AppleScript's text item delimiters to ""
			display notification (item 2 of parts) with title (item 1 of parts)
		end if
	else
		do shell script runScript & " --open-latest"
	end if
end run
