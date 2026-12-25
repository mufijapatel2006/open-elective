param(
    [int]$Port = 5000,
    [string]$BindHost = "0.0.0.0"
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$WaitressExe = Join-Path $ProjectDir ".venv\Scripts\waitress-serve.exe"
if (-not (Test-Path $WaitressExe)) {
    Write-Host "Installing updated dependencies (including waitress)..." -ForegroundColor Yellow
    & (Join-Path $ProjectDir ".venv\Scripts\python.exe") -m pip install -r requirements.txt
}

$LocalIP = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -ne "127.0.0.1" -and $_.PrefixOrigin -ne "WellKnown" } |
    Select-Object -First 1 -ExpandProperty IPAddress)

Write-Host "Starting Open Elective Portal (Waitress Production WSGI)..." -ForegroundColor Green
Write-Host "Local URL:   http://127.0.0.1:$Port" -ForegroundColor Cyan
if ($LocalIP) {
    Write-Host "Network URL: http://${LocalIP}:$Port" -ForegroundColor Cyan
}

& $WaitressExe --host=$BindHost --port=$Port --threads=16 wsgi:application
