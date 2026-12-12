param(
    [switch]$Install,
    [switch]$InstallMotrix
)

$ErrorActionPreference = 'Continue'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
} catch {
    # PowerShell 7 already negotiates TLS correctly.
}
$root = Split-Path -Parent $PSScriptRoot
$programFiles = if ($env:ProgramFiles) { $env:ProgramFiles } else { 'C:\Program Files' }
$programFilesX86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
if (-not $programFilesX86) { $programFilesX86 = 'C:\Program Files (x86)' }

function Has-Command([string]$name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

function Get-PythonCommand {
    $py = Get-Command py -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($py) {
        & $py.Source -3 --version 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            return [pscustomobject]@{ Exe = $py.Source; Args = @('-3') }
        }
    }
    $python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($python) {
        return [pscustomobject]@{ Exe = $python.Source; Args = @() }
    }
    return $null
}

function Get-PythonText($command) {
    if (-not $command) { return 'NO ENCONTRADO' }
    return ((@($command.Exe) + @($command.Args)) -join ' ')
}

function Find-MkvTool([string]$name) {
    $candidates = @(
        (Join-Path $root "tools\MKVToolNix\$name.exe"),
        (Join-Path $root "Herramientas\MKVToolNix\$name.exe"),
        (Join-Path $programFiles "MKVToolNix\$name.exe"),
        (Join-Path $programFilesX86 "MKVToolNix\$name.exe"),
        (Join-Path $env:LOCALAPPDATA "MKVToolNix\$name.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) {
        if ($cmd.Source) { return $cmd.Source }
        if ($cmd.Path) { return $cmd.Path }
    }
    return $null
}

function Find-Vlc {
    $candidates = @(
        (Join-Path $programFiles "VideoLAN\VLC\vlc.exe"),
        (Join-Path $programFilesX86 "VideoLAN\VLC\vlc.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    $cmd = Get-Command vlc.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    return $null
}

function Find-Motrix {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Motrix\Motrix.exe"),
        (Join-Path $programFiles "Motrix\Motrix.exe"),
        (Join-Path $programFilesX86 "Motrix\Motrix.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

function Refresh-Path {
    $current = $env:Path
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($current, $machine, $user) | Where-Object { $_ }) -join ';'
}

function Install-WingetPackage([string]$id) {
    Write-Host "Instalando $id ..."
    winget install --id $id --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Host "winget devolvio el codigo $LASTEXITCODE para $id." -ForegroundColor Yellow
    }
}

$python = Get-PythonCommand
$mkvmerge = Find-MkvTool "mkvmerge"
$mkvpropedit = Find-MkvTool "mkvpropedit"
$vlc = Find-Vlc
$motrix = Find-Motrix

Write-Host "=== Rebuild of Naruto Toolkit - Windows setup ===" -ForegroundColor Cyan
Write-Host "Repo: $root"
Write-Host ("Python:      " + (Get-PythonText $python))
Write-Host ("mkvmerge:    " + $(if ($mkvmerge) { $mkvmerge } else { "NO ENCONTRADO" }))
Write-Host ("mkvpropedit: " + $(if ($mkvpropedit) { $mkvpropedit } else { "NO ENCONTRADO" }))
Write-Host ("VLC:         " + $(if ($vlc) { $vlc } else { "NO ENCONTRADO" }))
Write-Host ("Motrix:      " + $(if ($motrix) { $motrix } else { "NO ENCONTRADO" }))
Write-Host ""

if ($Install) {
    if (-not (Has-Command winget)) {
        Write-Host "winget no esta disponible. Instala las dependencias manualmente." -ForegroundColor Yellow
    }
    else {
        $changed = $false
        if (-not $python) {
            Install-WingetPackage "Python.Python.3.12"
            $changed = $true
        }
        if (-not $mkvmerge) {
            Install-WingetPackage "MoritzBunkus.MKVToolNix"
            $changed = $true
        }
        if (-not $vlc) {
            Install-WingetPackage "VideoLAN.VLC"
            $changed = $true
        }
        if ($changed) {
            Refresh-Path
            Start-Sleep -Seconds 1
            $python = Get-PythonCommand
            $mkvmerge = Find-MkvTool "mkvmerge"
            $mkvpropedit = Find-MkvTool "mkvpropedit"
            $vlc = Find-Vlc
        }
    }
}

if ($InstallMotrix) {
    if ($motrix) {
        Write-Host "Motrix ya esta instalado; abriendolo..."
        Start-Process -FilePath $motrix
    }
    else {
        $installer = $null
        try {
            Write-Host "Buscando el instalador oficial de Motrix..."
            $release = Invoke-RestMethod `
                -Uri "https://api.github.com/repos/agalwood/Motrix/releases/latest" `
                -Headers @{ "User-Agent" = "Rebuild-of-Naruto-Toolkit" }
            $assets = @($release.assets | Where-Object { $_.name -match '^Motrix-Setup-.*\.exe$' })
            if ($env:PROCESSOR_ARCHITECTURE -match 'ARM64') {
                $asset = $assets | Where-Object { $_.name -match 'arm64' } | Select-Object -First 1
            }
            else {
                $asset = $assets | Where-Object { $_.name -notmatch 'arm64' } | Select-Object -First 1
            }
            if (-not $asset) { throw "No encontre el instalador en el release." }
            $url = [string]$asset.browser_download_url
            if ($url -notmatch '^https://github\.com/agalwood/Motrix/releases/download/') {
                throw "La URL del instalador no es oficial."
            }
            $installer = Join-Path $env:TEMP $asset.name
            Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing
            Write-Host "Ejecutando instalador: $installer"
            $process = Start-Process -FilePath $installer -ArgumentList '/S' -Wait -PassThru
            if ($process.ExitCode -ne 0) {
                throw "El instalador termino con codigo $($process.ExitCode)."
            }
            $motrix = Find-Motrix
            if ($motrix) { Start-Process -FilePath $motrix }
            else { Write-Host "Motrix se instalo, pero no encontre Motrix.exe. Abrelo manualmente." -ForegroundColor Yellow }
        }
        catch {
            Write-Host ("No se pudo instalar Motrix automaticamente: " + $_.Exception.Message) -ForegroundColor Yellow
            Write-Host "Descargalo de https://github.com/agalwood/Motrix/releases"
        }
        finally {
            if ($installer -and (Test-Path -LiteralPath $installer)) {
                Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

if (-not $python) {
    Write-Host "Falta Python. Instala Python 3.10+ y vuelve a ejecutar este script." -ForegroundColor Yellow
    Write-Host "Descarga: https://www.python.org/downloads/windows/"
    exit 1
}

$pyExe = $python.Exe
$pyArgs = @($python.Args)
& $pyExe @pyArgs (Join-Path $root "rebuild.py") doctor
Write-Host ""
Write-Host ("Siguiente paso: " + (Get-PythonText $python) + " rebuild.py init") -ForegroundColor Green
