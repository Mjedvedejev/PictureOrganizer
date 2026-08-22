param(
    [string]$PythonPath = "python"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

# Stage Tcl/Tk in a short path before PyInstaller inspects it. This is harmless
# for a normal python.org installation and also supports portable Python
# runtimes whose original path is too long for Tcl 8.6 initialization.
$PythonRoot = (& $PythonPath -c "import sys; print(sys.prefix)").Trim()
$TclRoot = Join-Path $PythonRoot "tcl"
if (Test-Path $TclRoot) {
    $TclSource = Get-ChildItem $TclRoot -Directory | Where-Object {
        Test-Path (Join-Path $_.FullName "init.tcl")
    } | Select-Object -First 1
    $TkSource = Get-ChildItem $TclRoot -Directory | Where-Object {
        Test-Path (Join-Path $_.FullName "tk.tcl")
    } | Select-Object -First 1

    if ($TclSource -and $TkSource) {
        $StagingRoot = Join-Path $ProjectRoot ".pyinstaller-tcl"
        $TclDestination = Join-Path $StagingRoot $TclSource.Name
        $TkDestination = Join-Path $StagingRoot $TkSource.Name
        New-Item -ItemType Directory -Force $StagingRoot | Out-Null
        if (-not (Test-Path (Join-Path $TclDestination "init.tcl"))) {
            Copy-Item -Recurse -Force $TclSource.FullName $TclDestination
        }
        if (-not (Test-Path (Join-Path $TkDestination "tk.tcl"))) {
            Copy-Item -Recurse -Force $TkSource.FullName $TkDestination
        }
        $env:TCL_LIBRARY = $TclDestination
        $env:TK_LIBRARY = $TkDestination
    }
}

& $PythonPath -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name PictureOrganizer `
    --collect-all PIL `
    --collect-data geonamescache `
    main.py

Write-Host "Built: $ProjectRoot\dist\PictureOrganizer.exe"
