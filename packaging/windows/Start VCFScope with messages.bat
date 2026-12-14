@echo off
rem For troubleshooting: starts VCFScope with this window, which shows its messages.
rem Normally VCFScope is started with VCFScope.exe (or its shortcuts), without a window.
title VCFScope (with messages)
cd /d "%~dp0.."
"python\python.exe" -m vcfscope app --keep-running
if errorlevel 1 (
    echo.
    echo VCFScope stopped with an error. The message above says why.
)
pause
