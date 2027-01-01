Freefall 한국어 음성 테스트 안내 (집 PC DESKTOP-G8GFJ5O)
=====================================================

설치 위치
- 소스: C:\AI-agents\freefall  (공식 저장소 v0.6.0, 커밋 fa158a33c32015ba89e0bc81e23e38678ca09824)
- 가상환경: C:\AI-agents\freefall\.venv  (Python 3.13.18, uv가 받은 CPython)
- 설정: %USERPROFILE%\.config\freefall\config.toml
- 음성 모델: %USERPROFILE%\.freefall\models\whisper-large-v3-turbo-quantized
- 실행기: C:\AI-agents\freefall\start-freefall-ko.ps1

설정 요약 (키 값은 파일에 없음)
- provider = vllm:qwen4
- decider = structured:vllm:qwen4   (판단 모델도 DGX. "vllm:qwen4" 단독은 decider 이름으로 쓸 수 없음)
- stt = whisper:turbo, stt_language = ko
- dry_run = true (기본 안전값 유지)
- [base_urls] vllm = https://<DGX 서버 주소>/v1
- [keys] vllm = DGX_API_KEY   (환경 변수 이름만 적음)

시작 전에 한 번
1. DGX 토큰을 사용자 환경 변수로 저장합니다. 값은 채팅에 붙여 넣지 마세요.
     setx DGX_API_KEY "<토큰>"
   저장한 뒤 터미널을 새로 엽니다.
2. 마이크 권한이 이미 허용되어 있습니다(확인함). 기본 입력은 헤드셋(MS-PS1CN)입니다.

시작
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1

미리보기만 (마우스/키보드를 움직이지 않음)
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -DryRun

글자로 명령하려면 (마이크를 쓰지 않음)
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -Text "메모장을 열고 안녕하세요 라고 입력해줘"
  미리보기와 같이 쓰려면 -DryRun 을 함께 붙입니다.

처음 실행 확인
- "Share whole screen & keep going? [y/N]" 가 나오면, 전체 화면이 DGX로 전송된다는 뜻입니다. 진행하려면 y.
- LIVE 모드에서는 "Type 'live' to continue:" 에 live 를 입력해야 실제 조작이 시작됩니다.

음성 방식 (아래 "누르고 말하기" 항목이 현재 동작입니다)
- Windows 명령줄의 --voice 는 눌러서 말하는 방식(push-to-talk)이 아닙니다.
- 마이크를 계속 듣고, 말이 끝나면(침묵) 이 PC의 whisper:turbo 가 한국어로 받아 적습니다.
- 푸시투톡 키는 macOS 앱 기능이라 이 Windows 소스 설치에는 없습니다.

중지
- Esc 를 1초 안에 두 번 누르면 실행이 멈춥니다.
- Ctrl+C 로도 종료할 수 있습니다.
- 실제 마우스나 키보드를 직접 움직이면 에이전트가 잠시 멈춥니다.

감독하 테스트 3가지 (대장님이 화면을 보면서)
1. "메모장을 열고 안녕하세요 라고 입력해줘"
2. "계산기를 열어서 47 곱하기 29를 계산해줘"   (결과는 1363)
3. "파일 탐색기로 다운로드 폴더를 열어줘"

주의
- 이 PC는 Smart App Control 이 켜져 있습니다. uv 가 만든 가상환경의 python.exe 는 차단되어, 표준 venv 로 다시 만들었습니다.
- 동시 요청은 DGX에서 1건이라 다른 작업과 겹치면 기다립니다.
- 테스트가 끝나면 창을 닫거나 Ctrl+C 로 종료하세요. 백그라운드 서비스는 설치하지 않았습니다.
수정 내용 (2027-01-01): 음성 판단 오류
- config.toml: reasoning_effort = "none", risk_timeout_s = 15.0, partial_every_s = 60.0
- src/freefall/audio/voice.py:170 음성 판단 대기 시간 5초 -> 15초
- src/freefall/brain/loop.py:284 에이전트 판단 대기 시간 8초 -> 20초
- src/freefall/decide/base.py:141 컴퓨터 명령과 일상적인 말을 구분하는 설명 추가
- 원본 백업: 각 수정 파일 옆의 .orig 파일
- 코드 변경 모음: C:\AI-agents\dgx-freefall-local.patch
- 변경 사항은 Freefall을 다시 시작해야 적용됩니다.
마이크 진단
- powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\samples\mic-diagnose.ps1
- 모델 준비 후 10초 동안 말합니다. 녹음 파일은 저장하지 않습니다.
- 실행 로그: C:\AI-agents\freefall\runs\<세션 ID>.jsonl
- Windows 명령줄에서 마이크를 열면 말을 감지했는지 화면에 표시됩니다.


