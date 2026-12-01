@echo off
set "PULSE_GAME_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$taskDir=$env:PULSE_GAME_DIR; $taskShell=New-Object -ComObject WScript.Shell; $taskLink=$taskShell.CreateShortcut((Join-Path $taskDir 'Pulse City.lnk')); $taskLink.TargetPath=Join-Path $taskDir 'PulseCity.exe'; $taskLink.WorkingDirectory=$taskDir; $taskLink.Arguments=''; $taskLink.IconLocation=(Join-Path $taskDir 'PulseCity.exe')+',0'; $taskLink.Description='Pulse City'; $taskLink.Save()"
if errorlevel 1 exit /b 1
echo Pulse City shortcut created in this folder.
