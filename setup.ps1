[CmdletBinding()]
param([switch]$CPU)
$ErrorActionPreference = 'Stop'
$cache = Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Force -Path $cache | Out-Null

function Get-CheckedFile([string]$Name, [string]$Hash, [string[]]$Sources) {
    $destination = Join-Path $cache $Name
    if (Test-Path -LiteralPath $destination) {
        if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -eq $Hash) { return $destination }
        throw "Hash mismatch for $destination. Inspect the existing file before retrying."
    }
    foreach ($url in $Sources) {
        $partial = "$destination.part"
        Write-Host "Downloading $Name"
        & curl.exe --silent --show-error --fail --location --connect-timeout 12 --max-time 900 --retry 2 --output $partial $url
        if ($LASTEXITCODE -eq 0 -and (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -eq $Hash) {
            Move-Item -LiteralPath $partial -Destination $destination -Force
            return $destination
        }
    }
    throw "Could not retrieve a verified copy of $Name."
}

$backend = if ($CPU) { 'cpu' } else { 'vulkan' }
$zipName = "llama-b11901-bin-win-$backend-x64.zip"
$zipHash = if ($CPU) {
    '039951745399d7c1228b1e882d6e41b24d393f1795e3a6e176162bfb8193500a'
} else {
    '6e3a253f45117d1aec2adb2de0699ded0f6dccb683a798802d9e0dabae291f2c'
}
$release = 'https://github.com/ggml-org/llama.cpp/releases/download/b11901'
$zip = Get-CheckedFile $zipName $zipHash @("$release/$zipName")
Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $cache $backend) -Force

$modelURL = 'https://huggingface.co/openbmb/MiniCPM-OCR-1.0-gguf/resolve/main'
$mirrorURL = 'https://modelscope.cn/models/OpenBMB/MiniCPM-OCR-1.0-gguf/resolve/master'
$files = [ordered]@{
    'MiniCPM-OCR-1_0-Q8_0.gguf' = '791486a476bdacb48acb3f31aa3a18dbb5be87e723a4074bcd13a37d61c852e2'
    'mmproj-model-f16-4x.gguf' = 'ceed82261b3b1380c3165f8b37c10117a50093be1362cbfeeb692fa036444682'
}
foreach ($name in $files.Keys) {
    Get-CheckedFile $name $files[$name] @("$modelURL/$name", "$mirrorURL/$name") | Out-Null
}
Write-Host "Ready: $cache"
