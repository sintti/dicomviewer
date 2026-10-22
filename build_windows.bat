@echo off
setlocal enabledelayedexpansion
:: ─────────────────────────────────────────────────────────────────────────────
:: build_windows.bat  —  Build DICOM Viewer for Windows
::
:: Usage:
::   build_windows.bat           standalone folder  (dist\DICOM Viewer\)
::   build_windows.bat --onefile single .exe        (dist\DICOM Viewer.exe)
:: ─────────────────────────────────────────────────────────────────────────────

set ONEFILE=0
if "%1"=="--onefile" set ONEFILE=1

echo.
echo ╔══════════════════════════════════════╗
echo ║   DICOM Viewer — Windows Build       ║
echo ╚══════════════════════════════════════╝
echo.

:: ── Python check ─────────────────────────────────────────────────────────────
where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: python not found on PATH.
    echo Install Python 3.10+ from https://www.python.org/downloads/
    pause & exit /b 1
)

python --version

:: ── Dependencies ─────────────────────────────────────────────────────────────
echo.
echo [1/4] Installing dependencies...
pip install --require-hashes --no-deps -r requirements-lock.txt --quiet
if errorlevel 1 ( echo ERROR: pip install of the locked dependencies failed. & pause & exit /b 1 )
pip install -r requirements-windows.txt --quiet
if errorlevel 1 ( echo ERROR: pip install failed. & pause & exit /b 1 )

:: ── Clean ────────────────────────────────────────────────────────────────────
echo [2/4] Cleaning previous build artefacts...
if exist dist\windows rmdir /s /q dist\windows
if exist build        rmdir /s /q build

:: ── Build ────────────────────────────────────────────────────────────────────
echo [3/4] Building with PyInstaller...

:: Run through Python, not as a bare "pyinstaller": pip puts that command in a
:: Scripts folder that is often not on PATH, and the build then fails with
:: "'pyinstaller' is not recognized" after everything else has succeeded.

if %ONEFILE%==1 (
    echo        Mode: single-file executable
    python -m PyInstaller dicomviewer.spec ^
        --onefile ^
        --windowed ^
        --name "DICOM Viewer" ^
        --distpath dist\windows ^
        --noconfirm
) else (
    echo        Mode: folder distribution  (recommended - faster startup)
    :: No --windowed here: the spec already sets console=False, and since
    :: PyInstaller 6 a spec file refuses command-line options of its own.
    python -m PyInstaller dicomviewer.spec ^
        --distpath dist\windows ^
        --noconfirm
)

if errorlevel 1 ( echo ERROR: PyInstaller build failed. & pause & exit /b 1 )

:: ── Done ─────────────────────────────────────────────────────────────────────
echo [4/4] Done.
echo.

if %ONEFILE%==1 (
    echo  Output:  dist\windows\DICOM Viewer.exe
) else (
    echo  Output:  dist\windows\DICOM Viewer\DICOM Viewer.exe
    echo  Tip:     You can create a shortcut to that .exe or zip the whole folder
    echo           to distribute.
)

echo.
pause
