@echo off
setlocal
pushd "%~dp0"
set "PROFILE=%~1"
set "WHEEL=cpu"
set "EXPECTED_CUDA="
set "VENV=venv_v3"
if /I "%PROFILE%"=="gpu" goto :gpu
if /I "%PROFILE%"=="cpu" goto :prepare
echo [ERROR] Perfil invalido. Usa setup.bat o setup_gpu.bat.
goto :error

:gpu
set "WHEEL=%~2"
if "%WHEEL%"=="" set "WHEEL=cu124"
if /I "%WHEEL%"=="cu124" set "EXPECTED_CUDA=12.4"
if /I "%WHEEL%"=="cu128" set "EXPECTED_CUDA=12.8"
if /I "%WHEEL%"=="cu130" set "EXPECTED_CUDA=13.0"
if "%EXPECTED_CUDA%"=="" (
    echo [ERROR] Canal CUDA invalido: usa cu124, cu128 o cu130.
    goto :error
)
set "VENV=venv_gpu_v3_%WHEEL%"
echo [INFO] Canal CUDA %WHEEL%. Comprueba compatibilidad con tu GPU y driver.
where nvidia-smi >nul 2>nul
if not errorlevel 1 nvidia-smi

:prepare
color 0A
echo [INFO] Preparando %VENV% - Docling 2.159.2.
python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 (
    echo [ERROR] Se requiere Python 3.11 o superior. Se recomienda 3.11 o 3.12.
    goto :error
)
if not exist "%VENV%\Scripts\python.exe" (
    python -m venv "%VENV%"
    if errorlevel 1 goto :error
)
set "PY=%VENV%\Scripts\python.exe"
if exist "%VENV%\setup-complete.txt" del /Q "%VENV%\setup-complete.txt"
if exist "%VENV%\setup-complete.txt" goto :error
"%PY%" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto :error
"%PY%" -m pip install --upgrade pip
if errorlevel 1 goto :error
"%PY%" -m pip install torch torchvision torchaudio --index-url "https://download.pytorch.org/whl/%WHEEL%"
if errorlevel 1 goto :error

rem Evitar que el siguiente paso sustituya la build CPU/CUDA seleccionada.
"%PY%" -m pip freeze | findstr /B /I /L /C:"torch==" /C:"torchvision==" /C:"torchaudio==" > "%VENV%\torch-constraints.txt"
if errorlevel 1 goto :error
"%PY%" -m pip install -c "%VENV%\torch-constraints.txt" -r requirements.txt
if errorlevel 1 goto :error
"%PY%" -m pip check
if errorlevel 1 goto :error

if /I "%PROFILE%"=="cpu" goto :check_cpu
"%PY%" -c "import torch; print('PyTorch:',torch.__version__,'CUDA:',torch.version.cuda); assert torch.version.cuda == '%EXPECTED_CUDA%', 'Build CUDA incorrecta'; assert torch.cuda.is_available(), 'CUDA no disponible: revisa driver y GPU'; print(torch.cuda.get_device_name(0))"
if errorlevel 1 goto :error
goto :check_imports

:check_cpu
"%PY%" -c "import torch; print('PyTorch:',torch.__version__); assert torch.version.cuda is None, 'Se esperaba una build CPU'"
if errorlevel 1 goto :error

:check_imports
"%PY%" -B -c "import importlib.metadata as md; import customtkinter; from docling.document_converter import DocumentConverter; from google import genai; print('Docling:',md.version('docling'),'Gemini SDK:',md.version('google-genai'))"
if errorlevel 1 goto :error
"%PY%" -m pip freeze > "%VENV%\resolved-requirements.txt"
if errorlevel 1 goto :error
> "%VENV%\setup-complete.txt" echo Docling 2.159.2 %WHEEL% verificado
if errorlevel 1 goto :error
echo [OK] Entorno verificado. Usa el run correspondiente.
popd
pause
exit /b 0

:error
color 0C
echo [ERROR] Instalacion o verificacion incompleta. No se modificaron los entornos anteriores venv/venv_gpu.
popd
pause
exit /b 1
