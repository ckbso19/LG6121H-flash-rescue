@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title LG6121H - GitHub 一键上传
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\upload.ps1" %*
echo.
echo 按任意键关闭...
pause >nul