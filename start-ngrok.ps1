param(
    [switch]$SkipBackend
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$NgrokExe = (Get-Command ngrok -ErrorAction SilentlyContinue).Source
if (-not $NgrokExe) {
    $NgrokExe = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Ngrok.Ngrok_Microsoft.Winget.Source_8wekyb3d8bbwe\ngrok.exe"
}
if (-not (Test-Path $NgrokExe)) {
    throw "ngrok.exe not found. Run: winget install --id Ngrok.Ngrok"
}

$BackendPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
$NgrokUserCfg = Join-Path $env:LOCALAPPDATA "ngrok\ngrok.yml"
$NgrokProjectCfg = Join-Path $Root "ngrok.tunnels.yml"

# Stop any previous ngrok or port 8090/8081 listeners so this terminal owns the QR code and tunnel.
Get-Process -Name "ngrok" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
foreach ($port in @(8090, 8081)) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
        Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep -Milliseconds 400

if (-not $SkipBackend) {
    $port8000 = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if (-not $port8000) {
        Write-Host "[1/4] Starting FastAPI backend on :8000..." -ForegroundColor Cyan
        Start-Process -FilePath $BackendPy -ArgumentList "-m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000" -WorkingDirectory (Join-Path $Root "backend")
    } else {
        Write-Host "[1/4] FastAPI backend already listening on :8000." -ForegroundColor Green
    }
}

Write-Host "[2/4] Starting MediBridge gateway proxy on :8090..." -ForegroundColor Cyan
Start-Process -FilePath $BackendPy -ArgumentList (Join-Path $Root "scripts\dev_tunnel_proxy.py") -WorkingDirectory $Root

Write-Host "[3/4] Starting ngrok tunnel -> :8090..." -ForegroundColor Cyan
Start-Process -FilePath $NgrokExe -ArgumentList "start --all --config `"$NgrokUserCfg`" --config `"$NgrokProjectCfg`"" -WorkingDirectory $Root

$tunnelUrl = $null
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:4040/api/tunnels" -ErrorAction Stop
        if ($resp.tunnels.Count -gt 0) {
            $tunnelUrl = $resp.tunnels[0].public_url
            break
        }
    } catch {}
}

if (-not $tunnelUrl) {
    throw "ngrok tunnel did not come up at http://127.0.0.1:4040"
}

$ApiUrl = "$tunnelUrl/api/v1"
Set-Content -Path (Join-Path $Root "mobile\.env") -Value "EXPO_PUBLIC_API_URL=$ApiUrl`r`n" -Encoding UTF8

Write-Host ""
Write-Host "ngrok Public Gateway : $tunnelUrl" -ForegroundColor Green
Write-Host "API Base (mobile/.env): $ApiUrl" -ForegroundColor Green
Write-Host "Expo Go Link          : $($tunnelUrl -replace '^https://', 'exp://')" -ForegroundColor Yellow
Write-Host ""
Write-Host "[4/4] Starting Expo Go Metro bundler with QR code..." -ForegroundColor Cyan

Set-Location (Join-Path $Root "mobile")
$env:EXPO_PACKAGER_PROXY_URL = $tunnelUrl
npx expo start --host localhost --port 8081 --clear
