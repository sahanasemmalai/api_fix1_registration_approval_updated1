@echo off
setlocal
powershell -NoProfile -Command "try { $r=Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5000/api/health -TimeoutSec 3; Write-Host ('API HTTP ' + $r.StatusCode); Write-Host $r.Content } catch { Write-Host 'ERROR: Flask API is not reachable at http://127.0.0.1:5000'; Write-Host 'Start start_backend.bat first.'; exit 1 }"
pause
