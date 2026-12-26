@echo off
setlocal
pushd "%~dp0"
set "DOCLING_ACCELERATOR=cuda"
set "WHEEL=%~1"
if "%WHEEL%"=="" set "WHEEL=cu124"
if /I "%WHEEL%"=="debug" set "WHEEL=cu124"
if /I "%WHEEL%"=="cu124" goto :launch
if /I "%WHEEL%"=="cu128" goto :launch
if /I "%WHEEL%"=="cu130" goto :launch
echo [ERROR] Canal CUDA invalido: cu124, cu128 o cu130.
goto :error

:launch
set "VENV=venv_gpu_v3_%WHEEL%"
if not exist "%VENV%\Scripts\pythonw.exe" (
    echo [ERROR] Ejecuta primero setup_gpu.bat %WHEEL%.
    goto :error
)
if not exist "%VENV%\setup-complete.txt" (
    echo [ERROR] Entorno no verificado. Ejecuta setup_gpu.bat %WHEEL%.
    goto :error
)
if /I "%~1"=="debug" goto :debug
if /I "%~2"=="debug" goto :debug
start "" "%CD%\%VENV%\Scripts\pythonw.exe" "%CD%\app.py"
popd
exit /b 0

:debug
"%VENV%\Scripts\python.exe" app.py
set "RESULT=%errorlevel%"
popd
exit /b %RESULT%

:error
popd
pause
exit /b 1
