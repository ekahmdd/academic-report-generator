$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$config = Join-Path $root '.env'
if (!(Test-Path -LiteralPath $config)) {
    function New-Secret {
        $buffer = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
        return ([BitConverter]::ToString($buffer)).Replace('-', '').ToLowerInvariant()
    }
    $lines = @(
        "REPORT_API_TOKEN=$(New-Secret)", "RUNNER_TOKEN=$(New-Secret)",
        "POSTGRES_PASSWORD=$(New-Secret)", 'OPENAI_API_KEY=',
        'OPENAI_MODEL=gpt-6.1-terra', 'LLM_MODE=live', 'SANDBOX_IMAGE=python:3.12-slim'
    )
    [IO.File]::WriteAllLines($config, $lines, [Text.UTF8Encoding]::new($false))
}
# Restrict secrets to the current Windows account, SYSTEM, and administrators.
$acl = Get-Acl -LiteralPath $config
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in @([Security.Principal.WindowsIdentity]::GetCurrent().User.Value, 'S-1-5-18', 'S-1-5-32-544')) {
    $identity = [Security.Principal.SecurityIdentifier]::new($sid)
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($identity, 'FullControl', 'Allow')
    $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $config -AclObject $acl
$fontDir = Join-Path $root 'fonts'
New-Item -ItemType Directory -Force -Path $fontDir | Out-Null
foreach ($name in @('times.ttf','timesbd.ttf','timesbi.ttf','timesi.ttf','cour.ttf','courbd.ttf','courbi.ttf','couri.ttf')) {
    $source = Join-Path "$env:WINDIR/Fonts" $name
    if (!(Test-Path -LiteralPath $source)) { throw "Font tidak tersedia: $name" }
    Copy-Item -LiteralPath $source -Destination (Join-Path $fontDir $name)
}
Write-Host 'Konfigurasi privat dan 8 font lokal sudah disiapkan. Nilai rahasia tidak ditampilkan.'
Write-Host 'Folder fonts hanya untuk pemakaian lokal; jangan unggah atau bagikan font Windows.'
