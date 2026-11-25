@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Tao moi truong ao va cai thu vien ===
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv || (echo Can cai Python 3.10+ tu python.org & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller || (pause & exit /b 1)

echo === Tat FishyuHoshi.exe / Fishyu.exe / AutoStudy.exe cu neu dang chay ===
taskkill /f /im FishyuHoshi.exe >nul 2>&1
taskkill /f /im Fishyu.exe >nul 2>&1
taskkill /f /im AutoStudy.exe >nul 2>&1
timeout /t 1 /nobreak >nul
if exist dist\FishyuHoshi.exe del /f /q dist\FishyuHoshi.exe >nul 2>&1
if exist dist\FishyuHoshi.exe (
    echo.
    echo [LOI] Khong xoa duoc dist\FishyuHoshi.exe - file dang bi khoa.
    echo Hay tat Fishyu trong Task Manager, hoac doi Windows Defender quet xong roi chay lai.
    pause & exit /b 1
)

echo === Dong goi FishyuHoshi.exe ===
pyinstaller --noconfirm --clean --onefile --windowed --name FishyuHoshi --icon assets\fishyu.ico ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 --hidden-import pyaudiowpatch ^
  --collect-all uiautomation --collect-all playwright ^
  app.py || (pause & exit /b 1)

echo.
echo Xong! File exe nam o: %~dp0dist\FishyuHoshi.exe
pause
