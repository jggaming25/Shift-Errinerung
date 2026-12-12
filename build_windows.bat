@echo off
setlocal
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --clean ShiftErrinerung.spec
echo.
echo Fertig: dist\Shift Errinerung.exe
echo Fuer den Setup-Installer installer.iss mit Inno Setup 6 kompilieren.
pause
