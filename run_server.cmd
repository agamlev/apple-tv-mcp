@echo off
cd /d "%~dp0"
py -u atv_mcp_server.py >> server.log 2>&1
