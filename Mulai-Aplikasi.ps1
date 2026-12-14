$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
$dockerCandidates = @(
    $(if ($dockerCommand) { $dockerCommand.Source }),
    (Join-Path $env:LOCALAPPDATA 'Programs/DockerDesktop/resources/bin/docker.exe'),
    (Join-Path $env:ProgramFiles 'Docker/Docker/resources/bin/docker.exe')
)
$docker = $dockerCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (!$docker) { throw 'Docker Desktop belum terpasang. Pasang dan buka Docker Desktop terlebih dahulu.' }
$env:PATH = (Split-Path -Parent $docker) + [IO.Path]::PathSeparator + $env:PATH
& $docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker belum berjalan. Buka Docker Desktop, lalu coba lagi.' }
if (!(Test-Path -LiteralPath '.env')) { throw 'Jalankan Siapkan-Lokal.ps1 terlebih dahulu.' }
$hasKey = [bool]([IO.File]::ReadAllLines((Join-Path $PSScriptRoot '.env')) | Where-Object { $_ -match '^OPENAI_API_KEY=sk-.+' })
if (!$hasKey) { Write-Host 'API key belum diisi. Layanan dapat dimulai, tetapi pembuatan laporan live belum dapat digunakan.' }
& $docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Konfigurasi Compose tidak valid.' }
& $docker pull python:3.12-slim
if ($LASTEXITCODE -ne 0) { throw 'Pengunduhan image sandbox gagal.' }
& $docker compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Layanan belum berhasil dimulai.' }
Write-Host 'Buka http://localhost:8080. ClamAV mungkin masih menyiapkan database antivirus.'
Write-Host 'Jalankan Salin-Token-Akses.ps1 untuk menyalin token ke panel Koneksi layanan.'
