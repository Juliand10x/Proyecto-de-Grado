# Registra una tarea programada diaria en Windows para ejecutar src.daily_job a las 8:00 PM (hora Colombia)
param(
    [string]$TaskName = "MeliArbitrageDailyJob",
    [string]$RunAt = "20:00"
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Error "No se encontró el entorno virtual en: $PythonExe"
    exit 1
}

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "-m src.daily_job" -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $RunAt
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Captura diaria de TRM (datos.gov.co) y señales de Mercado Libre (Fase 2)" -Force
Write-Host "Tarea programada '$TaskName' registrada exitosamente para ejecutarse cada día a las $RunAt." -ForegroundColor Green
