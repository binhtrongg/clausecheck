<#
.SYNOPSIS
  Register the daily backup as a scheduled task of the signed-in user.
.DESCRIPTION
  Docker Desktop only runs inside a user session, so the task does too and stores no password.
  A run that was missed (machine off, nobody signed in) starts as soon as it can.
  Run it again after moving the repository. -At is the machine's local time.
#>
param(
    [string]$At = '12:00',
    [string]$TaskName = 'ClauseCheck Backup'
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'backup-postgres.ps1'
$user = "$env:USERDOMAIN\$env:USERNAME"
$arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
