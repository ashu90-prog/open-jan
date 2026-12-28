@echo off
REM Launcher: double-click, or put this folder on PATH and type `assistant`.
setlocal
set ROOT=%~dp0..
"%ROOT%\.venv\Scripts\python.exe" -m assistant %*