누르고 말하기와 소음 기준 (2027-01-01 추가)
- 기본은 누르고 말하기입니다. F9 키를 누른 채로 말하고, 키를 떼면 조용해지기를 기다리지 않고 바로 인식합니다.
- F9 는 게임에서 잘 쓰지 않고, 한/영(오른쪽 Alt), 한자(오른쪽 Ctrl)와 겹치지 않습니다.
- F9 를 누르는 것은 사용자의 끼어들기로 보지 않습니다. 기본값에서는 F9 입력을 앞 창에도 보내지 않습니다.
- 0.25초보다 짧게 누르면 무시합니다. 키를 누르기 직전 0.3초도 함께 녹음합니다.
- 누르고 말하기에서는 키를 누른 것 자체를 "컴퓨터에게 하는 말"로 보고, 명령인지 판단하는 단계를 건너뜁니다.
- 키를 누른 동안의 주변 소리도 녹음됩니다. 아무 말 없이 누르면 인식 결과가 이상할 수 있습니다.

키 바꾸기
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -PttKey F8
  쓸 수 있는 키: F8, F9, F10, ScrollLock, Pause, XButton1(마우스 옆 버튼), XButton2(마우스 옆 버튼)
  계속 쓰려면 config.toml 의 ptt_key = "F9" 를 바꿉니다.

예전 방식 (말이 끝나고 조용해지면 인식)
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -NoPtt
  또는 config.toml 에서 ptt = false

F9 를 앞 창에도 보내려면
  ... -NoSuppress    또는 config.toml 에서 ptt_suppress = false

소음 기준 (-NoPtt 방식에서 사용)
  -VadFloorDb -45    이보다 큰 소리만 말소리 후보 (기본 -45)
  -VadMarginDb 18    배경 소음보다 이만큼 커야 말소리 (예전 기본 12, 지금 기본 18)
  -VadStartMs 250    이 시간 이상 이어져야 말소리로 시작 (예전 90)
  -VadMaxS 15        한 번에 듣는 최대 시간, 초 (예전 20)
  예: powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -NoPtt -VadFloorDb -35
  config.toml 이름: vad_min_db, vad_margin_db, vad_start_ms, vad_max_utterance_s
  실행기 옵션이 config.toml 보다 우선합니다.

화면 표시
- "F9 누르는 동안 듣는 중...", "인식 중...", "인식 결과: ..."
- 인식 결과는 runs\<세션 ID>.jsonl 에 type "voice" 로 남습니다.

도움말
  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -Help

확인한 것과 확인하지 않은 것
- 샘플 음성 파일과 키 누름을 흉내 낸 시험으로, 키를 떼면 바로 인식하고 한국어 문장이 나오는 것을 확인했습니다.
- -DryRun 시작 시 "push-to-talk F9" 와 마이크 안내가 나오는 것을 확인했습니다.
- 실제 F9 키를 눌렀을 때 앞 창에 전달되지 않는지, 실제 마이크로 말한 결과는 아직 확인하지 않았습니다.
- 마우스 움직임은 여전히 에이전트를 잠시 멈춥니다. 이번 변경은 그 동작을 바꾸지 않았습니다.


트레이 앱으로 실행 (2027-01-01 추가)
- 바탕 화면 또는 시작 메뉴의 "Freefall 한국어" 아이콘을 두 번 누릅니다. PowerShell 창은 뜨지 않습니다.
- 바로 가기: %USERPROFILE%\Desktop\Freefall 한국어.lnk
- 시작 메뉴: %USERPROFILE%\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Freefall 한국어.lnk
- 프로그램: C:\AI-agents\freefall\tray\freefall_tray.pyw  (.venv 의 pythonw.exe 로 실행)
- 아이콘: C:\AI-agents\freefall\tray\freefall-ko.ico
- 트레이 기록: C:\AI-agents\freefall\tray\tray.log
- 기존 PowerShell 실행기 start-freefall-ko.ps1 도 그대로 쓸 수 있습니다.

트레이 아이콘 메뉴 (작업 표시줄 오른쪽, 숨겨져 있으면 ^ 안)
- 상태 표시: 모드, 상태, Freefall 프로세스 번호
- 미리보기 모드: 기본값. 마우스와 키보드를 움직이지 않습니다.
- 실제 조작 모드: 확인 창에서 "예"를 눌러야 바뀝니다. live 를 입력하는 대신입니다.
- 중지: Freefall에 Ctrl+Break 를 보내 정상 종료합니다. Esc 두 번처럼 누르고 있던 키를 놓습니다.
- 로그 폴더 열기: C:\AI-agents\freefall\runs
- Windows 시작 시 자동 실행: 기본은 꺼짐. 켜면 시작 프로그램 폴더에 바로 가기를 만들고, 끄면 지웁니다.
- 종료: Freefall을 멈추고 트레이 앱을 닫습니다.

