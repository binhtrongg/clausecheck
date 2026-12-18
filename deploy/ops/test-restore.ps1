<#
.SYNOPSIS
  Prove that a dump can be restored, in a throwaway Postgres that has no network.
.DESCRIPTION
  Never touches the real database. Prints the schema version and row counts only, no content.
  The container and its data are removed at the end, whether the restore worked or not.
#>
param(
    [Parameter(Mandatory = $true)][string]$Dump,
    [string]$Image = 'postgres:18.7-alpine',
    [string]$Docker = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'
)

$ErrorActionPreference = 'Continue'
$name = 'clausecheck-restore-test'
$ReadySeconds = 60

function Assert-Success([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed with exit code $LASTEXITCODE" }
}

function Invoke-Sql([string]$Query) {
    $Query | & $Docker exec -i $name psql -U postgres -d postgres -tA -v ON_ERROR_STOP=1
    Assert-Success 'psql'
}

$failed = $false
try {
    & $Docker run -d --rm --name $name --network none `
        -e POSTGRES_HOST_AUTH_METHOD=trust $Image | Out-Null
    Assert-Success 'docker run'
    # Over TCP: the temporary server of the first start listens on the socket only.
    $ready = $false
    foreach ($second in 1..$ReadySeconds) {
        & $Docker exec $name pg_isready -q -h 127.0.0.1 -U postgres
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'the test database did not start' }
    & $Docker cp $Dump "${name}:/tmp/test.dump"
    Assert-Success 'docker cp'
    & $Docker exec $name pg_restore -U postgres -d postgres --no-owner --exit-on-error /tmp/test.dump
    Assert-Success 'pg_restore'
    "alembic: $(Invoke-Sql 'select version_num from alembic_version')"
    $tables = Invoke-Sql "select table_name from information_schema.tables
        where table_schema = 'public' order by 1"
    foreach ($table in $tables) { "$table rows: $(Invoke-Sql "select count(*) from $table")" }
    'restore ok'
} catch {
    "restore FAILED: $_"
    $failed = $true
} finally {
    & $Docker stop $name | Out-Null
}
if ($failed) { exit 1 }
