<#
.SYNOPSIS
    Включает автозапуск Mini Monitoring при входе в Windows.

.DESCRIPTION
    Создаёт задачу в Планировщике заданий. Приложение запускается без окна
    (pythonw.exe), логи пишутся в logs/app.log.

.EXAMPLE
    .\scripts\install_autostart.ps1

.EXAMPLE
    .\scripts\install_autostart.ps1 -TaskName "MiniMonitoringTest"
#>
param(
    [string]$TaskName = "MiniMonitoring"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Не найдено виртуальное окружение .venv в каталоге $root"
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    throw "Не найден файл .env — скопируйте .env.example и заполните настройки"
}

# Запускаем через PowerShell со скрытым окном: pythonw.exe не подходит,
# потому что uvicorn пишет логи в консоль и без неё падает
$launcher = Join-Path $root "scripts\run_server.ps1"
$arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$launcher`""
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$taskSettings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Days 0)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $taskSettings `
    -Principal $principal `
    -Description "Mini Monitoring — локальный мониторинг доступности" `
    -Force | Out-Null

Write-Host "Автозапуск включён: задача '$TaskName'."
Write-Host "Приложение будет запускаться при входе в Windows: http://127.0.0.1:8000/"
Write-Host "Проверить сейчас:            Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "Отключить автозапуск:        .\scripts\uninstall_autostart.ps1"
