<#
.SYNOPSIS
    Отключает автозапуск Mini Monitoring.

.EXAMPLE
    .\scripts\uninstall_autostart.ps1
#>
param(
    [string]$TaskName = "MiniMonitoring"
)

$ErrorActionPreference = "Stop"

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "Задача '$TaskName' не найдена — автозапуск уже отключён."
    return
}

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Автозапуск отключён: задача '$TaskName' удалена."
