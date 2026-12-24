# Share CodeJudge from this computer through a free Cloudflare quick tunnel.
# Start: powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
# Stop:  powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Stop
# -Prepare builds and starts everything without a public address, to download it all in advance.
#
# Uses Docker Desktop if it is installed, or else the Docker engine inside a WSL distribution
# named "codejudge".
param([switch]$Prepare, [switch]$Stop)

Set-Location (Join-Path $PSScriptRoot '..')
$root = (Get-Location).Path
$settings = Join-Path $root '.env.demo'
$distribution = 'codejudge'
$useWsl = $false

function Invoke-Docker {
    docker @args
    if ($LASTEXITCODE -ne 0) { throw "docker $($args -join ' ') failed" }
}

function New-Secret {
    $bytes = New-Object byte[] 24
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    $generator.GetBytes($bytes)
    $generator.Dispose()
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    $env:WSL_UTF8 = '1'
    $useWsl = (Get-Command wsl.exe -ErrorAction SilentlyContinue) -and ((& wsl.exe --list --quiet) -contains $distribution)
    if (-not $useWsl) { throw 'Docker is missing. See "Demo from a Windows laptop" in docs/DEPLOYMENT.md.' }
    # WSL starts in the Linux path of the current folder, so relative paths work unchanged.
    function docker { & wsl.exe -d $distribution -u root -- docker @args }
    if (-not $Stop) {
        # WSL shuts a distribution down when no Windows process uses it.
        Start-Process wsl.exe -ArgumentList "-d $distribution -u root -- sleep infinity" -WindowStyle Hidden
        & wsl.exe -d $distribution -u root -- systemctl start docker
    }
}
$null = docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker is not running. Start Docker Desktop and wait until it is ready.' }

$compose = @('compose', '--env-file', '.env.demo', '-f', 'docker-compose.yml', '-f', 'docker-compose.demo.yml', '--profile', 'worker')

# Passwords are created once and stay in .env.demo, which Git ignores.
if (-not (Test-Path $settings)) {
    $lines = @(
        "JWT_SECRET=$(New-Secret)"
        "POSTGRES_PASSWORD=$(New-Secret)"
        'RABBITMQ_DEFAULT_USER=codejudge'
        "RABBITMQ_DEFAULT_PASS=$(New-Secret)"
        'ADMIN_EMAIL=admin@example.com'
        "ADMIN_PASSWORD=$((New-Secret).Substring(0, 16))"
        'VITE_API_URL=/api'
        'WORKER_CONCURRENCY=2'
        'MAX_PARALLEL_CONTAINERS=2'
    )
    [IO.File]::WriteAllText($settings, ($lines -join "`n") + "`n")
}
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }

if ($Stop) {
    Invoke-Docker @compose down
    if ($useWsl) { & wsl.exe --terminate $distribution | Out-Null }
    Write-Output 'The demo is offline. Its data is kept for the next start.'
    return
}

# One image at a time keeps memory use low.
$images = [ordered]@{ python = 'py'; cpp = 'cpp'; javascript = 'js'; java = 'java'; go = 'go'; rust = 'rust' }
foreach ($language in $images.Keys) {
    Write-Output "Building the $language sandbox..."
    Invoke-Docker build --quiet -t "codejudge-$($images[$language]):2" -f "sandbox/Dockerfile.$language" .
}

Invoke-Docker @compose up -d --build --wait postgres rabbitmq redis api frontend
Invoke-Docker @compose exec -T api alembic upgrade head
Invoke-Docker @compose exec -T api python scripts/seed.py
# A new tunnel each time, so the address found in its log is always the current one.
Invoke-Docker @compose up -d --build worker beat caddy
if ($Prepare) {
    Write-Output 'Everything is ready. Run the script without -Prepare to get a public address.'
    return
}
Invoke-Docker @compose up -d --force-recreate tunnel

$address = $null
foreach ($attempt in 1..60) {
    $log = (docker @compose logs --no-color tunnel | Out-String)
    if ($log -match 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com') { $address = $Matches[0]; break }
    Start-Sleep -Seconds 1
}
if (-not $address) { throw 'Cloudflare gave no address. Check the internet connection and run the script again.' }

$password = (Get-Content $settings | Where-Object { $_ -like 'ADMIN_PASSWORD=*' }) -replace '^ADMIN_PASSWORD=', ''
Write-Output ''
Write-Output "Public address: $address"
Write-Output "Admin sign-in:  admin@example.com / $password"
Write-Output 'The address works while this computer is awake. It can take a minute to become reachable.'
