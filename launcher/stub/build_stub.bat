@echo off
rem T-017: compila os atalhos "Open Launcher.exe" e "Jogar LBPKarting.exe" (stub nativo, sem console) com o MSVC local.
rem Nao baixa nada. Sem icone do jogo: o .exe do pacote nao leva arte da Sony (o do PC de desenvolvimento poderia levar
rem user\lbpk.ico, mas aqui o stub e so atalho).
rem Uso: build_stub.bat                  -> grava "Abrir Launcher.exe" na raiz do port (fora do git; T-312)
rem      build_stub.bat public <pasta>   -> grava o "Abrir Launcher.exe" dentro do pacote (kit\montar_pacote.py)
setlocal
cd /d "%~dp0"
set "ROOT=%~dp0..\.."
set "MODE=%~1"
set "NOME=Abrir Launcher.exe"
if /i "%MODE%"=="public" (set "OUT=%~2") else (set "OUT=%ROOT%" & set "NOME=Abrir Launcher.exe")
if "%OUT%"=="" exit /b 2
set "OBJ=%TEMP%\lbpk_stub"
if /i "%MODE%"=="public" set "OBJ=%~2\_stub_obj"
if not exist "%OBJ%" mkdir "%OBJ%"
set "VC=C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not exist "%VC%" (
  for /f "usebackq delims=" %%I in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath`) do set "VC=%%I\VC\Auxiliary\Build\vcvars64.bat"
)
if not exist "%VC%" ( echo ERRO: vcvars64.bat nao achado (Visual Studio com C++?) & exit /b 1 )
call "%VC%" >nul || exit /b 1
cl /nologo /utf-8 /O2 /W3 /DUNICODE /D_UNICODE /Fo"%OBJ%\\" abrir_launcher.c /Fe"%OUT%\%NOME%" ^
  /link /SUBSYSTEM:WINDOWS user32.lib shell32.lib ole32.lib advapi32.lib || exit /b 1
rem T-317: o "Jogar LBPKarting.exe" saiu do pacote: abria o exe sem o ELF, sem a chave RIF e sem o /dev_hdd0 (o JOGAR do
rem launcher faz isso). O pacote leva so o "Abrir Launcher.exe".
if /i "%MODE%"=="public" rmdir /s /q "%OBJ%" 2>nul
echo OK: %OUT%\%NOME%
