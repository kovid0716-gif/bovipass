@echo off
chcp 65001 >nul
setlocal EnableExtensions
title BoviPass
cd /d "%~dp0"

rem ============================================================
rem  BoviPass - запуск одним двойным щелчком.
rem  Первый запуск ставит зависимости (5-10 минут), следующие - секунды.
rem ============================================================

if not defined PORT set "PORT=8000"
if not defined DEMO_USERS set "DEMO_USERS=1"
if not defined REFERENCE_DATE set "REFERENCE_DATE=auto"
set "SEED_URL=https://drive.usercontent.google.com/download?id=19lOWk1jO-AmbXYkMWYss2VHPZbGN3t7T&export=download&confirm=t"
set "VENV=backend\.venv"
set "PY=%VENV%\Scripts\python.exe"

echo.
echo   BoviPass - цифровой паспорт КРС
echo   --------------------------------
echo.

rem ---------- 1. Python ----------
set "SYSPY="
where py >nul 2>&1 && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "SYSPY=py -3"
if not defined SYSPY (
  where python >nul 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "SYSPY=python"
)
if not defined SYSPY (
  echo [!] Не найден Python 3.11 или новее.
  echo     Установите его с https://www.python.org/downloads/
  echo     и при установке отметьте галочку "Add python.exe to PATH".
  goto :fail
)

rem ---------- 2. Окружение и зависимости сервера ----------
if not exist "%PY%" (
  echo [1/4] Создаю окружение Python...
  %SYSPY% -m venv "%VENV%" || goto :fail
)
if not exist "%VENV%\.installed" (
  echo [2/4] Устанавливаю зависимости сервера, это нужно один раз...
  "%PY%" -m pip install -q --disable-pip-version-check -r backend\requirements.txt || goto :fail
  rem Windows Smart App Control может блокировать нативный модуль SQLAlchemy -
  rem тогда ставим версию на чистом Python.
  "%PY%" -c "import sqlalchemy.util" >nul 2>&1
  if errorlevel 1 (
    echo       Ставлю SQLAlchemy без нативных модулей...
    set "DISABLE_SQLALCHEMY_CEXT=1"
    "%PY%" -m pip install -q --disable-pip-version-check --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy || goto :fail
  )
  "%PY%" -c "import fastapi, sqlalchemy, openpyxl, rapidfuzz" || goto :fail
  echo ok> "%VENV%\.installed"
) else (
  echo [2/4] Зависимости сервера уже установлены.
)

rem ---------- 3. Интерфейс ----------
where npm >nul 2>&1
if errorlevel 1 (
  if exist "frontend\dist\index.html" (
    echo [3/4] Node.js не найден - использую уже собранный интерфейс.
    goto :data
  )
  echo [!] Не найден Node.js - он нужен один раз, чтобы собрать интерфейс.
  echo     Установите LTS-версию с https://nodejs.org/ и запустите start.bat снова.
  goto :fail
)
pushd frontend
if not exist "node_modules" (
  echo [3/4] Устанавливаю зависимости интерфейса, это нужно один раз...
  call npm ci --no-audit --no-fund --loglevel=error || (popd & goto :fail)
)
echo [3/4] Собираю интерфейс...
call npm run build --silent >nul 2>&1 || (echo [!] Сборка интерфейса не удалась. Подробности: cd frontend ^& npm run build & popd & goto :fail)
popd

:data
rem ---------- 4. Данные и запуск ----------
if not exist "data\case1.xlsx" (
  set "SEED_XLSX_URL=%SEED_URL%"
  echo [4/4] Файла data\case1.xlsx нет - при первом запуске данные скачаются по ссылке организаторов.
) else (
  echo [4/4] Данные: data\case1.xlsx
)

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>&1
if not errorlevel 1 (
  echo.
  echo [!] Порт %PORT% уже занят - возможно, BoviPass уже запущен.
  echo     Откройте http://localhost:%PORT% или закройте другое окно BoviPass.
  start "" "http://localhost:%PORT%"
  goto :end
)

echo.
echo   Открываю http://localhost:%PORT%
echo   Первый запуск загружает данные стада - это около 20 секунд.
echo   Вход: кнопка роли на странице входа (пароль demo2026).
echo   Чтобы остановить BoviPass, закройте это окно.
echo.
start "" /min cmd /c "timeout /t 8 /nobreak >nul & start http://localhost:%PORT%"
"%PY%" -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port %PORT%
goto :end

:fail
echo.
echo   Запуск не удался - сообщение выше подскажет, что исправить.
pause
exit /b 1

:end
endlocal