동작
- 시작하면 미리보기 모드로 Freefall 음성(F9 누르고 말하기)을 숨겨서 실행합니다.
- 모드를 바꾸면 Freefall을 멈추고 새 모드로 다시 시작합니다.
- 음성 명령 하나를 처리하면 Freefall이 끝나므로, 트레이 앱이 같은 모드로 다시 시작해 계속 듣습니다.
- 8초 안에 세 번 연속 끝나면 다시 시작하지 않고 오류를 알립니다.
- 알림: 시작, 듣는 중, 인식 결과, 실행 중, 질문(질문 내용), 작업 결과, 오류.
- 두 번 실행하면 두 번째는 "이미 실행 중"이라고 알리고 끝납니다.
- 트레이 앱이 끝나면 Freefall도 같이 끝나도록 묶었습니다.
- 전체 화면 공유 동의는 Freefall이 저장한 %USERPROFILE%\.freefall\cli-consent.json 을 그대로 봅니다. 이미 동의되어 있으면 묻지 않습니다. 동의가 없으면 확인 창을 띄우고, 예를 누를 때만 저장합니다.
- DGX_API_KEY 는 사용자 환경 변수에서 읽습니다. 값은 기록하지 않습니다.

확인한 것
- 바탕 화면 바로 가기로 시작했고, 콘솔 창은 보이지 않았습니다.
- 미리보기 모드로 Freefall이 시작됐습니다 (세션 기록 live=false).
- 시작 알림이 화면 오른쪽 아래에 표시됐습니다.
- 두 번째 실행은 새로 시작하지 않았습니다.
- Ctrl+Break 로 미리보기 Freefall이 끝났고, 트레이 앱이 다시 시작했습니다.
- 트레이 프로세스를 끝내자 Freefall 프로세스도 모두 끝났습니다.

확인하지 않은 것
- 트레이 메뉴를 마우스로 누르는 동작, 실제 조작 모드 확인 창, 자동 실행 켜기.
- 실제 목소리로 듣는 중, 인식 결과, 질문 알림.
- 트레이 아이콘이 작업 표시줄에 바로 보이는지, ^ 안에 숨는지.


상태 창 (2027-01-01 추가)
- 트레이 앱을 시작하면 화면 오른쪽 아래, 작업 표시줄 위에 작은 상태 창이 항상 위에 표시됩니다.
- 표시 내용: 모드(미리보기 초록, 실제 조작 빨강), 대기 중 (F9를 누른 채 말하세요), 듣는 중, 인식 중, 인식 결과, 계획·실행 중과 최근 명령, 질문, 완료/미완료와 이유, 오류, F9 누름/뗌 시각.
- 버튼: 중지, 모드 전환, 숨기기. 창을 오른쪽 클릭해도 같은 메뉴가 나옵니다. 창은 끌어서 옮길 수 있습니다.
- 트레이 메뉴의 "상태 창 보이기/숨기기" 로 다시 보이게 할 수 있습니다.
- 파일: C:\AI-agents\freefall\tray\overlay.py
- 이전 트레이 앱 백업: C:\AI-agents\freefall\tray\freefall_tray.pyw.before-overlay
- F9 누름/뗌은 C:\AI-agents\freefall\tray\tray.log 에 남습니다. 트레이 앱과 Freefall 양쪽에서 기록합니다.
- Windows 화면 캡처는 창을 제외할 수 없습니다(exclude_bundle_ids 는 macOS 전용). 상태 창도 모델이 보는 화면에 들어갑니다. 창을 작게 두었습니다.
- 마이크 소리 크기 막대는 넣지 않았습니다.

누르고 말하기 키 변경: Ctrl+Shift+Space (2027-01-01)
- 기본 키가 F9 에서 Ctrl+Shift+Space 로 바뀌었습니다. 세 키를 모두 누르고 있는 동안 녹음하고, 하나라도 떼면 바로 인식합니다.
- config.toml: ptt_key = "Ctrl+Shift+Space". F9 같은 단일 키도 계속 쓸 수 있습니다.
- 실행기: -PttKey Ctrl+Shift+Space 또는 -PttKey F9
- Ctrl+Shift 를 누른 상태에서 누른 Space 는 앞 창에 전달하지 않습니다. Ctrl 과 Shift 자체는 전달됩니다.
- 조합에 쓰는 Ctrl, Shift 와 조합 중의 Space 는 사용자 끼어들기로 보지 않습니다. 다른 키는 그대로 끼어들기입니다.
- 키는 키보드 후킹으로 읽습니다. 후킹으로 숨긴 Space 는 GetAsyncKeyState 로 보이지 않아서, 예전 F9 는 눌림이 기록되지 않았을 가능성이 큽니다.
- 시작할 때 tray.log 에 "PTT hook installed ok" 또는 "failed" 가 남습니다.
- 상태 창 아래 줄에 Ctrl+Shift+Space 누름/뗌 시각이 표시됩니다.
- 관리자 권한 창이 앞에 있으면 상태 창에 "관리자 창이 앞에 있으면 키를 못 읽습니다" 를 표시합니다.
- 백업: 바꾼 파일 옆의 .before-combo 파일
