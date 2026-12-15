# Windows PowerShell launcher for real JaCaMo 1.3.1 JVM (Jason + CArtAgO + Moise+)
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$RuntimeDir = Join-Path $RootDir ".jacamo_runtime"
$JacamoBin = Join-Path $RuntimeDir "bin\jacamo"
$ZipPath = Join-Path $RuntimeDir "jacamo-bin-1.3.1.zip"

if (-not (Test-Path $JacamoBin)) {
    Write-Host "Downloading JaCaMo 1.3.1 runtime..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
    Invoke-WebRequest -Uri "https://github.com/jacamo-lang/jacamo/releases/download/v1.3.1/jacamo-bin-1.3.1.zip" -OutFile $ZipPath
    Expand-Archive -Path $ZipPath -DestinationPath $RuntimeDir -Force
}

$BuildDir = Join-Path $RootDir "jacamo\build\classes"
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

Write-Host "[1/2] Compiling CArtAgO Java Artifacts & Jason Internal Actions..." -ForegroundColor Cyan
$JavaFiles = @()
$JavaFiles += (Get-ChildItem (Join-Path $RootDir "jacamo\src\env\orchestra\env\*.java")).FullName
$JavaFiles += (Get-ChildItem (Join-Path $RootDir "jacamo\src\env\orchestra\*.java")).FullName

& javac -encoding UTF-8 -proc:none -cp $JacamoBin -d $BuildDir @JavaFiles
if ($LASTEXITCODE -ne 0) {
    throw "javac compilation failed with exit code $LASTEXITCODE"
}

Write-Host "[2/2] Starting JaCaMo 1.3.1 JVM (Jason + CArtAgO + Moise+)..." -ForegroundColor Green
Push-Location (Join-Path $RootDir "jacamo")
try {
    $ClassPath = "$BuildDir;$JacamoBin"
    & java -Djava.awt.headless=true -cp $ClassPath jacamo.infra.JaCaMoLauncher orchestra.jcm --log-conf logging.properties
} finally {
    Pop-Location
}
