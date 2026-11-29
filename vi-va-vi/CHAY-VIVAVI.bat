@echo off
REM Vi va Vi - chay ban Django tren Windows. Nhap dup file nay.
REM Lan dau: tao moi truong ao, cai thu vien, tao co so du lieu va du lieu demo (can Python 3.11+ va internet).
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1

where python >nul 2>&1
if errorlevel 1 (
  echo Khong tim thay Python. Cai Python 3.11 tro len tai python.org roi chay lai.
  pause & exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/4] Tao moi truong ao .venv ...
  python -m venv .venv
  if errorlevel 1 (
    python -m venv --without-pip .venv
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo Khong tao duoc moi truong ao. Hay dat thu muc o duong dan ngan, vi du C:\vivavi
  pause & exit /b 1
)

".venv\Scripts\python.exe" -c "import django" >nul 2>&1
if errorlevel 1 (
  echo [2/4] Cai thu vien ...
  ".venv\Scripts\python.exe" -m pip --version >nul 2>&1
  if errorlevel 1 (
    python -m pip --python ".venv\Scripts\python.exe" install -r requirements.txt
  ) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  )
  if errorlevel 1 (
    echo Cai thu vien that bai. Kiem tra ket noi mang.
    pause & exit /b 1
  )
)

echo [3/4] Chuan bi co so du lieu ...
".venv\Scripts\python.exe" manage.py migrate --noinput
".venv\Scripts\python.exe" manage.py seed_catalog --if-empty
".venv\Scripts\python.exe" manage.py seed_demo

echo [4/4] Mo http://localhost:8000  (dong cua so nay de tat)
start "" "http://localhost:8000"
".venv\Scripts\python.exe" manage.py runserver 8000 --noreload
pause
