@echo off
chcp 65001 >nul
title VN Collector Agent - Chatbot TTHC (DVCQG sang AWS EC2)
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong Python .venv tai thu muc du an!
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m src.ingestion.vn_collector --server https://chatbot.quinmon.id.vn %*
pause
