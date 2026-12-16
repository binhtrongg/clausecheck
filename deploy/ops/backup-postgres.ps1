<#
.SYNOPSIS
  Daily Postgres dump for the Windows demo machine (docs/DEPLOY.md, section 5).
.DESCRIPTION
  Dumps inside the container, checks the dump with pg_restore -l, copies it out and keeps the
  newest daily-* files. A dump holds users' conversations: it stays on this machine.
  The data policy page promises that a deleted conversation is gone from these copies within
  KeepDays days, so old copies are removed even when today's dump fails.
  Only daily-* files are ever removed; pre-*.dump files made before a deploy are left alone.
  No secrets: the database credentials are read from the container's own environment.
  ASCII only: Windows PowerShell 5.1 misreads UTF-8 without a BOM.
#>
param(
    [string]$BackupDir = "$env:USERPROFILE\ops\backups",
    [string]$LogFile = "$env:USERPROFILE\ops\backup.log",
    [string]$Container = 'clausecheck-postgres-1',
    [string]$Docker = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe',
    [int]$KeepCount = 3,
    [int]$KeepDays = 3
)

# Native tools write to stderr; failures are read from the exit code instead.
$ErrorActionPreference = 'Continue'
$StampFormat = 'yyyyMMdd-HHmm'
$FailedFlag = Join-Path (Split-Path $LogFile -Parent) 'backup.FAILED'
$InContainer = '/tmp/daily.dump'

function Write-Log([string]$Message) {
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message" | Add-Content -Path $LogFile
}

function Assert-Success([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed with exit code $LASTEXITCODE" }
}

function Get-DailyDumps {
    # Newest first; the time in the name sorts the same way as the text.
    Get-ChildItem -Path $BackupDir -Filter 'daily-*.dump' -File | Sort-Object Name -Descending
}

function Remove-OldDumps {
    $oldest = (Get-Date).AddDays(-$KeepDays)
    $index = 0
    foreach ($file in @(Get-DailyDumps)) {
        $index++
        $stamp = $file.BaseName.Substring('daily-'.Length)
        $taken = [datetime]::ParseExact($stamp, $StampFormat, $null)
        if ($index -gt $KeepCount -or $taken -lt $oldest) {
            Remove-Item -LiteralPath $file.FullName -Force -ErrorAction Stop
            Write-Log "removed $($file.Name)"
        }
    }
}

function New-Dump {
    $name = "daily-$(Get-Date -Format $StampFormat).dump"
    $target = Join-Path $BackupDir $name
    $partial = "$target.partial"
    # Written and checked in the container: PowerShell would corrupt a binary redirect.
    $dump = 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -Fc -f ' + $InContainer +
        ' && pg_restore -l ' + $InContainer + ' > /dev/null'
    try {
        & $Docker exec $Container sh -c $dump
        Assert-Success 'pg_dump'
        & $Docker cp "${Container}:$InContainer" $partial
        Assert-Success 'docker cp'
        if ((Get-Item -LiteralPath $partial).Length -eq 0) { throw 'the dump is empty' }
        Move-Item -LiteralPath $partial -Destination $target -Force -ErrorAction Stop
    } finally {
        & $Docker exec $Container rm -f $InContainer
        Remove-Item -LiteralPath $partial -Force -ErrorAction SilentlyContinue
    }
    Write-Log "ok $name $((Get-Item -LiteralPath $target).Length) bytes"
}

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
try {
    Remove-OldDumps
    New-Dump
    Remove-OldDumps
    Remove-Item -LiteralPath $FailedFlag -Force -ErrorAction SilentlyContinue
} catch {
    Write-Log "FAILED: $_"
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $_" | Set-Content -Path $FailedFlag
    exit 1
}
