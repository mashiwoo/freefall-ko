# Freefall 한국어 실행기
# 음성 + 실제 조작:  powershell -ExecutionPolicy Bypass -File C:\AI-agents\freefall\start-freefall-ko.ps1
# 미리보기(dry-run):  ... -DryRun
# 글자 명령:          ... -Text "메모장을 열고 안녕하세요 라고 입력해줘"
# 도움말:             ... -Help
#
# 누르고 말하기(기본): Ctrl+Shift+Space 를 모두 누른 채로 말하고, 하나라도 떼면 바로 인식합니다.
#   -PttKey Ctrl+Shift+Space (기본) | F8 | F9 | F10 | ScrollLock | Pause | XButton1 | XButton2
#   -NoPtt            예전 방식(말이 끝나고 조용해지면 인식)
#   -NoSuppress       누르고 말하기 키를 앞 창에도 전달
# 소음 기준(-NoPtt 방식에서 사용):
#   -VadFloorDb -45   이보다 큰 소리만 말소리 후보
#   -VadMarginDb 18   배경 소음보다 이만큼 커야 말소리
#   -VadStartMs 250   이 시간 이상 이어져야 말소리 시작
#   -VadMaxS 15       한 번에 듣는 최대 시간(초)
# 같은 값을 %USERPROFILE%\.config\freefall\config.toml 에 ptt, ptt_key, ptt_suppress,
# vad_min_db, vad_margin_db, vad_start_ms, vad_max_utterance_s 로 적을 수도 있습니다.
param(
  [switch]$DryRun,
  [string]$Text = '',
  [string]$PttKey = '',
  [switch]$NoPtt,
  [switch]$NoSuppress,
  [Nullable[double]]$VadFloorDb = $null,
  [Nullable[double]]$VadMarginDb = $null,
  [Nullable[int]]$VadStartMs = $null,
  [Nullable[double]]$VadMaxS = $null,
  [switch]$Help
)
$ErrorActionPreference = 'Stop'
if ($Help) {
  Get-Content -LiteralPath $PSCommandPath -Encoding UTF8 | Select-Object -First 17 | ForEach-Object { $PSItem.TrimStart('#', ' ') }
  exit 0
}
$root = 'C:\AI-agents\freefall'
$py = Join-Path $root '.venv\Scripts\python.exe'
Set-Location $root
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

# 키는 사용자 환경 변수 DGX_API_KEY 에서만 읽습니다. 값은 출력하지 않습니다.
# The saved user variable is authoritative, so an old terminal gets the current key.
$fromUser = [Environment]::GetEnvironmentVariable('DGX_API_KEY', 'User')
if (-not [string]::IsNullOrEmpty($fromUser)) { $env:DGX_API_KEY = $fromUser }
if ([string]::IsNullOrEmpty($env:DGX_API_KEY)) {
  Write-Host 'DGX_API_KEY 가 없습니다. 아래를 한 번 실행한 뒤 새 터미널에서 다시 시작하세요.'
  Write-Host '  setx DGX_API_KEY "<토큰>"'
  exit 2
}

# 이번 실행에만 적용되는 음성 설정(환경 변수). 지정하지 않은 값은 config.toml 또는 기본값을 씁니다.
foreach ($n in 'FREEFALL_KO_PTT','FREEFALL_KO_PTT_KEY','FREEFALL_KO_PTT_SUPPRESS','FREEFALL_KO_VAD_MIN_DB','FREEFALL_KO_VAD_MARGIN_DB','FREEFALL_KO_VAD_START_MS','FREEFALL_KO_VAD_MAX_UTTERANCE_S') {
  Remove-Item -LiteralPath ('Env:' + $n) -ErrorAction SilentlyContinue
}
if ($NoPtt) { $env:FREEFALL_KO_PTT = '0' }
if ($PttKey -ne '') {
  $allowed = @('F8','F9','F10','SCROLLLOCK','PAUSE','XBUTTON1','XBUTTON2','MOUSE4','MOUSE5','CTRL+SHIFT+SPACE')
  if ($allowed -notcontains $PttKey.ToUpper().Replace('-', '').Replace(' ', '')) {
    Write-Host ('쓸 수 없는 키: ' + $PttKey + '  (Ctrl+Shift+Space, F8, F9, F10, ScrollLock, Pause, XButton1, XButton2 중 하나)')
    exit 2
  }
  $env:FREEFALL_KO_PTT_KEY = $PttKey
}
if ($NoSuppress) { $env:FREEFALL_KO_PTT_SUPPRESS = '0' }
$inv = [Globalization.CultureInfo]::InvariantCulture
if ($VadFloorDb -ne $null) { $env:FREEFALL_KO_VAD_MIN_DB = $VadFloorDb.ToString($inv) }
if ($VadMarginDb -ne $null) { $env:FREEFALL_KO_VAD_MARGIN_DB = $VadMarginDb.ToString($inv) }
if ($VadStartMs -ne $null) { $env:FREEFALL_KO_VAD_START_MS = [string]$VadStartMs }
if ($VadMaxS -ne $null) { $env:FREEFALL_KO_VAD_MAX_UTTERANCE_S = $VadMaxS.ToString($inv) }

Write-Host 'Freefall 0.6.0 / DGX qwen4 / 음성인식 whisper:turbo (한국어, 이 PC에서만 처리)'
Write-Host '중지: Esc 를 1초 안에 두 번. 종료: Ctrl+C'
if ($DryRun) {
  Write-Host '모드: dry-run (마우스/키보드를 움직이지 않고 계획만 출력)'
} else {
  Write-Host '모드: LIVE (실제 마우스와 키보드를 움직입니다). 확인 문구에 live 를 입력해야 시작합니다.'
}
Write-Host '처음 실행이면 전체 화면을 DGX 서버로 보낸다는 확인에 y 를 입력해야 합니다.'

$argsList = @('-m', 'freefall.cli', 'run')
if ($Text -ne '') {
  Write-Host ('글자 명령: ' + $Text)
  $argsList += @('--text', $Text)
} else {
  if ($NoPtt) {
    Write-Host '음성: 말이 끝나고 잠시 조용해지면 인식합니다. (-NoPtt)'
  } else {
    Write-Host '음성: 누르고 말하기. 지정한 키(기본 Ctrl+Shift+Space)를 누른 채로 말하고, 떼면 바로 인식합니다.'
  }
  $argsList += '--voice'
}
if ($DryRun) { $argsList += '--dry-run' } else { $argsList += '--live' }
& $py @argsList
exit $LASTEXITCODE
