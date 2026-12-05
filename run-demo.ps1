[CmdletBinding()]
param([switch]$CPU, [int]$Port = 18499, [ValidateSet('original','layouts','rescans')][string]$Suite = 'original')
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot 'demo_run.py'
foreach ($python in (Get-Command python -All -ErrorAction SilentlyContinue)) {
    if ($python.Source -like '*WindowsApps*') { continue }
    & $python.Source -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('PIL') is None)"
    if ($LASTEXITCODE -eq 0) {
        $argsForDemo = @($scriptPath, '--port', "$Port", '--suite', $Suite)
        if ($CPU) { $argsForDemo += '--cpu' }
        & $python.Source @argsForDemo
        exit $LASTEXITCODE
    }
}
throw 'Install dependencies in your Python environment: python -m pip install -r requirements.txt'
