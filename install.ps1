$ErrorActionPreference = "Stop"

$downloadUri = "https://raw.githubusercontent.com/deivis1998/orgraznizador_Carpeta/main/dist/OrganizadorWindows.exe"
$expectedHash = "D23EBEDAD13F7CAD2AF391DFE241A5A0EC22EDA185666CABF96E57B4C1766AD3"

if (-not $env:LOCALAPPDATA) {
    throw "No se encontró la carpeta local de datos de Windows."
}

$installDir = Join-Path $env:LOCALAPPDATA "Programs\OrganizadorWindows"
$exePath = Join-Path $installDir "organizador.exe"
$downloadPath = Join-Path $env:TEMP ("OrganizadorWindows-" + [guid]::NewGuid().ToString("N") + ".exe")

try {
    Invoke-WebRequest -Uri $downloadUri -OutFile $downloadPath -UseBasicParsing
    $actualHash = (Get-FileHash -LiteralPath $downloadPath -Algorithm SHA256).Hash
    if ($actualHash -ne $expectedHash) {
        throw "La verificación SHA-256 falló. No se instalará el archivo descargado."
    }

    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    Move-Item -LiteralPath $downloadPath -Destination $exePath -Force
}
finally {
    if (Test-Path -LiteralPath $downloadPath) {
        Remove-Item -LiteralPath $downloadPath -Force
    }
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$pathEntries = @()
if ($userPath) {
    $pathEntries = @($userPath -split ";" | Where-Object { $_.Trim() })
}
$pathAlreadyExists = $false
foreach ($entry in $pathEntries) {
    if ([string]::Equals(
        $entry.TrimEnd("\"),
        $installDir.TrimEnd("\"),
        [StringComparison]::OrdinalIgnoreCase
    )) {
        $pathAlreadyExists = $true
        break
    }
}

if (-not $pathAlreadyExists) {
    $newUserPath = if ($userPath) { "$userPath;$installDir" } else { $installDir }
    [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
}

$sessionPathExists = $false
foreach ($entry in ($env:Path -split ";")) {
    if ([string]::Equals(
        $entry.TrimEnd("\"),
        $installDir.TrimEnd("\"),
        [StringComparison]::OrdinalIgnoreCase
    )) {
        $sessionPathExists = $true
        break
    }
}
if (-not $sessionPathExists) {
    $env:Path = "$installDir;$env:Path"
}

Write-Host "Organizador Windows quedó instalado en: $exePath"
Write-Host "Puedes abrirlo desde PowerShell escribiendo: organizador"
Start-Process -FilePath $exePath
