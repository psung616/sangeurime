# 승인된 실험 하나를 안전장치 검사 후 분리 실행합니다 (M0-9).
# 사용: powershell -File experiments/tools/launch.ps1 E005
# 검사와 실행은 launch.py가 합니다 (설명은 launch.py 머리말, experiments/README.md).
# 종료 코드: 0 시작함, 3 거부, 1 도구 오류
# Windows PowerShell 5.1에서 동작 (&&, ??, 삼항 연산자 안 씀)
param(
    [string]$Id = ""
)

$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$py = Join-Path $repo ".venv\Scripts\python.exe"
$launcher = Join-Path $PSScriptRoot "launch.py"

if ($Id -notmatch '^E\d{3}$') {
    Write-Output "거부: 실험 ID를 주세요 (예: powershell -File experiments/tools/launch.ps1 E005). 받은 값: '$Id'"
    exit 3
}
if (-not (Test-Path $py)) {
    Write-Output "오류: 가상환경 python이 없음 ($py)"
    exit 1
}

# launch.py는 UTF-8로 출력. PowerShell이 한글을 깨뜨리지 않게 맞춤
$prev = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
}
$env:PYTHONIOENCODING = "utf-8"
& $py $launcher start $Id
$code = $LASTEXITCODE
try {
    [Console]::OutputEncoding = $prev
} catch {
}
exit $code
