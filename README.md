# Freefall 한국어판 (freefall-ko)

[English](README.en.md) | [상세 설정 및 사용 기록(README-KO.txt)](README-KO.txt)

이 저장소는 [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) **v0.6.0**(커밋 [fa158a3](https://github.com/walidboulanouar/freefall/commit/fa158a33c32015ba89e0bc81e23e38678ca09824), MIT 라이선스)에 한국어와 Windows용 기능을 추가한 비공식 포크다. 원본 프로젝트의 공식 배포판이 아니다. 원본 문서와 라이선스는 [README.en.md](README.en.md), [LICENSE](LICENSE)에 남겨 두었다.

## Freefall 소개

Freefall은 화면과 음성을 사용하는 컴퓨터 조작 에이전트다. 사용자가 말하거나 글로 작업을 요청하면 화면을 보고 마우스와 키보드를 움직여 작업을 수행한다. Mac, Windows, Linux를 지원하며 Windows와 Linux는 미리보기 단계다. 모델은 클라우드 서비스나 직접 운영하는 서버 중에서 고를 수 있다. 큰 모델이 작업을 계획하고, 빠른 판단이 필요한 부분은 별도의 판단 모델이 맡는다.

## 이 포크에서 바뀐 점

- **한국어 음성 인식**: 로컬 Whisper(`whisper:turbo`, `stt_language = "ko"`)로 한국어를 인식한다. 음성은 이 PC에서만 글자로 바뀐다.
- **직접 운영하는 모델 서버**: OpenAI 호환 vLLM 서버에 연결한다. 예를 들어 DGX Spark에서 화면을 읽을 수 있는 Qwen 비전 모델을 실행할 수 있다.
- **판단 대기 시간 연장**: 음성 명령 판단은 5초에서 15초로, 에이전트 판단은 8초에서 20초로 늘렸다.
- **한국어 명령 구분**: 컴퓨터에 내리는 명령과 일상적인 혼잣말을 구분하는 기준에 한국어 관련 설명을 추가했다.
- **누르고 말하기**: 기본 키 **Ctrl+Shift+Space**를 누른 동안만 녹음하고, 하나라도 떼면 바로 인식한다. 이 조합을 누르는 동안 Space는 앞 창에 전달되지 않는다. Ctrl과 Shift 자체는 전달되며, 이 조합은 사용자의 끼어들기로 처리하지 않는다.
- **소음 기준 설정**: 자동 말소리 감지 모드에서 최소 소리 크기, 배경 소음과의 차이, 말소리 시작 시간, 최대 녹음 시간을 바꿀 수 있다.
- **트레이 앱과 상태 창**: 콘솔 창 없이 작업 표시줄 트레이에서 실행한다. 화면 오른쪽 아래에 항상 위에 표시되는 한국어 상태 창이 뜬다.
- **진단 및 테스트 샘플**: 마이크, 음성 인식, 모델 서버, 누르고 말하기를 확인하는 스크립트와 한국어 음성 샘플을 `samples/`에 넣었다.

## 요구 사항

- Windows 11과 마이크
- Python 3.13. Smart App Control이 uv로 만든 가상환경을 차단할 수 있으므로 `python -m venv`로 만든다.
- Freefall 추가 기능 `voice`, `local-stt`
- 트레이 앱용 `pystray`, `Pillow`
- 음성 모델 `whisper:turbo`
- 이미지를 입력받을 수 있는 모델을 실행하는 OpenAI 호환 vLLM 서버

원본의 Windows MSI에는 음성 입력이 없으므로 소스에서 설치한다.

## 설치

실행기와 트레이 앱은 설치 위치를 `C:\AI-agents\freefall`로 사용한다. 다른 폴더에 설치하려면 `start-freefall-ko.ps1`의 `$root`, `tray\freefall_tray.pyw`의 `ROOT`, `src\freefall\audio\ko_voice.py`의 로그 경로를 바꿔야 한다.

PowerShell에서 다음을 실행한다.

```powershell
New-Item -ItemType Directory -Force C:\AI-agents | Out-Null
git clone https://github.com/mashiwoo/freefall-ko.git C:\AI-agents\freefall
cd C:\AI-agents\freefall

py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[voice,local-stt]" "pystray==0.19.5" Pillow
.\.venv\Scripts\python.exe -m freefall.cli speech-model install whisper:turbo
.\.venv\Scripts\python.exe -m freefall.cli speech-model status whisper:turbo
```

음성 모델은 `%USERPROFILE%\.freefall\models\whisper-large-v3-turbo-quantized`에 저장된다. Windows 설정에서 데스크톱 앱의 마이크 사용을 허용한다.

## 설정

`%USERPROFILE%\.config\freefall\config.toml` 파일을 만든다.

```toml
provider = "vllm:<model-name>"
decider = "structured:vllm:<model-name>"
stt = "whisper:turbo"
stt_language = "ko"
dry_run = true
reasoning_effort = "none"
risk_timeout_s = 15.0
partial_every_s = 60.0

ptt = true
ptt_key = "Ctrl+Shift+Space"
ptt_suppress = true
vad_min_db = -45.0
vad_margin_db = 18.0
vad_start_ms = 250
vad_max_utterance_s = 15.0

[base_urls]
vllm = "https://<your-vllm-host>/v1"

[keys]
vllm = "DGX_API_KEY"
```

`<model-name>`은 vLLM 서버에 등록된 모델 이름으로 바꾼다. 판단 모델은 `vllm:<model-name>`이 아니라 `structured:vllm:<model-name>`으로 적는다.

파일에는 API 키가 아니라 **키를 저장한 환경 변수의 이름**만 적는다. 트레이 앱과 PowerShell 실행기는 `DGX_API_KEY`를 요구하므로 이 이름을 그대로 사용한다.

```powershell
$secret = Read-Host "vLLM API key" -AsSecureString
$value = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret))
[Environment]::SetEnvironmentVariable("DGX_API_KEY", $value, "User")
Remove-Variable value, secret
```

설정을 바꾼 뒤에는 Freefall을 다시 시작한다.

## 실행

### 트레이 앱

```powershell
cd C:\AI-agents\freefall
Start-Process .\.venv\Scripts\pythonw.exe -ArgumentList '"C:\AI-agents\freefall\tray\freefall_tray.pyw"' -WorkingDirectory C:\AI-agents\freefall
```

바탕 화면에 **Freefall 한국어** 바로 가기를 만들 수도 있다.

```powershell
$lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Freefall 한국어.lnk"
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = "C:\AI-agents\freefall\.venv\Scripts\pythonw.exe"
$s.Arguments = '"C:\AI-agents\freefall\tray\freefall_tray.pyw"'
$s.WorkingDirectory = "C:\AI-agents\freefall"
$s.IconLocation = "C:\AI-agents\freefall\tray\freefall-ko.ico,0"
$s.Save()
```

같은 바로 가기를 시작 메뉴 폴더(`[Environment]::GetFolderPath("Programs")`)에도 만들 수 있다. 트레이 메뉴에서 미리보기 모드와 실제 조작 모드를 바꾸고, 작업을 중지하고, 상태 창을 숨기거나 다시 표시할 수 있다. Windows 시작 시 자동 실행은 기본으로 꺼져 있다. 트레이 앱은 `config.toml`의 음성 설정을 따른다.

### PowerShell 실행기

```powershell
# 미리보기: 마우스와 키보드를 움직이지 않음
powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -DryRun

# 글자 명령과 미리보기
powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -DryRun -Text "메모장을 열고 안녕하세요 라고 입력해줘"

# 말소리 자동 감지와 소음 기준 변경
powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -DryRun -NoPtt -VadFloorDb -35 -VadMarginDb 20

# 도움말
powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1 -Help
```

PowerShell 실행기는 `-DryRun` 없이 실행하면 실제 조작 모드를 요청하며, 확인 문구에 `live`를 입력해야 시작한다. 트레이 앱은 항상 미리보기 모드로 시작한다.

| 옵션 | 설명 |
|---|---|
| `-DryRun` | 미리보기. 마우스와 키보드를 움직이지 않고 계획만 출력 |
| `-Text "..."` | 마이크 대신 글자로 명령 |
| `-PttKey <키>` | `Ctrl+Shift+Space`(기본), `F8`, `F9`, `F10`, `ScrollLock`, `Pause`, `XButton1`, `XButton2` |
| `-NoPtt` | 말이 끝나고 조용해지면 인식하는 자동 감지 모드 |
| `-NoSuppress` | 누르고 말하기 키를 앞 창에도 전달 |
| `-VadFloorDb -45` | 이보다 큰 소리만 말소리 후보로 봄 |
| `-VadMarginDb 18` | 배경 소음보다 이만큼 커야 말소리로 봄 |
| `-VadStartMs 250` | 이 시간 이상 이어져야 말소리 시작으로 봄 |
| `-VadMaxS 15` | 한 번에 듣는 최대 시간(초) |
| `-Help` | 도움말 출력 |

실행기 옵션은 해당 실행에만 적용되며 `config.toml`보다 우선한다.

### 말하기

**Ctrl+Shift+Space**를 세 개 모두 누른 채 말하고, 다 말한 뒤 뗀다. 0.25초보다 짧게 누르면 무시한다. 시도해 볼 명령은 다음과 같다.

- "메모장을 열고 안녕하세요 라고 입력해줘"
- "계산기를 열어서 47 곱하기 29를 계산해줘"
- "파일 탐색기로 다운로드 폴더를 열어줘"

## 안전 수칙

- 설정과 트레이 앱의 기본값은 미리보기(dry-run)다. 처음에는 미리보기로 동작을 확인한다.
- 실제 조작 모드는 트레이의 확인 창에서 **예**를 누르거나, PowerShell에서 `live`를 입력해야 시작된다. 이 모드에서는 마우스와 키보드가 실제로 움직인다.
- 멈추려면 **Esc를 1초 안에 두 번** 누른다. PowerShell에서는 **Ctrl+C**, 트레이와 상태 창에서는 **중지**를 사용할 수 있다.
- Freefall은 미리보기 모드에서도 **전체 화면**의 캡처를 설정한 모델 서버로 보낸다. 처음 실행할 때 동의를 구하고, 동의한 내용은 `%USERPROFILE%\.freefall\cli-consent.json`에 저장한다. 화면에 공개하지 않을 정보가 있으면 미리 닫는다. 음성 자체는 로컬에서 처리된다.
- 관리자 권한으로 실행된 창이 앞에 있으면 Windows의 권한 분리 때문에 키 입력을 읽지 못할 수 있다. 일반 권한 창으로 전환한다.
- 사용자가 마우스를 움직이거나 다른 키를 누르면 Freefall이 잠시 멈춘다.
- 세션 로그(`runs\<세션 ID>.jsonl`)와 `tray\tray.log`에는 인식된 문장이 남을 수 있다. 공유하기 전에 내용을 확인한다.

## 알려진 제한

- Windows에서는 화면 캡처에서 특정 창을 제외할 수 없어, 상태 창도 모델이 보는 화면에 들어간다. 필요하면 상태 창을 숨긴다.
- 로컬 모델 연결 시험에서 단계마다 약 4~9초가 걸렸다. 서버가 요청을 하나씩 처리하면 다른 요청과 겹칠 때 더 기다린다.
- 게임 조작은 제대로 지원하지 않는다.
- 모델이 질문을 하면 작업이 `asked` 상태로 멈춘다. 새 음성 명령으로 다시 요청한다.
- 키를 누른 채 말하지 않으면 주변 소음을 문장으로 잘못 인식할 수 있다.
- 자동 감지 모드(`-NoPtt`)에서는 시끄러운 환경의 소음이 말소리로 감지될 수 있다.
- 미리보기 모드에서는 화면이 바뀌지 않으므로 작업 결과가 미완료로 표시될 수 있다.

## 문제 해결

| 증상 | 해결 방법 |
|---|---|
| 가상환경의 Python이 실행되지 않음 | uv 대신 `python -m venv .venv`로 가상환경을 다시 만든다. |
| `DGX_API_KEY`가 없다는 메시지 | 사용자 환경 변수로 저장하고 트레이 앱을 다시 시작한다. |
| 모델 서버에서 401 오류 | API 키와 `[keys]`의 환경 변수 이름을 확인한다. |
| 판단 모델 설정 오류 | `decider = "structured:vllm:<model-name>"` 형식을 사용한다. |
| 목소리가 인식되지 않음 | Windows 마이크 권한과 기본 입력 장치를 확인하고 마이크 진단을 실행한다. |
| 음성 판단 실패 | 모델 서버 응답 시간을 확인한다. 위 설정의 `reasoning_effort = "none"`, `risk_timeout_s = 15.0`을 참고한다. |
| 누르고 말하기 키가 반응하지 않음 | `tray\tray.log`에서 `PTT hook installed ok`와 `Ctrl+Shift+Space down/up (Freefall child)`를 확인한다. 관리자 창이 앞에 있으면 다른 창으로 전환한다. |
| 자동 감지 모드에서 소음까지 인식함 | `-VadFloorDb`를 올리거나 누르고 말하기를 사용한다. |
| 트레이 아이콘이 보이지 않음 | 작업 표시줄 오른쪽의 **^**를 눌러 숨겨진 아이콘을 확인한다. |

### 진단 및 테스트 스크립트

```powershell
cd C:\AI-agents\freefall
powershell -ExecutionPolicy Bypass -File .\samples\mic-diagnose.ps1   # 10초 동안 말하며 마이크 진단, 녹음 저장 안 함
.\.venv\Scripts\python.exe .\samples\stt_test.py                    # 샘플 음성의 한국어 인식
.\.venv\Scripts\python.exe .\samples\ptt_test.py                    # 키 누름을 흉내 낸 누르고 말하기 테스트
.\.venv\Scripts\python.exe .\samples\vad_noise_test.py              # 소음 기준 비교
.\.venv\Scripts\python.exe .\samples\dgx_diag.py                    # 모델 서버 연결 및 판단 진단
```

`samples\dgx_verify.py`와 `samples\dgx_final_verify.py`는 음성 인식부터 판단까지의 흐름을 확인한다. 서버 진단 스크립트는 설정된 모델 서버에 요청을 보낸다.

## 문서와 라이선스

- [README.en.md](README.en.md): 원본 Freefall의 영어 문서
- [README-KO.txt](README-KO.txt): 이 포크의 상세한 한국어 설정과 테스트 기록
- [LICENSE](LICENSE): MIT
- [원본 프로젝트](https://github.com/walidboulanouar/freefall)
