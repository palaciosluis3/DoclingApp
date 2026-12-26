@echo off
setlocal
pushd "%~dp0"
set "DOCLING_ACCELERATOR=cpu"
if not defined OMP_NUM_THREADS set "OMP_NUM_THREADS=4"
if not defined MKL_NUM_THREADS set "MKL_NUM_THREADS=4"
if not exist "venv_v3\Scripts\pythonw.exe" (
    echo [ERROR] Ejecuta primero setup.bat para crear el nuevo entorno.
    popd
    pause
    exit /b 1
)
if not exist "venv_v3\setup-complete.txt" (
    echo [ERROR] Entorno no verificado. Ejecuta setup.bat.
    popd
    pause
    exit /b 1
)
if /I "%~1"=="debug" goto :debug
start "" "%CD%\venv_v3\Scripts\pythonw.exe" "%CD%\app.py"
popd
exit /b 0

:debug
"venv_v3\Scripts\python.exe" app.py
set "RESULT=%errorlevel%"
popd
exit /b %RESULT%
