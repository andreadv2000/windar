<#
.SYNOPSIS
    Build Windar: the UI, the Windar.exe folder (PyInstaller) and, if Inno Setup 6 is installed, the installer.

.EXAMPLE
    .\scripts\build.ps1            # everything; the installer lands in dist\Windar-Setup-<version>.exe
    .\scripts\build.ps1 -NoInstaller
    .\scripts\build.ps1 -Public    # for everyone: stops without Windar's public keys
#>
[CmdletBinding()]
param(
    [switch]$NoInstaller,
    [switch]$Public
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Invoke-Step([string]$name, [scriptblock]$command) {
    Write-Host "==> $name" -ForegroundColor Cyan
    # Windows PowerShell 5.1 turns a tool's progress on stderr into errors: judge by exit code only.
    $ErrorActionPreference = 'Continue'
    & $command 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "$name failed (exit code $LASTEXITCODE)" }
}

$publicOnly = if ($Public) { @('--public') } else { @() }
Invoke-Step 'Check the sign-in keys' { uv run python packaging/check_keys.py @publicOnly }
Invoke-Step 'Build the UI' { pnpm --dir frontend build }
Invoke-Step 'Prepare icon and version info' { uv run python packaging/prepare.py }
Invoke-Step 'Bundle Windar.exe' {
    uv run pyinstaller packaging/windar.spec --noconfirm --clean --distpath dist --workpath build/pyinstaller
}
Invoke-Step 'Collect the licenses' { uv run python packaging/licenses.py }

if ($NoInstaller) { return }

$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Warning 'Inno Setup 6 not found: dist\Windar\Windar.exe is built, the installer is not. Install it with: winget install JRSoftware.InnoSetup'
    return
}
# Right after PyInstaller, antivirus scanning can still hold the new files: try again a few times.
foreach ($attempt in 1..3) {
    try {
        Invoke-Step 'Build the installer' { & $iscc /Q packaging/installer.iss }
        break
    } catch {
        if ($attempt -eq 3) { throw }
        Write-Warning "$_; trying again in 10 seconds"
        Start-Sleep -Seconds 10
    }
}
Get-ChildItem dist\Windar-Setup-*.exe | Select-Object Name, @{ n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
