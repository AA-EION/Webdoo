# Webdoo installer for Windows (Linux and macOS: install.sh).
#
#   irm https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.ps1 | iex
#
# With options:
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.ps1))) -Instance acme -Port 8080
#
# Webdoo runs in Docker on Windows (Docker Desktop with WSL 2). The installer
# checks that Docker is installed and running, starts Docker Desktop when it
# is stopped, offers to install it with winget when it is missing, and then
# deploys the single-file compose (deploy/webdoo-compose.yaml) with every image
# from ghcr.io. One run installs one site.
#
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
param(
    [string]$Instance = "webdoo",
    [int]$Port = 8069,
    [string]$Version = "",
    [string]$Dir = "",
    [switch]$Public,
    [switch]$Yes,
    [string]$Compose = "",
    [switch]$NoPull
)

$ErrorActionPreference = "Stop"
$Repo = "AA-EION/Webdoo"
$Series = "20.0"

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor White }
function Info($text) { Write-Host "    $text" }
function Fail($text) { Write-Host ""; Write-Host "error: $text" -ForegroundColor Red; throw $text }
function Ask($question) {
    if ($Yes) { return $true }
    $answer = Read-Host "? $question [y/N]"
    return $answer -match '^(y|yes|s|si)$'
}
# Windows PowerShell 5.1 turns what a program writes to stderr into an error that
# stops the script when its output is redirected.
function Test-Command([scriptblock]$command) {
    $ErrorActionPreference = "Continue"
    & $command *> $null
    return $LASTEXITCODE -eq 0
}
function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    return Test-Command { docker info }
}

Write-Host "Webdoo installer " -NoNewline -ForegroundColor White
Write-Host "· the lightweight, self-hosted website builder" -ForegroundColor DarkGray

if ($Instance -notmatch '^[a-z][a-z0-9]{2,30}$') { Fail "-Instance: lowercase letters and digits, 3 to 31 characters" }

# -- release ----------------------------------------------------------------
if (-not $Version) {
    try {
        $latest = Invoke-WebRequest -Uri "https://github.com/$Repo/releases/latest" -MaximumRedirection 5 -UseBasicParsing
        $url = $latest.BaseResponse.ResponseUri.AbsoluteUri
        if (-not $url) { $url = $latest.BaseResponse.RequestMessage.RequestUri.AbsoluteUri }
        if ($url -match '/tag/v?([0-9][0-9.]*)$') { $Version = $Matches[1] }
    } catch { }
    if (-not $Version) { $Version = $Series }
}
if ($Version -notmatch '^[0-9]+\.[0-9]+(\.[0-9]+)*$') { Fail "-Version: like 20.0 or 20.0.1" }
$Ref = if (($Version -split '\.').Count -le 2) { $Version } else { "v$Version" }

# -- Docker -----------------------------------------------------------------
Step "Checking Docker"
if (-not (Test-Docker)) {
    $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path $desktop) {
        Info "Docker Desktop is installed but not running: starting it"
        Start-Process $desktop
        $i = 0
        while (-not (Test-Docker)) {
            $i++; if ($i -gt 90) { Fail "Docker did not start; open Docker Desktop and run this again" }
            Start-Sleep -Seconds 2
        }
    } elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        if (Ask "Docker Desktop is required. Install it now with winget?") {
            winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
            Fail "Docker Desktop is installed. Restart Windows if it asks you to, start Docker Desktop once and run this again"
        }
        Fail "Docker Desktop is required: https://docs.docker.com/desktop/setup/install/windows-install/"
    } else {
        Fail "Docker Desktop is required: https://docs.docker.com/desktop/setup/install/windows-install/"
    }
}
if (-not (Test-Command { docker compose version })) { Fail "Docker Compose v2 is required (docker compose); update Docker Desktop" }
$dockerVersion = docker version --format '{{.Server.Version}}'
Info "Docker $dockerVersion running"
# Updates recreate containers on several networks, which Docker allows since version 25.
$dockerMajor = 0
if ([int]::TryParse(("$dockerVersion" -split '\.')[0], [ref]$dockerMajor) -and $dockerMajor -lt 25) { Fail "Docker 25 or newer is required: update Docker Desktop and run this again" }

# -- deploy -----------------------------------------------------------------
if (-not $Dir) { $Dir = Join-Path $HOME "webdoo\$Instance" }
$Bind = if ($Public) { "0.0.0.0" } else { "127.0.0.1" }

Step "Preparing $Dir"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$composeFile = Join-Path $Dir "compose.yaml"
if ($Compose) {
    Copy-Item $Compose $composeFile -Force
} else {
    Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/$Repo/$Ref/deploy/webdoo-compose.yaml" -OutFile $composeFile
}
$envText = @"
# Webdoo $Instance. Change WEBDOO_VERSION only through the orchestrator
# (Settings > Webdoo), which checks versions and migrations first.
WEBDOO_INSTANCE=$Instance
WEBDOO_VERSION=$Version
WEBDOO_PORT=$Port
WEBDOO_BIND=$Bind
"@
[System.IO.File]::WriteAllText((Join-Path $Dir ".env"), $envText.Replace("`r`n", "`n"))
Info "compose.yaml and .env ready (Webdoo $Version, orchestrator latest)"

Step "Starting Webdoo (first start installs the site: a few minutes)"
$pull = if ($NoPull) { "never" } else { "always" }
Push-Location $Dir
try {
    docker compose up -d --pull $pull --wait --wait-timeout 900
    if ($LASTEXITCODE -ne 0) {
        docker compose ps -a
        docker compose logs --tail 80
        Fail "Webdoo did not start"
    }
} finally { Pop-Location }

$ErrorActionPreference = "Continue"
$master = docker run --rm -v "webdoo_${Instance}_secrets:/s:ro" --network none --entrypoint cat postgres:16-alpine /s/admin_password 2>$null

Write-Host ""
Write-Host "  Webdoo is ready  " -ForegroundColor White
Write-Host ""
Write-Host "    Open:             http://localhost:$Port" -ForegroundColor White
Write-Host "    Files:            $Dir (cd there for docker compose ps, logs, down)"
Write-Host "    User:             admin"
Write-Host "    Password:         $master"
Write-Host ""
Write-Host "    Put a reverse proxy with TLS in front before publishing the site." -ForegroundColor DarkGray
Write-Host "    Docs: https://github.com/$Repo/blob/$Series/doc/webdoo/deploy.md" -ForegroundColor DarkGray
Write-Host ""
