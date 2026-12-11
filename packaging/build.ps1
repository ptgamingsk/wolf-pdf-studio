param([string]$SignThumbprint, [switch]$IncludeMsix)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Assert-Exit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed ($LASTEXITCODE)." }
}

python -m unittest discover -s tests -v
Assert-Exit "PDF integration tests"
python -m PyInstaller --noconfirm --clean --onedir --windowed --name WOLF-PDF-Studio --icon assets/wolf.ico --add-data "assets;assets" --collect-all tkinterdnd2 --collect-all pypdfium2_raw app.py
Assert-Exit "Freeze desktop application"
python packaging/license_notices.py
Assert-Exit "Third-party license inventory"
New-Item -ItemType Directory -Force release | Out-Null
if ($IncludeMsix -or $SignThumbprint) {
    $msixSdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" |
        Sort-Object { [version]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
    if (!$msixSdk) { throw "Windows SDK MakeAppx is required." }
    $sign = Join-Path $msixSdk.Directory.FullName "signtool.exe"
}
$exe = "dist/WOLF-PDF-Studio/WOLF-PDF-Studio.exe"

function Sign-Wolf([string]$path) {
    if ($SignThumbprint) {
        & $sign sign /sha1 $SignThumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $path
        Assert-Exit "Authenticode signing"
        & $sign verify /pa $path
        Assert-Exit "Authenticode verification"
    }
}
Sign-Wolf $exe

if ($env:RUNNER_TEMP) { $smokeLog = Join-Path $env:RUNNER_TEMP "wolf-pdf-smoke.txt" }
if (!$env:RUNNER_TEMP) { $smokeLog = Join-Path $env:TEMP "wolf-pdf-smoke.txt" }
function Test-WolfLaunch([string]$path) {
    Remove-Item $smokeLog -ErrorAction SilentlyContinue
    $info = [System.Diagnostics.ProcessStartInfo]::new()
    $info.FileName = (Resolve-Path -LiteralPath $path).Path
    $info.UseShellExecute = $false
    $info.WorkingDirectory = Split-Path -Parent $info.FileName
    $info.ArgumentList.Add('--smoke-ui')
    try {
        $process = [System.Diagnostics.Process]::Start($info)
    } catch {
        $errorCause = $_.Exception.GetBaseException()
        if ($errorCause -is [System.ComponentModel.Win32Exception]) {
            Write-Host ("Windows loader error: {0}" -f $errorCause.NativeErrorCode)
        }
        throw
    }
    if (!$process.WaitForExit(45000)) {
        $process.Kill()
        throw "Desktop smoke test timed out at $path."
    }
    if ($process.ExitCode -ne 0 -or !(Test-Path $smokeLog) -or (Get-Content $smokeLog -Raw) -ne "OK") {
        if (Test-Path $smokeLog) { Get-Content $smokeLog }
        throw "Desktop smoke test failed at $path."
    }
}
if ($env:GITHUB_ACTIONS -eq 'true') {
    $env:WOLF_UI_CAPTURES = (New-Item -ItemType Directory -Force release/screenshots).FullName
    python packaging/display_mode.py 1920 1080
    Assert-Exit "Configure Full HD display"
}
try {
    Test-WolfLaunch $exe
} finally {
    if (Test-Path Env:WOLF_UI_CAPTURES) {
        Remove-Item Env:WOLF_UI_CAPTURES
        python packaging/display_mode.py reset
        Assert-Exit "Restore Windows display"
    }
}



$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $iscc)) { throw "Inno Setup 6 is required." }
& $iscc packaging/setup.iss
Assert-Exit "Compile installer"
$installer = "release/WOLF-PDF-Studio-Setup-x64.exe"
Sign-Wolf $installer

