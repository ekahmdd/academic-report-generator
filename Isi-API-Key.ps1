$ErrorActionPreference = 'Stop'
$config = Join-Path $PSScriptRoot '.env'
if (!(Test-Path -LiteralPath $config)) { throw 'Jalankan Siapkan-Lokal.ps1 terlebih dahulu.' }
$secure = Read-Host 'Tempel OpenAI API key (input disembunyikan)' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    if ($key -notmatch '^sk-[A-Za-z0-9_-]{20,}$') { throw 'Bentuk API key tidak dikenali. Konfigurasi tidak diubah.' }
    $lines = [IO.File]::ReadAllLines($config)
    $updated = $false
    $lines = @($lines | ForEach-Object {
        if ($_ -match '^OPENAI_API_KEY=') { $updated = $true; 'OPENAI_API_KEY=' + $key } else { $_ }
    })
    if (!$updated) { $lines += 'OPENAI_API_KEY=' + $key }
    [IO.File]::WriteAllLines($config, $lines, [Text.UTF8Encoding]::new($false))
    Write-Host 'API key tersimpan secara lokal. Tidak ditampilkan dan tidak dikirim ke GitHub.'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    $key = $null
    $secure.Dispose()
}
