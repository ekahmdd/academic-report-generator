$ErrorActionPreference = 'Stop'
$config = Join-Path $PSScriptRoot '.env'
$line = [IO.File]::ReadAllLines($config) | Where-Object { $_ -match '^REPORT_API_TOKEN=.' } | Select-Object -First 1
if (!$line) { throw 'Token belum disiapkan.' }
Set-Clipboard -Value $line.Substring('REPORT_API_TOKEN='.Length)
Write-Host 'Token akses disalin. Tempel ke Koneksi layanan, lalu hapus clipboard setelah digunakan.'
