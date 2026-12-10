@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem PerformancePilot AI: local launcher, no installations.
set "PP_FLAG="
set "PP_EXE="
set "ERRORLEVEL="
if not "%2"=="" goto invalid_arguments
if "%1"=="" goto find_python
if /I "%~1"=="--help" goto usage_ok
if /I "%~1"=="/?" goto usage_ok
if /I "%~1"=="--check-only" (
    set "PP_FLAG=--check-only"
    goto find_python
)
if /I "%~1"=="--no-browser" (
    set "PP_FLAG=--no-browser"
    goto find_python
)
goto invalid_arguments

:find_python
rem Do not allow either Windows Python launcher to install a runtime.
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_DRYRUN="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
rem An UNC share is not a local project folder. Do not mount it with pushd.
set "PP_ROOT=%~dp0"
if "%PP_ROOT:~0,2%"=="\\" goto invalid_directory
pushd "%PP_ROOT%" >nul 2>nul || goto invalid_directory

for /f "delims=" %%P in ('%SystemRoot%\System32\where.exe "$PATH:py.exe" 2^>nul') do (
    "%%~fP" -3 -E -s -B -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul
    if not errorlevel 1 (
        set "PP_EXE=%%~fP"
        goto run_launcher
    )
)
for /f "delims=" %%P in ('%SystemRoot%\System32\where.exe "$PATH:python.exe" 2^>nul') do (
    rem Skip the Microsoft Store placeholder and zero-byte aliases.
    if /i not "%%~dpP"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" if not "%%~zP"=="0" (
        "%%~fP" -E -s -B -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul
        if not errorlevel 1 (
            set "PP_EXE=%%~fP"
            goto run_python
        )
    )
)
echo [PerformancePilot AI] Python 3.12 oder neuer wurde nicht gefunden. 1>&2
echo [PerformancePilot AI] Bitte eine vorhandene Python-Installation im PATH verwenden. 1>&2
set "PP_EXIT=1"
goto finish

:run_launcher
"%PP_EXE%" -3 -E -s -B -m performancepilot %PP_FLAG%
set "PP_EXIT=%ERRORLEVEL%"
goto finish

:run_python
"%PP_EXE%" -E -s -B -m performancepilot %PP_FLAG%
set "PP_EXIT=%ERRORLEVEL%"

:finish
popd
exit /b %PP_EXIT%

:usage_ok
echo Verwendung: start.bat [--check-only ^| --no-browser ^| --help]
exit /b 0

:invalid_arguments
echo Unbekannte Option. Hilfe: start.bat --help 1>&2
exit /b 2

:invalid_directory
echo [PerformancePilot AI] Lokaler Projektordner konnte nicht geoeffnet werden. 1>&2
exit /b 1
