@echo off
chcp 65001 >nul
rem 《最初的声音》音乐 MV 一键渲染 (双击默认后台全量渲染 1080p)
rem 可带参数: render_chuying_mv.bat -Mode Status | -Mode Verify | -Mode Test -Wait
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=pwsh"
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0render_chuying_mv.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
