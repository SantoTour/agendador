@echo off
setlocal
cd /d "%~dp0"
echo Verificando Python...
py -3 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3 nao encontrado. Instale em https://www.python.org/downloads/windows/
  echo Marque a opcao "Add Python to PATH" durante a instalacao.
  pause
  exit /b 1
)
py -3 -m pip install --upgrade pip
py -3 -m pip install -r requirements.txt
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name "Agendador de Energia" agendador.py
if errorlevel 1 (
  echo Falha ao gerar o executavel.
  pause
  exit /b 1
)
echo.
echo Executavel criado em: dist\Agendador de Energia.exe
pause
