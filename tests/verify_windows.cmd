@echo off
setlocal
if not defined BLENDER set "BLENDER=%ProgramFiles%\Blender Foundation\Blender 5.3\blender.exe"
if not exist "%BLENDER%" (
    echo Set BLENDER to the full path to blender.exe for Blender 5.3 x64.
    exit /b 1
)
set "PACKAGE=%~dp0..\dist\comfy_studio-0.6.0-windows-x64.zip"
if not exist "%PACKAGE%" (
    echo Missing the Windows extension ZIP in dist.
    exit /b 1
)
set "SERVER="
if /i "%~1"=="live" set "SERVER=http://127.0.0.1:8188"
set "COMFY_API_KEY="
set "BLENDER_USER_CONFIG="
set "BLENDER_USER_SCRIPTS="
set "BLENDER_USER_EXTENSIONS="
set "BLENDER_USER_DATAFILES="
set "BLENDER_USER_RESOURCES=%TEMP%\ComfyBlender-%RANDOM%-%RANDOM%"
mkdir "%BLENDER_USER_RESOURCES%" || exit /b 1
set "LOG=%BLENDER_USER_RESOURCES%\test.log"
echo Running in a disposable profile. Leave the test window in front.
echo Log is at "%LOG%"
"%BLENDER%" --factory-startup --disable-autoexec --enable-event-simulate --python-exit-code 1 -P "%~dp0host.py" -- "%PACKAGE%" %SERVER% > "%LOG%" 2>&1
if errorlevel 1 goto failed
findstr /C:"PASS browser host win32" "%LOG%" || goto failed
exit /b 0
:failed
type "%LOG%"
echo Browser test failed. See "%LOG%".
exit /b 1
