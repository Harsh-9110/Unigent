@echo off
setlocal
pushd "%~dp0" || exit /b 1
uv run --locked python -m src.data.five %*
set "result=%errorlevel%"
popd
exit /b %result%
