@echo off
rem Starts VCFScope with a window that shows its messages (for troubleshooting); the shortcuts start it without one.
title VCFScope
cd /d "%~dp0"
"%~dp0python\python.exe" -m vcfscope app
if errorlevel 1 (
    echo.
    echo VCFScope stopped with an error. The message above says why.
    pause
)
