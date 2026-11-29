# Tao tac vu Windows Task Scheduler: moi ngay lam moi gia tu web (vao hang cho duyet) va sao luu co so du lieu.
#
#   powershell -ExecutionPolicy Bypass -File deploy\schedule-refresh.ps1 -Time 06:00
#
# Tac vu chay bang tai khoan Windows dang dang nhap, can may bat vao gio da dat. Dung venv .venv cua du an neu co.
# Go bo:  schtasks /Delete /TN ViVaVi-RefreshPrices /F    va    schtasks /Delete /TN ViVaVi-Backup /F
param(
    [string]$Time = '06:00',
    [string]$BackupTime = '03:00',
    [string]$Project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path,
    [string]$Python = '',
    [int]$Limit = 30,
    [int]$Keep = 14
)
$ErrorActionPreference = 'Stop'

if (-not $Python) {
    $venv = Join-Path $Project '.venv\Scripts\python.exe'
    if (Test-Path $venv) { $Python = $venv } else { $Python = (Get-Command python -ErrorAction Stop).Source }
}

function Register-ViVaViTask($Name, $At, $Arguments, $Description) {
    $action = New-ScheduledTaskAction -Execute $Python -Argument $Arguments -WorkingDirectory $Project
    $trigger = New-ScheduledTaskTrigger -Daily -At $At
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Description $Description -Force | Out-Null
    Write-Host "Da tao tac vu '$Name' luc $At hang ngay: $Python $Arguments"
}

Register-ViVaViTask 'ViVaVi-RefreshPrices' $Time "manage.py refresh_prices --scope stale --limit $Limit --mode review" 'Vi va Vi: lam moi gia tu web, gia ve hang cho duyet'
Register-ViVaViTask 'ViVaVi-Backup' $BackupTime "manage.py backup_db --keep $Keep" 'Vi va Vi: sao luu co so du lieu SQLite'
Write-Host "Thu ngay: schtasks /Run /TN ViVaVi-Backup   (ket qua nam trong thu muc backups cua du an)"
