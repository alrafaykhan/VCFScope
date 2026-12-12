@echo off
rem Starts VCFScope and opens it in the default browser.
title VCFScope
cd /d "%~dp0"
"%~dp0python\python.exe" -m vcfscope app
if errorlevel 1 (
    echo.
    echo VCFScope stopped with an error. The message above says why.
    pause
)