if ($env:GITHUB_ACTIONS -eq 'true') {
    $installedName = 'WOLF-PDF-Studio-1.1.5.exe'
    $isolatedInstall = Join-Path $env:LOCALAPPDATA "Programs/WOLF PDF Studio"
    if (Test-Path $isolatedInstall) { throw "Expected a clean Windows installer test path." }
    $desktopLink = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'WOLF PDF Studio.lnk'
    $startLink = Join-Path ([Environment]::GetFolderPath('Programs')) 'WOLF PDF Studio/WOLF PDF Studio.lnk'
    $setup = Start-Process $installer -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
    if ($setup.ExitCode -ne 0 -or !(Test-Path "$isolatedInstall/$installedName")) {
        throw "Silent install failed."
    }
    $shell = New-Object -ComObject WScript.Shell
    $expected = Join-Path $isolatedInstall $installedName
    foreach ($shortcut in @($desktopLink, $startLink)) {
        if (!(Test-Path $shortcut) -or $shell.CreateShortcut($shortcut).TargetPath -ne $expected) {
            throw "Missing shortcut or incorrect target at $shortcut."
        }
    }
    $installedHash = (Get-FileHash -LiteralPath $expected -Algorithm SHA256).Hash
    $sourceHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    if ($installedHash -ne $sourceHash) {
        throw "The installed EXE differs from the tested source EXE. Installed: $installedHash. Source: $sourceHash."
    }
    $stream = [System.IO.File]::OpenRead($expected)
    try {
        $reader = [System.IO.BinaryReader]::new($stream)
        $stream.Position = 60
        $stream.Position = $reader.ReadInt32()
        $signature = $reader.ReadUInt32()
        $machine = $reader.ReadUInt16()
        if ($signature -ne 0x4550 -or $machine -ne 0x8664) {
            throw "Expected x64 PE headers. Signature: $signature. Machine: $machine."
        }
    } finally {
        $stream.Dispose()
    }
    Test-WolfLaunch $expected
    $uninstaller = Start-Process "$isolatedInstall/unins000.exe" -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
    if ($uninstaller.ExitCode -ne 0 -or (Test-Path "$isolatedInstall/$installedName")) {
        throw "Silent uninstall failed."
    }
    if ((Test-Path $desktopLink) -or (Test-Path $startLink)) {
        throw "Uninstall left a WOLF PDF Studio shortcut."
    }
}

if ($IncludeMsix) {
    $package = Join-Path $PWD ("build/msix-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force "$package/Logos" | Out-Null
    Copy-Item dist/WOLF-PDF-Studio/* $package -Recurse -Force
    Copy-Item packaging/AppxManifest.xml $package
    Copy-Item packaging/Logo*.png "$package/Logos"
    & $msixSdk.FullName pack /d $package /p release/WOLF-PDF-Studio-x64.msix /o
    Assert-Exit "Pack MSIX"
    Sign-Wolf "release/WOLF-PDF-Studio-x64.msix"
}
New-Item -ItemType File -Force dist/WOLF-PDF-Studio/portable.flag | Out-Null
Compress-Archive -Path dist/WOLF-PDF-Studio/* -DestinationPath release/WOLF-PDF-Studio-Portable-x64.zip -Force

if ($env:GITHUB_ACTIONS -eq 'true') {
    $portable = Join-Path $env:TEMP 'WOLF-PDF-Portable-Test'
    Expand-Archive release/WOLF-PDF-Studio-Portable-x64.zip -DestinationPath $portable
    if (!(Test-Path "$portable/portable.flag")) { throw "Portable marker is missing." }
    Test-WolfLaunch "$portable/WOLF-PDF-Studio.exe"
}

if ($env:GITHUB_ACTIONS -eq 'true') {
    python packaging/benchmark_startup.py $exe release/WOLF-PDF-Studio-1.1.5-startup-benchmark.json
    Assert-Exit "Compare frozen startup performance"
}

$outputs = @("release/WOLF-PDF-Studio-Setup-x64.exe", "release/WOLF-PDF-Studio-Portable-x64.zip")
if ($IncludeMsix) { $outputs += "release/WOLF-PDF-Studio-x64.msix" }
$checksums = foreach ($path in $outputs) {
    $file = Get-Item -LiteralPath $path
    "{0}  {1}" -f (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLower(), $file.Name
}
$checksums | Set-Content -Encoding ascii release/SHA256SUMS.txt
