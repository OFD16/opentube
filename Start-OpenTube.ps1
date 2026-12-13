[CmdletBinding()]
param(
    [ValidateRange(1,65535)][int]$Port = 3001,
    [switch]$Speech,
    [switch]$Stop
)
$ErrorActionPreference = 'Stop'
$originalPort = $env:OPENTUBE_PORT
Push-Location -LiteralPath $PSScriptRoot
try {
    $docker = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($docker) { $executable = $docker.Source }
    else { $executable = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe' }
    if (-not (Test-Path -LiteralPath $executable)) { throw "Install Docker Desktop first." }
    $env:OPENTUBE_PORT = $Port.ToString()
    $arguments = @('compose','-f','compose.yaml')
    if ($Stop) {
        & $executable @arguments stop
        if ($LASTEXITCODE) { throw "Could not stop the local project." }
        return
    }
    if ($Speech) {
        $modelDir = if ($env:WHISPER_MODEL_DIR) { $env:WHISPER_MODEL_DIR } else { Join-Path $PSScriptRoot 'data\whisper-tiny' }
        if (-not (Test-Path -LiteralPath (Join-Path $modelDir 'model.bin'))) {
            throw "Set WHISPER_MODEL_DIR to a local Faster Whisper model."
        }
        $arguments += @('-f','compose.speech.yaml')
    }
    & $executable @arguments up -d --build --wait --wait-timeout 120
    if ($LASTEXITCODE) { throw "Docker Compose failed. Check Docker Desktop and the selected port." }
    $url = "http://127.0.0.1:$Port"
    if (-not (Invoke-RestMethod -Uri "$url/health/ready" -TimeoutSec 10).ok) { throw "Application unavailable" }
    Write-Output "OpenTube ready at $url"
} finally {
    $env:OPENTUBE_PORT = $originalPort
    Pop-Location
}
