<#
.SYNOPSIS
    Запускает сервер Mini Monitoring (используется задачей автозапуска).
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Set-Location $root
& (Join-Path $root ".venv\Scripts\python.exe") -m uvicorn app.main:app --host 127.0.0.1 --port 8000
