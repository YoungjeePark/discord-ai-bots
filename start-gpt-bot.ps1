$ErrorActionPreference = "Stop"

$botDir = Join-Path $PSScriptRoot "gpt-bot"
$python = Join-Path $botDir ".venv\Scripts\python.exe"
$envFile = Join-Path $botDir ".env"

if (-not (Test-Path $python)) {
    throw "GPT bot virtualenv was not found. Run .\\setup-bots.ps1 first."
}

if (-not (Test-Path $envFile)) {
    throw "GPT bot .env file was not found. Fill in $envFile first."
}

Push-Location $botDir
try {
    & $python "main.py"
}
finally {
    Pop-Location
}
