$ErrorActionPreference = "Stop"

$botDir = Join-Path $PSScriptRoot "gemini-bot"
$python = Join-Path $botDir ".venv\Scripts\python.exe"
$envFile = Join-Path $botDir ".env"

if (-not (Test-Path $python)) {
    throw "Gemini bot virtualenv was not found. Run .\\setup-bots.ps1 first."
}

if (-not (Test-Path $envFile)) {
    throw "Gemini bot .env file was not found. Fill in $envFile first."
}

Push-Location $botDir
try {
    & $python "main.py"
}
finally {
    Pop-Location
}
