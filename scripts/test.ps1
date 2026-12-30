# SPDX-License-Identifier: Unlicense

[CmdletBinding()]
param(
    [switch]$BuildNative,
    [switch]$PerformanceDiagnostics
)

$ErrorActionPreference = 'Stop'
$env:PYTHONDONTWRITEBYTECODE = '1'
$root = Split-Path -Parent $PSScriptRoot

& (Join-Path $PSScriptRoot 'validate.ps1')

Push-Location $root
try {
    uv run --python 3.13 python .\scripts\check_markdown_links.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    uv run --python 3.13 --with 'lupa==2.6' --with 'pyyaml==6.0.3' python .\scripts\run_lua_tests.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    uv run --python 3.13 python .\scripts\test_automation.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    uv run --python 3.13 python .\scripts\test_bg3_patch.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    uv run --python 3.13 python .\scripts\test_nexus_release.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & (Join-Path $PSScriptRoot 'validate-workflows.ps1')
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    if ($BuildNative) {
        & (Join-Path $PSScriptRoot 'build-native.ps1') `
            -Configuration Release `
            -PerformanceDiagnostics:$PerformanceDiagnostics
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }
}
finally {
    Pop-Location
}
