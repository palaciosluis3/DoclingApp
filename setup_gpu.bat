@echo off
rem Uso: setup_gpu.bat [cu124|cu128|cu130]
call "%~dp0setup_env.bat" gpu "%~1"
exit /b %errorlevel%
