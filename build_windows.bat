@echo off
REM Builds dist\EzyInternet\EzyInternet.exe (a folder you can copy anywhere)
REM and, if Inno Setup 6 is installed, the installer installer\Output\EzyInternet-Setup-*.exe
cd /d "%~dp0"
python -m pip install -q -r requirements.txt pyinstaller
python make_icon.py
python tools\make_version_info.py
python -m PyInstaller --noconfirm --windowed --name EzyInternet --icon assets\ezy.ico --version-file build\version_info.txt ^
  --collect-all libtorrent --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtPdf --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick main.py
xcopy /E /I /Y /Q browser_extension dist\EzyInternet\browser_extension >nul
set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if exist "%ISCC%" ("%ISCC%" /Q installer\EzyInternet.iss) else (echo Inno Setup not found - skipped the installer. Get it from https://jrsoftware.org/isinfo.php)
echo.
echo Done: dist\EzyInternet\EzyInternet.exe
pause
