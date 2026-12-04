[CmdletBinding()]
param([switch]$CPU, [int]$Port = 18499, [string]$Device)
$ErrorActionPreference = 'Stop'
$backend = if ($CPU) { 'cpu' } else { 'vulkan' }
$cache = Join-Path $PSScriptRoot '.runtime'
$bin = Get-ChildItem -LiteralPath (Join-Path $cache $backend) -Recurse -File -Filter 'llama-server.exe' | Select-Object -First 1
if (-not $bin) { throw 'Install the matching backend with setup.ps1 first.' }
$hardware = if ($CPU) { @('-ngl', '0', '--no-mmproj-offload') } else { @('-ngl', '99') }
if ($Device) { $hardware += @('--device', $Device) }
& $bin.FullName --model (Join-Path $cache 'MiniCPM-OCR-1_0-Q8_0.gguf') --mmproj (Join-Path $cache 'mmproj-model-f16-4x.gguf') --host 127.0.0.1 --port $Port --alias minicpm-ocr --ctx-size 8192 --parallel 1 --jinja --reasoning off @hardware
exit $LASTEXITCODE
