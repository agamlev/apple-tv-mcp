@echo off
cd /d "%~dp0"
cloudflared.exe --config "%~dp0tunnel-config.yml" --no-autoupdate tunnel run >> tunnel.log 2>&1
