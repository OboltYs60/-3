@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Dog Cake v2.2.0

set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo.
        echo Python не найден. Установите Python 3.11 или новее:
        echo https://www.python.org/downloads/
        echo При установке отметьте Add Python to PATH.
        echo.
        pause
        exit /b 1
    )
    set "PY=py"
)

if not exist "instance\zooshop.db" (
    echo Готовлю базу данных...
    %PY% init_db.py
)

%PY% -c "import flask, flask_sqlalchemy" >nul 2>nul
if errorlevel 1 (
    echo Устанавливаю зависимости...
    %PY% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Не удалось установить зависимости.
        echo Проверьте подключение к интернету и что Python установлен.
        pause
        exit /b 1
    )
)

echo.
echo Dog Cake запускается...
echo Откройте http://127.0.0.1:5000
echo Чтобы остановить сервер, закройте это окно или нажмите Ctrl+C.
echo.
start "" "http://127.0.0.1:5000"
%PY% app.py
echo.
echo Сервер остановлен.
pause
