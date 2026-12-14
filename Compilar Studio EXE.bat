@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Compilando MW1 Translation Studio (.exe)

rem =====================================================================
rem  Compila o MW1 Translation Studio em um unico .exe (PyInstaller)
rem  - Icone: mw.ico (da pasta do projeto)
rem  - O .exe final fica NA PASTA DO PROJETO, ao lado de translation\,
rem    config e legendas (o Studio procura os dados ao lado do .exe)
rem =====================================================================

cd /d "%~dp0"

set "APP_NAME=MW1 Translation Studio"
set "ENTRY=MW1 TRANSLATION STUDIO.py"
set "ICON=mw.ico"
set "WORK=%~dp0build_studio"

echo.
echo ==============================================================
echo   MW1 Translation Studio - Compilacao em .exe unico
echo ==============================================================
echo.

rem ---------- 1. Python ----------
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [ERRO] Python nao encontrado. Instale o Python e marque "Add to PATH".
    goto :fim_erro
)
echo [OK] Python:
%PY% --version

rem ---------- 2. Arquivos necessarios ----------
if not exist "%ENTRY%" (
    echo [ERRO] Arquivo "%ENTRY%" nao encontrado nesta pasta.
    goto :fim_erro
)
if not exist "installer_template.py" (
    echo [ERRO] Arquivo "installer_template.py" nao encontrado nesta pasta.
    goto :fim_erro
)
rem Modulos importados pelo Studio: se faltar um, o PyInstaller gera o .exe mesmo assim e o Studio
rem so quebra ao abrir. Por isso a conferencia e feita antes de compilar.
for %%F in (cod4_dicionario.py mwr_fastfile.py studio_common.py studio_ui.py studio_strings.py studio_csv.py studio_installer.py studio_port.py studio_build.py studio_translate.py studio_tools.py studio_persistence.py studio_meta.py) do (
    if not exist "%%F" (
        echo [ERRO] Arquivo "%%F" nao encontrado nesta pasta.
        goto :fim_erro
    )
)
echo [OK] Modulos do Studio encontrados.
set "ICON_ARGS="
if exist "%ICON%" (
    echo [OK] Icone encontrado: %ICON%
    set ICON_ARGS=--icon "%~dp0%ICON%" --add-data "%~dp0%ICON%;."
) else (
    echo [AVISO] "%ICON%" nao encontrado: o .exe sera gerado com o icone padrao.
)

rem ---------- 3. PyInstaller, Pillow e deep-translator ----------
rem PyInstaller e obrigatorio. Pillow (imagens do instalador) e deep-translator (motor "Google Tradutor")
rem sao opcionais, mas so entram no .exe se estiverem instalados na hora de compilar.
%PY% -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo.
    echo [..] PyInstaller nao encontrado. Instalando via pip...
    %PY% -m pip install --upgrade pyinstaller
    %PY% -m PyInstaller --version >nul 2>nul
    if errorlevel 1 (
        echo [ERRO] Nao foi possivel instalar o PyInstaller.
        goto :fim_erro
    )
)
echo [OK] PyInstaller:
%PY% -m PyInstaller --version

%PY% -c "import PIL" >nul 2>nul
if errorlevel 1 (
    echo [..] Pillow nao encontrado. Instalando via pip...
    %PY% -m pip install pillow
    %PY% -c "import PIL" >nul 2>nul
    if errorlevel 1 echo [AVISO] Pillow nao instalado: o .exe sai sem a pre-visualizacao de imagens.
)
%PY% -c "import deep_translator" >nul 2>nul
if errorlevel 1 (
    echo [..] deep-translator nao encontrado. Instalando via pip...
    %PY% -m pip install deep-translator
    %PY% -c "import deep_translator" >nul 2>nul
    if errorlevel 1 echo [AVISO] deep-translator nao instalado: o .exe sai sem o motor "Google Tradutor".
)
echo [OK] Dependencias conferidas.

rem ---------- 4. O .exe antigo nao pode estar aberto ----------
if exist "%APP_NAME%.exe" (
    del /f /q "%APP_NAME%.exe" >nul 2>nul
    if exist "%APP_NAME%.exe" (
        echo.
        echo [ERRO] "%APP_NAME%.exe" esta aberto. Feche o Studio e rode este .bat de novo.
        goto :fim_erro
    )
)

rem ---------- 5. Compilacao ----------
rem (caminhos completos: o PyInstaller resolve caminhos relativos a partir da pasta do .spec)
echo.
echo [..] Compilando (pode levar de 1 a 3 minutos)...
echo.
if exist "%WORK%" rmdir /s /q "%WORK%"

%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "%APP_NAME%" ^
    %ICON_ARGS% ^
    --add-data "%~dp0installer_template.py;." ^
    --hidden-import PIL._tkinter_finder ^
    --hidden-import mwr_fastfile ^
    --distpath "%WORK%\dist" ^
    --workpath "%WORK%\build" ^
    --specpath "%WORK%" ^
    "%~dp0%ENTRY%"
if errorlevel 1 (
    echo.
    echo [ERRO] O PyInstaller falhou. Veja as mensagens acima.
    goto :fim_erro
)
if not exist "%WORK%\dist\%APP_NAME%.exe" (
    echo.
    echo [ERRO] O .exe nao foi gerado.
    goto :fim_erro
)

rem ---------- 6. Move o .exe para a pasta do projeto e limpa ----------
move /y "%WORK%\dist\%APP_NAME%.exe" "%~dp0%APP_NAME%.exe" >nul
if errorlevel 1 (
    echo [ERRO] Nao foi possivel mover o .exe para a pasta do projeto.
    goto :fim_erro
)
rmdir /s /q "%WORK%" >nul 2>nul
if exist "__pycache__" rmdir /s /q "__pycache__" >nul 2>nul

echo.
echo ==============================================================
echo   SUCESSO! "%APP_NAME%.exe" criado nesta pasta:
echo   %~dp0
echo.
echo   Mantenha o .exe nesta pasta: ele usa translation\, o config
echo   e as legendas que estao ao lado dele.
echo   Se editar o cod4_dicionario.py, rode este .bat de novo.
echo ==============================================================
echo.
pause
exit /b 0

:fim_erro
echo.
echo A compilacao NAO foi concluida.
echo.
pause
exit /b 1
