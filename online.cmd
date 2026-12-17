@echo off
setlocal
pushd "%~dp0" || exit /b 1
uv run --locked --python 3.12 python -m src.online.cli %*
set "result=%errorlevel%"
popd
exit /b %result%
