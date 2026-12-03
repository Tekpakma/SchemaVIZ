<#
.SYNOPSIS
  Runs SchemaViz against a local fake backend, for example to simulate Prod.

.DESCRIPTION
  Prepares the Django test backend (migrations, admin user, OAuth client, enabled
  QLab models, fake data) and starts it together with the frontend. The frontend
  signs in against the local backend with OIDC, like it does against COSMOS.

  Backend:  http://localhost:8000   (admin: dev / dev)
  Frontend: http://localhost:3000

.PARAMETER ReadOnly
  Mark the local source as read-only, the way Prod is configured on the test instance.

.PARAMETER Label
  Name of the source in the picker.

.PARAMETER Profile
  Dataset size (see `generate_fake_infra --help`), for example smoke or pagination.

.PARAMETER Extra
  Further sources to offer next to the local one, as a JSON array in the
  SCHEMA_VIZ_SOURCES format.

.EXAMPLE
  ./scripts/dev-stack.ps1 -ReadOnly -Label "Prod (simulated)"
#>
param(
  [switch]$ReadOnly,
  [string]$Label = 'Local backend',
  [string]$Profile = 'smoke',
  [string]$Extra = '',
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 3000
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$origin = "http://localhost:$BackendPort"

Push-Location $backend
try {
  uv sync
  uv run python manage.py migrate --noinput
  uv run python manage.py bootstrap_dev_backend `
    --profile $Profile `
    --redirect-uri "http://localhost:$FrontendPort/_schema-viz/auth/callback" `
    --redirect-uri "http://127.0.0.1:$FrontendPort/_schema-viz/auth/callback"
} finally {
  Pop-Location
}

$local = [ordered]@{
  id           = 'local'
  label        = $Label
  description  = 'Fake data from the local test backend'
  readOnly     = [bool]$ReadOnly
  serverBaseUrl = "$origin/schema-viz"
  oidc         = [ordered]@{
    issuer        = "$origin/django/oauth"
    clientId      = 'draw'
    providerLabel = $Label
  }
}
$sources = @($local)
if ($Extra) { $sources += @(ConvertFrom-Json $Extra) }

$env:SCHEMA_VIZ_AUTH_MODE = 'oidc'
$env:SCHEMA_VIZ_AUTH_SECRET = 'local-dev-secret-with-at-least-32-characters'
$env:SCHEMA_VIZ_SOURCES = ConvertTo-Json $sources -Depth 6 -Compress
$env:SCHEMA_VIZ_DEFAULT_SOURCE = 'local'
$env:PORT = "$FrontendPort"

$server = $null
try {
  $server = Start-Process -FilePath 'uv' `
    -ArgumentList @('run', 'python', 'manage.py', 'runserver', '--noreload', "$BackendPort") `
    -WorkingDirectory $backend -PassThru -NoNewWindow
  Write-Host "Backend:  $origin (admin: dev / dev)"
  Write-Host "Frontend: http://localhost:$FrontendPort"
  Push-Location $frontend
  try { bun --bun run dev } finally { Pop-Location }
} finally {
  if ($server -and -not $server.HasExited) {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$($server.Id)" -ErrorAction SilentlyContinue |
      ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  }
}
