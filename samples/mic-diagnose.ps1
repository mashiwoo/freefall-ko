param(
  [int]$Seconds = 10,
  [string]$Wav = ''
)
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$py = 'C:\AI-agents\freefall\.venv\Scripts\python.exe'
$diag = 'C:\AI-agents\freefall\samples\mic-diagnose.py'
$diagArgs = @($diag, '--seconds', [string]$Seconds)
if ($Wav -ne '') { $diagArgs += @('--wav', $Wav) }
& $py @diagArgs
exit $LASTEXITCODE
